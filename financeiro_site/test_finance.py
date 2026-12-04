import json
import os
import re
import tempfile
import unittest
from unittest.mock import patch

os.environ.update(DSTAK_BOOTSTRAP_TESTE='TestAdmin#direct10',DSTAK_BOOTSTRAP_CAIXA1='TestCashier#direct10',DSTAK_BOOTSTRAP_CAIXA2='TestCashier#other10',DSTAK_INSECURE_LOCAL='1')
from app import app
from finance import db_open

def login(user,password,store='1'):
    c=app.test_client()
    r=c.get('/')
    t=re.search(rb'name="csrf" type="hidden" value="([^"]+)',r.data)[1].decode()
    r=c.post('/entrar',data={'csrf':t,'user':user,'password':password,'store':store})
    assert r.status_code==302,(r.status_code, r.data[:200])
    return c

def post(c,path,d,want=200):
    with c.session_transaction() as sess:
        t=sess['csrf']
    r=c.post('/api/finance/'+path,json=d,headers={'X-CSRF-Token':t})
    assert r.status_code==want,(path,r.status_code,r.get_json(),r.data[:250])
    return r.get_json()
def get(c,path):
    r=c.get('/api/finance/'+path)
    assert r.status_code==200,(path,r.status_code,r.data[:250])
    return r.get_json()

class FinancialFlows(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.environment=patch.dict(os.environ,{'CASH_DB':self.tmp.name+'/test.sqlite'})
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.master=login('teste','TestAdmin#direct10')
        self.cashier=login('caixa1','TestCashier#direct10')
        self.other=login('caixa2','TestCashier#other10','2')
        self.approval={'approver':'teste','pin':'pin.test-870'}
        post(self.master,'usuarios',{'name':'teste','role':'Master','stores':['1','2','3'],'flags':[],'limit':100,'new_pin':self.approval['pin']})
        post(self.master,'catalogo',{'name':'Polo','minimum':'1','price':'10.00'})
        post(self.master,'catalogo',{'name':'Polo','minimum':'10','price':'8.00'})
        self.client=post(self.cashier,'clientes',{'name':'Cliente Fictício','contact':'87999991234'})['id']
        self.items=[{'product':'Polo','sizes':{'G':10},'collar':'Polo'}]

    def test_cross_store_access_and_production(self):
        post(self.master,'usuarios',{'name':'designer','role':'Produção','stores':['1'],'flags':[],'limit':0,'password':'TestDesigner123!'})
        designer=login('designer','TestDesigner123!')
        o=post(self.cashier,'pedidos',{'client':self.client,'items':self.items})
        self.assertEqual(self.other.get(f"/api/finance/pedidos/{o['id']}").status_code,404)
        self.assertEqual(self.other.get('/api/finance/clientes').get_json(),[])
        self.assertEqual(designer.get('/api/finance/clientes').status_code,403)
        self.assertEqual(designer.get('/documentos/interno/'+str(o['id'])).status_code,403)
        visible=get(designer,'pedidos/'+str(o['id']))
        self.assertNotIn('total',visible['parts'][0])
        self.assertNotIn('unit',visible['parts'][0]['items'][0])
        html=designer.get(f"/documentos/producao/{o['id']}?os={o['parts'][0]['id']}")
        self.assertEqual(html.status_code,200)
        self.assertNotIn(b'R$',html.data)
        self.assertIn(b'0%',html.data)
        self.assertEqual(self.cashier.post('/api/finance/clientes',json={}).status_code,403)
        post(self.cashier,'config',{'validity':90,'deposit':20},403)

    def test_one_quote_preserved_then_split_payment_credit_and_refund(self):
        post(self.cashier,'orcamentos',{'client':self.client,'items':self.items,'discount':20},403)
        q=post(self.cashier,'orcamentos',{'client':self.client,'items':self.items,'discount':20,**self.approval})
        self.assertEqual(q['total'],6400)
        self.assertEqual(self.cashier.get('/documentos/orcamento/'+str(q['id'])).status_code,200)
        post(self.master,'catalogo',{'name':'Polo','minimum':'10','price':'9.00'})
        o=post(self.cashier,f"orcamentos/{q['id']}/converter",{'due':'2026-12-15'})
        p1=o['parts'][0]['id']; self.assertEqual(o['total'],6400)
        post(self.cashier,f"orcamentos/{q['id']}/converter",{},409)
        path=f"pedidos/{o['id']}"
        ext=post(self.cashier,path+'/extra',{'items':[{'product':'Polo','sizes':{'M':2}}],'due':'2026-12-18'})
        p2=ext['parts'][1]['id'];self.assertEqual(ext['total'],8400)
        post(self.cashier,'caixas',{'action':'open','amount':'30'})
        account=post(self.master,'contas',{'name':'PIX Fictício','kind':'PIX'})
        self.assertTrue(account)
        a=get(self.cashier,'contas')[0]['id']
        paid=post(self.cashier,path+'/receber',{'part':p1,'payments':[{'method':'PIX','amount':'10','destination':a},{'method':'Dinheiro','amount':'60'}]})
        self.assertEqual([x['paid'] for x in paid['parts']],[6400,600])
        self.assertEqual(paid['parts'][0]['stage'],'Design')
        self.assertEqual(paid['parts'][1]['stage'],'Aguardando entrada')
        out=post(self.cashier,path+'/receber',{'part':p2,'payments':[{'method':'Dinheiro','amount':'20'}]},409)
        self.assertEqual(out['excess'],600)
        final=post(self.cashier,path+'/receber',{'part':p2,'payments':[{'method':'Dinheiro','amount':'20'}],'keep_credit':True,'confirmed_excess':600})
        self.assertEqual(final['balance'],0)
        self.assertEqual(get(self.cashier,'clientes')[0]['credit'],600)
        post(self.cashier,'caixas',{'action':'close','amount':'110'})
        post(self.cashier,'caixas',{'action':'open','amount':'110'})
        original=next(e for e in final['entries'] if e['method']=='PIX')['id']
        data={'part':p1,'entry':original,'method':'Dinheiro','amount':'10','note':'Cancelamento parcial'}
        post(self.cashier,path+'/estornar',data,403)
        authorized=post(self.cashier,path+'/autorizar-devolucao',{**data,**self.approval})
        pre=get(self.cashier,path)
        self.assertEqual(pre['balance'],0)
        self.assertEqual(len(pre['pending_refunds']),1)
        post(self.cashier,path+'/estornar',{**data,**self.approval},409)
        post(self.cashier,path+'/realizar-devolucao',{'refund':authorized['id'],'performed':'Proprietária (teste)'})
        post(self.cashier,path+'/realizar-devolucao',{'refund':authorized['id']},409)
        refund=get(self.cashier,path)
        self.assertEqual(refund['balance'],1000)
        self.assertFalse(refund['pending_refunds'])
        post(self.cashier,path+'/estornar',{**data,**self.approval},409)
        cs=get(self.master,'relatorios')['cashes']
        self.assertEqual([c['expected'] for c in cs],[10000,11000])
        self.assertEqual(self.cashier.get('/documentos/interno/'+str(o['id'])).status_code,200)

    def test_sanitized_snapshot_keeps_reference_and_cannot_move_cash(self):
        fixture=[['000099','03/12/2026','20/12/2026','Impressor',[
            ['Camiseta',3,[['G',2],['P',1]]]
        ]]]
        with patch.dict(os.environ,{'DSTAK_TEST_READONLY_ORDERS':json.dumps(fixture)}):
            copies=[x for x in get(self.master,'pedidos') if x.get('source_ref')]
            self.assertEqual(len(copies),1)
            self.assertEqual(copies[0]['source_ref'],'000099')
            oid=copies[0]['id']
            o=get(self.master,'pedidos/'+str(oid))
            self.assertTrue(o['copied'])
            self.assertEqual(o['parts'][0]['stage'],'Impressão')
            self.assertEqual(o['parts'][0]['items'][0]['sizes'],{'G':2,'P':1})
            self.assertFalse(o['entries'])
            self.assertEqual(len(get(self.master,'pedidos')),1)
            self.assertEqual(get(self.other,'pedidos'),[])
            post(self.master,f'pedidos/{oid}/extra',{'items':self.items},409)
            self.assertIn('Cópia de consulta'.encode(),self.master.get(f"/documentos/producao/{oid}?os={o['parts'][0]['id']}").data)

    def test_cash_handoff_manager_and_variance(self):
        post(self.cashier,'caixas',{'action':'open','amount':'50'})
        cid=get(self.cashier,'caixas')['cash']['id']
        post(self.master,'caixas',{'action':'withdraw','cash':cid,'amount':'10','note':'Retirada autorizada','admin':True,**self.approval})
        r=post(self.cashier,'caixas',{'action':'close','amount':'30'},409)
        self.assertEqual(r['difference'],-1000)
        post(self.cashier,'caixas',{'action':'close','amount':'30','note':'Não sei'})
        r=post(self.master,'caixas',{'action':'open','amount':'20'},409)
        self.assertEqual(r['handover']['reference'],3000)
        post(self.master,'caixas',{'action':'open','amount':'20','ack':False,'note':'Já encontrei R$ 20'})
        owner=get(self.master,'relatorios')['cashes']
        self.assertEqual(owner[0]['handover']['gap'],-1000)
        self.assertEqual(owner[1]['movements'][0]['actor'],'teste')
        self.assertIn('analysis',owner[1])
        self.assertNotIn('analysis',get(self.cashier,'relatorios')['cashes'][0])
        self.assertEqual(self.master.get('/documentos/dia/0').status_code,200)

    def test_incorrect_pin_does_not_create_any_part_or_empty_order(self):
        wrong={'approver':'teste','pin':'wrong-pin-key'}
        post(self.cashier,'pedidos',{'client':self.client,'items':self.items,'discount':20,**wrong},403)
        self.assertEqual(get(self.cashier,'pedidos'),[])
        db=db_open()
        self.assertEqual(db.execute("SELECT attempts FROM f_limits WHERE key='pin:1:caixa1'").fetchone()[0],1)
        db.close()

    def test_expired_quote_reprice_and_transfer(self):
        r=post(self.cashier,'orcamentos',{'client':self.client,'items':self.items})
        db=db_open()
        db.execute("UPDATE f_quotes SET expires='2000-01-01' WHERE id=?",(r['id'],))
        db.commit();db.close()
        post(self.cashier,'orcamentos/'+str(r['id'])+'/converter',{},409)
        post(self.master,'catalogo',{'name':'Polo','minimum':10,'price':'11'})
        new=post(self.cashier,'orcamentos/'+str(r['id'])+'/revisar',{'items':self.items})
        self.assertEqual(new['total'],11000)
        post(self.master,'contas',{'kind':'PIX','name':'Conta de teste'})
        px=get(self.master,'contas')[0]['id']
        post(self.master,'contas',{'kind':'Maquininha','name':'Maquininha de teste','linked':px})
        terminal=next(c['id'] for c in get(self.master,'contas') if c['kind']=='Maquininha')
        post(self.master,'contas/transferir',{'target':'2','terminal':terminal,'move_account':True})
        self.assertEqual(get(self.master,'contas'),[])
        self.assertEqual(len(get(self.other,'contas')),2)

if __name__=='__main__': unittest.main()
