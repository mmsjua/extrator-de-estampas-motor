"""Fluxos financeiros isolados. Valores em centavos; escrituras serializadas."""
import json
import hashlib
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo
from flask import Blueprint, abort, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from copy_seed import COPY_PREFIX, is_copy, seed_readonly

bp = Blueprint('finance', __name__)
METHODS = ('Dinheiro', 'PIX', 'Crédito', 'Débito')
STAGES = ('Aguardando entrada', 'Design', 'Impressão', 'Produção', 'Disponível para retirada', 'Entregue', 'Cancelada')
BR = ZoneInfo('America/Recife')
PRODUCTION_ROLES={'Design':'design','Impressão':'impressao','Produção':'producao'}
SCHEMA = """
CREATE TABLE IF NOT EXISTS f_product_options(store TEXT NOT NULL, name TEXT NOT NULL, fabrics TEXT NOT NULL, sizes TEXT NOT NULL, PRIMARY KEY(store,name));
CREATE TABLE IF NOT EXISTS f_users(name TEXT PRIMARY KEY, password TEXT NOT NULL, role TEXT NOT NULL, stores TEXT NOT NULL, active INTEGER NOT NULL, flags TEXT NOT NULL, discount INTEGER NOT NULL, pin TEXT);
CREATE TABLE IF NOT EXISTS f_settings(store TEXT PRIMARY KEY, validity INTEGER NOT NULL DEFAULT 30, deposit INTEGER NOT NULL DEFAULT 50);
CREATE TABLE IF NOT EXISTS f_clients(id INTEGER PRIMARY KEY, store TEXT NOT NULL, name TEXT NOT NULL, contact TEXT NOT NULL, UNIQUE(store,contact));
CREATE TABLE IF NOT EXISTS f_quotes(id INTEGER PRIMARY KEY, store TEXT NOT NULL, client INTEGER NOT NULL, actor TEXT NOT NULL, created TEXT NOT NULL, expires TEXT NOT NULL, items TEXT NOT NULL, gross INTEGER NOT NULL, total INTEGER NOT NULL, notes TEXT NOT NULL, discount INTEGER NOT NULL, approval TEXT, revised_from INTEGER, converted INTEGER);
CREATE TABLE IF NOT EXISTS f_orders(id INTEGER PRIMARY KEY, store TEXT NOT NULL, serial INTEGER NOT NULL, client INTEGER NOT NULL, actor TEXT NOT NULL, created TEXT NOT NULL, notes TEXT NOT NULL, external TEXT, UNIQUE(store,serial), UNIQUE(store,external));
CREATE TABLE IF NOT EXISTS f_parts(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, seq INTEGER NOT NULL, items TEXT NOT NULL, gross INTEGER NOT NULL, total INTEGER NOT NULL, approval TEXT, discount INTEGER NOT NULL, due TEXT NOT NULL, artwork TEXT NOT NULL, stage TEXT NOT NULL, created TEXT NOT NULL, actor TEXT NOT NULL, UNIQUE(order_id,seq));
CREATE TABLE IF NOT EXISTS f_entries(id INTEGER PRIMARY KEY, store TEXT NOT NULL, client INTEGER NOT NULL, order_id INTEGER, cash_id INTEGER, kind TEXT NOT NULL, method TEXT NOT NULL, amount INTEGER NOT NULL, destination INTEGER, destination_label TEXT, note TEXT NOT NULL, proof TEXT, actor TEXT NOT NULL, approver TEXT, created TEXT NOT NULL, original INTEGER);
CREATE TABLE IF NOT EXISTS f_alloc(entry INTEGER NOT NULL, part INTEGER NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY(entry,part));
CREATE TABLE IF NOT EXISTS f_refunds(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL, part INTEGER NOT NULL, original INTEGER NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL, destination INTEGER, note TEXT NOT NULL, actor TEXT NOT NULL, approver TEXT NOT NULL, authorized TEXT NOT NULL, cancel INTEGER NOT NULL, executed INTEGER);
CREATE TABLE IF NOT EXISTS f_credit(entry INTEGER PRIMARY KEY, client INTEGER NOT NULL, amount INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS f_audit(id INTEGER PRIMARY KEY, store TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, target TEXT NOT NULL, details TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS f_cash_meta(cash_id INTEGER PRIMARY KEY, closed_by TEXT NOT NULL, observation TEXT NOT NULL, expected INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS f_requests(store TEXT NOT NULL,actor TEXT NOT NULL,nonce TEXT NOT NULL,request_hash TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(store,actor,nonce));
CREATE TABLE IF NOT EXISTS f_limits(key TEXT PRIMARY KEY, attempts INTEGER NOT NULL, until INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS f_cash_entries ON f_entries(cash_id);
CREATE INDEX IF NOT EXISTS f_order_entries ON f_entries(order_id);
CREATE INDEX IF NOT EXISTS f_parts_order ON f_parts(order_id);
"""

def now(): return datetime.now(timezone.utc).isoformat()
def today(): return datetime.now(BR).date()
def obj(value): return json.loads(value)
def js(value): return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
def rows(db, sql, args=()): return [dict(r) for r in db.execute(sql,args).fetchall()]
def one(db,sql,args=()): return db.execute(sql,args).fetchone()
def val(db,sql,args=()): return one(db,sql,args)[0]
def text(v, limit=120): return str(v or '').strip()[:limit]
def integer(v, low, high):
    if isinstance(v,bool) or not re.fullmatch(r'[0-9]+',str(v)): raise Problem('Informe um número inteiro.')
    n=int(v)
    if not low<=n<=high: raise Problem(f'Informe um número entre {low} e {high}.')
    return n
def money(v, allow_zero=False):
    try:
        n=Decimal(str(v).replace(',','.'))
        if not n.is_finite() or not (0 if allow_zero else Decimal('.01'))<=n<=1000000 or n!=n.quantize(Decimal('.01')): raise ValueError
        return int(n*100)
    except (ValueError,InvalidOperation): raise Problem('Informe um valor válido (até dois centavos decimais).')
def percent(cents, pct): return (cents*pct+50)//100
def day(v):
    try: return date.fromisoformat(str(v)).isoformat()
    except ValueError: raise Problem('Informe uma data válida.')
def link(v):
    v=text(v,2200)
    if v and not (re.fullmatch(r'/artes/[1-9][0-9]*',v) or re.fullmatch(r'https://[^\s<>"]+',v)): raise Problem('Use um link HTTPS válido.')
    return v

class Problem(Exception):
    def __init__(self, message, status=400, **data): self.message,self.status,self.data=message,status,data

class PinProblem(Problem):
    def __init__(self,key):
        super().__init__('Código individual inválido ou sem permissão.',403)
        self.key=key

def db_open():
    from app import cashdb
    db=cashdb()
    db.executescript(SCHEMA)
    seed_readonly(db)
    return db

def account(db,name):
    row=one(db,'SELECT * FROM f_users WHERE name=?',(name,))
    if row:
        return {**dict(row),'stores':obj(row['stores']),'flags':obj(row['flags'])} if row['active'] else None
    from app import USERS
    old=USERS.get(name)
    if not old: return None
    return {**old,'password':old['hash'],'active':1,'flags':[],'discount':0,'pin':None}

def identity(db):
    name=session.get('user')
    if not name: raise Problem('Entre novamente.',401)
    u=account(db,name)
    store=session.get('store')
    if not u or store not in u['stores']: raise Problem('Entre novamente.',401)
    return store,name,u

def permitted(u,flag): return u['role']=='Master' or flag in u['flags']
def need(u,flag):
    if not permitted(u,flag): raise Problem('Você não tem permissão para esta operação.',403)
def log(db,s,n,act,target,details=None):
    db.execute('INSERT INTO f_audit(store,actor,action,target,details,created) VALUES(?,?,?,?,?,?)',(s,n,act,str(target),js(details or {}),now()))

def approve(db,s,d):
    name=text(d.get('approver')).lower()
    pin=text(d.get('pin'),128)
    key=f'pin:{s}:{session.get("user")}'
    throttle(db,key,limit=6)
    u=account(db,name)
    if not u or not pin or not u['pin'] or s not in u['stores'] or not permitted(u,'autorizar') or not check_password_hash(u['pin'],pin):
        raise PinProblem(key)
    db.execute('DELETE FROM f_limits WHERE key=?',(key,))
    return name

def throttle(db,key,limit=8):
    r=one(db,'SELECT * FROM f_limits WHERE key=?',(key,))
    if r and r['until']>int(time.time()) and r['attempts']>=limit: raise Problem('Muitas tentativas. Tente novamente em alguns minutos.',429)

def failure(db,key,limit=8):
    t=int(time.time())
    r=one(db,'SELECT * FROM f_limits WHERE key=?',(key,))
    db.execute('INSERT INTO f_limits VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET attempts=excluded.attempts,until=excluded.until',
               (key,(r['attempts']+1 if r and r['until']>t else 1), r['until'] if r and r['until']>t else t+600))
    db.commit()

def settings(db,s):
    r=one(db,'SELECT * FROM f_settings WHERE store=?',(s,))
    return dict(r) if r else {'validity':30,'deposit':50}

def client(db,s,cid):
    r=one(db,'SELECT * FROM f_clients WHERE id=? AND store=?',(cid,s))
    if not r: raise Problem('Cliente não encontrado.',404)
    return r

def order(db,s,oid):
    r=one(db,'SELECT * FROM f_orders WHERE id=? AND store=?',(oid,s))
    if not r: raise Problem('Pedido não encontrado.',404)
    return r

def part_list(db,oid):
    return rows(db,"SELECT p.*,COALESCE((SELECT SUM(a.amount) FROM f_alloc a WHERE a.part=p.id),0) paid FROM f_parts p WHERE p.order_id=? ORDER BY seq",(oid,))

def detail(db,s,oid):
    r=dict(order(db,s,oid))
    r['client_data']=dict(client(db,s,r['client']))
    r['copied']=is_copy(r.get('external'))
    r['source_ref']=r['external'][len(COPY_PREFIX):] if r['copied'] else None
    r['parts']=part_list(db,oid)
    for p in r['parts']:
        p['items']=obj(p['items'])
        p['due_amount']=max(p['total']-p['paid'],0) if p['stage']!='Cancelada' else 0
    r['total']=sum(p['total'] for p in r['parts'] if p['stage']!='Cancelada')
    r['paid']=sum(p['paid'] for p in r['parts'] if p['stage']!='Cancelada')
    r['balance']=sum(p['due_amount'] for p in r['parts'])
    r['entries']=rows(db,'SELECT e.id,e.kind,e.method,e.amount,e.destination_label,e.note,e.proof,e.actor,e.approver,e.created,COALESCE(c.amount,0) credit FROM f_entries e LEFT JOIN f_credit c ON c.entry=e.id WHERE e.order_id=? ORDER BY e.id DESC',(oid,))
    for e in r['entries']:
        e['allocations']=rows(db,'SELECT p.seq,a.amount FROM f_alloc a JOIN f_parts p ON p.id=a.part WHERE a.entry=? ORDER BY p.seq',(e['id'],))
    r['pending_refunds']=rows(db,'SELECT id,part,original,amount,method,note,actor,approver,authorized,cancel FROM f_refunds WHERE order_id=? AND executed IS NULL ORDER BY id',(oid,))
    return r

def price_lines(db,s,u,d):
    items=d.get('items')
    if not isinstance(items,list) or not 1<=len(items)<=30: raise Problem('Adicione de 1 a 30 itens.')
    gpct=integer(d.get('discount',0),0,100)
    if any(not isinstance(x,dict) for x in items): raise Problem('Itens inválidos.')
    ipcts=[integer(x.get('discount',0),0,100) for x in items]
    if gpct and any(ipcts): raise Problem('Escolha desconto geral ou por item, sem acumular.')
    highest=max([gpct]+ipcts)
    approver=None
    if highest and (d.get('pin') or (u['role']!='Master' and highest>u['discount'])):
        approver=approve(db,s,d)
    result=[]
    totals={}
    for x in items:
        product=text(x.get('product'))
        quantities=x.get('sizes')
        if not isinstance(quantities,dict) or not 1<=len(quantities)<=25: raise Problem('Informe quantidades por tamanho.')
        sizes={text(k,24):integer(v,1,100000) for k,v in quantities.items()}
        configured=one(db,'SELECT sizes FROM f_product_options WHERE store=? AND name=?',(s,product))
        if configured and any(size not in obj(configured['sizes']) for size in sizes): raise Problem(f'Tamanho não cadastrado para {product}.')
        if '' in sizes or len(sizes)!=len(quantities): raise Problem('Tamanhos inválidos ou repetidos.')
        quantity=sum(sizes.values())
        if quantity>100000: raise Problem('Quantidade acima do limite.')
        totals[product]=totals.get(product,0)+quantity
    for x,pct in zip(items,ipcts):
        product=text(x.get('product'))
        sizes={text(k,24):integer(v,1,100000) for k,v in x['sizes'].items()}
        qty=sum(sizes.values())
        tier=one(db,'SELECT price FROM products WHERE store=? AND name=? AND minimum<=? ORDER BY minimum DESC,id DESC LIMIT 1',(s,product,totals[product]))
        if not tier: raise Problem(f'Não há preço cadastrado para {product} nessa quantidade.')
        gross=tier['price']*qty
        result.append({'product':product,'sizes':sizes,'quantity':qty,'unit':tier['price'],'gross':gross,'discount':pct,'total':gross-percent(gross,pct),'collar':text(x.get('collar'),120),'notes':text(x.get('notes'),300)})
    gross=sum(x['gross'] for x in result)
    subtotal=sum(x['total'] for x in result)
    return (js(result),gross,subtotal-percent(subtotal,gpct),gpct,approver)

def add_part(db,oid,n,pricing,d):
    seq=val(db,'SELECT COALESCE(MAX(seq),0)+1 FROM f_parts WHERE order_id=?',(oid,))
    items,gross,total,discount,auth=pricing
    art=link(d.get('artwork'))
    if seq>1 and not art and d.get('reuse_art') is True:
        old=one(db,'SELECT artwork FROM f_parts WHERE order_id=? AND seq=1',(oid,))
        art=old['artwork'] if old else ''
    r=db.execute('INSERT INTO f_parts(order_id,seq,items,gross,total,approval,discount,due,artwork,stage,created,actor) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
       (oid,seq,items,gross,total,auth,discount,day(d['due']) if d.get('due') else '',art,'Design' if total==0 or val(db,'SELECT COALESCE((SELECT deposit FROM f_settings WHERE store=(SELECT store FROM f_orders WHERE id=?)),50)',(oid,))==0 else 'Aguardando entrada',now(),n))
    return r.lastrowid

def add_order(db,s,n,cid,notes,external=None):
    serial=val(db,'SELECT COALESCE(MAX(serial),0)+1 FROM f_orders WHERE store=?',(s,))
    return db.execute('INSERT INTO f_orders(store,serial,client,actor,created,notes,external) VALUES(?,?,?,?,?,?,?)',(s,serial,cid,n,now(),notes,external)).lastrowid

def current_cash(db,s,n,cash_id=None):
    r=one(db,'SELECT * FROM cash WHERE store=? AND ended IS NULL AND '+('id=?' if cash_id else 'operator=?'),(s,cash_id or n))
    if not r: raise Problem('Abra um caixa nesta loja ou selecione um caixa aberto.',409)
    return r

def cash_expected(db,c):
    return c['initial']+val(db,"SELECT COALESCE(SUM(CASE WHEN kind IN ('withdraw','refund') THEN -amount ELSE amount END),0) FROM movements WHERE cash_id=? AND method='Dinheiro'",(c['id'],))

def destination(db,s,method,d):
    if method not in METHODS: raise Problem('Selecione a forma de pagamento.')
    if method=='Dinheiro': return None,None
    kind='PIX' if method=='PIX' else 'Maquininha'
    r=one(db,'SELECT * FROM accounts WHERE id=? AND store=? AND active=1 AND kind=?',(d.get('destination'),s,kind))
    if not r: raise Problem('Selecione uma conta ou maquininha desta loja.')
    label=r['name']
    if kind=='Maquininha':
        linked=one(db,"SELECT name FROM accounts WHERE id=? AND store=? AND active=1 AND kind='PIX'",(r['linked'],s))
        if not linked: raise Problem('A maquininha precisa de uma conta ativa nesta loja.',409)
        label+=' → '+linked['name']
    return r['id'],label

def credit(db,cid): return val(db,'SELECT COALESCE(SUM(amount),0) FROM f_credit WHERE client=?',(cid,))
def record_entry(db,s,n,o,c,kind,method,amount,d,note='',auth=None,original=None):
    dest,label=destination(db,s,method,d) if method!='Crédito do cliente' else (None,None)
    cid=c['id'] if c else None
    eid=db.execute('INSERT INTO f_entries(store,client,order_id,cash_id,kind,method,amount,destination,destination_label,note,proof,actor,approver,created,original) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (s,o['client'],o['id'],cid,kind,method,amount,dest,label,note,link(d.get('proof')),n,auth,now(),original)).lastrowid
    if c and method!='Crédito do cliente':
        mid=db.execute('INSERT INTO movements(cash_id,kind,method,amount,note,customer,order_ref,created,destination) VALUES(?,?,?,?,?,?,?,?,?)',
            (cid,'refund' if kind=='refund' else 'receive',method,amount,note,client(db,s,o['client'])['name'],str(o['serial']),now(),dest)).lastrowid
        db.execute('INSERT INTO f_cash_people VALUES(?,?,?)',(mid,n,auth))
    return eid

def getpart(db,oid,pid):
    r=one(db,'SELECT * FROM f_parts WHERE order_id=? AND id=?',(oid,pid))
    if not r: raise Problem('OS vinculada não encontrada.',404)
    return r

def collect(db,s,n,o,d):
    c=current_cash(db,s,n)
    ps=part_list(db,o['id'])
    pid=integer(d.get('part'),1,10**12)
    p=getpart(db,o['id'],pid)
    if p['stage']=='Cancelada': raise Problem('Esta OS está cancelada.',409)
    ps=sorted((x for x in ps if x['stage']!='Cancelada'),key=lambda x:(x['id']!=pid,x['seq']))
    outstanding=sum(max(0,x['total']-x['paid']) for x in ps)
    methods=d.get('payments')
    if not isinstance(methods,list) or not 1<=len(methods)<=8 or not all(isinstance(x,dict) for x in methods):
        raise Problem('Informe uma ou mais formas de pagamento.')
    amounts=[money(x.get('amount')) for x in methods]
    if sum(amounts)>outstanding and (d.get('keep_credit') is not True or d.get('confirmed_excess')!=sum(amounts)-outstanding):
        raise Problem('O valor excede o saldo do pedido. Corrija ou confirme o crédito para o cliente.',409,excess=sum(amounts)-outstanding)
    dues={x['id']:max(x['total']-x['paid'],0) for x in ps}
    for i,(payment,amount) in enumerate(zip(methods,amounts)):
        method=payment.get('method')
        if method=='Crédito do cliente' and (amount>credit(db,o['client']) or amount>sum(dues.values())): raise Problem('O crédito não cobre esse valor ou excede o saldo do pedido.',409)
        entry=record_entry(db,s,n,o,c,'payment',method,amount,payment,'Recebimento de OS')
        left=amount
        for part_id,due in dues.items():
            used=min(left,due)
            if used:
                db.execute('INSERT INTO f_alloc VALUES(?,?,?)',(entry,part_id,used))
                dues[part_id]-=used
                left-=used
            if not left: break
        if method=='Crédito do cliente' or left:
            db.execute('INSERT INTO f_credit VALUES(?,?,?)',(entry,o['client'],-amount if method=='Crédito do cliente' else left))
    for x in part_list(db,o['id']):
        if x['stage']=='Aguardando entrada' and x['paid']*100>=x['total']*settings(db,s)['deposit']:
            db.execute("UPDATE f_parts SET stage='Design' WHERE id=?",(x['id'],))
    log(db,s,n,'recebimento',o['id'],{'amount':sum(amounts)})
    return detail(db,s,o['id'])

def refund_terms(db,s,o,d,reservation=None):
    pid=integer(d.get('part'),1,10**12)
    p=getpart(db,o['id'],pid)
    original=integer(d.get('entry'),1,10**12)
    source=one(db,"SELECT id FROM f_entries WHERE id=? AND store=? AND order_id=? AND kind='payment'",(original,s,o['id']))
    if not source: raise Problem('Selecione o recebimento original.',404)
    available=one(db,"SELECT amount FROM f_alloc WHERE entry=? AND part=?",(original,pid))
    backed=val(db,"SELECT -COALESCE(SUM(a.amount),0) FROM f_entries e JOIN f_alloc a ON a.entry=e.id WHERE e.original=? AND a.part=? AND e.kind='refund'",(original,pid))
    pending=val(db,"SELECT COALESCE(SUM(amount),0) FROM f_refunds WHERE order_id=? AND original=? AND part=? AND executed IS NULL AND id<>?",(o['id'],original,pid,reservation or 0))
    amount=money(d.get('amount'))
    note=text(d.get('note'),600)
    if not note: raise Problem('Descreva o motivo da devolução.')
    if not available or amount>available['amount']-backed-pending: raise Problem('O valor supera o saldo disponível para estorno nesta OS.',409)
    return p,pid,original,amount,note

def authorize_refund(db,s,n,o,d):
    p,pid,original,amount,note=refund_terms(db,s,o,d)
    dest,_=destination(db,s,d.get('method'),d)
    auth=approve(db,s,d)
    rid=db.execute('INSERT INTO f_refunds(order_id,part,original,amount,method,destination,note,actor,approver,authorized,cancel) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (o['id'],pid,original,amount,d.get('method'),dest,note,n,auth,now(),int(d.get('cancel') is True))).lastrowid
    log(db,s,n,'devolução autorizada',rid,{'part':pid,'amount':amount,'approved':auth})
    return {'message':'Devolução autorizada, mas ainda não lançada no caixa.','id':rid}

def complete_refund(db,s,n,o,d):
    rid=integer(d.get('refund'),1,10**12)
    r=one(db,'SELECT * FROM f_refunds WHERE id=? AND order_id=? AND executed IS NULL',(rid,o['id']))
    if not r: raise Problem('A autorização não existe ou a devolução já foi realizada.',409)
    note=r['note']
    performed=text(d.get('performed'),120)
    if performed: note=(note+' · Realizado por: '+performed)[:600]
    result=refund(db,s,n,o,{'part':r['part'],'entry':r['original'],'amount':str(Decimal(r['amount'])/100),
        'note':note,'method':r['method'],'destination':r['destination'],'cancel':bool(r['cancel']),'proof':d.get('proof')},r)
    log(db,s,n,'devolução confirmada',rid,{'entry':result['entries'][0]['id'],'approved':r['approver'],'declared_by':n})
    return {'message':'Devolução realizada e registrada no caixa atual.'}

def refund(db,s,n,o,d,reservation=None):
    c=current_cash(db,s,n)
    p,pid,original,amount,note=refund_terms(db,s,o,d,reservation['id'] if reservation else None)
    if d.get('method')=='Dinheiro' and amount>cash_expected(db,c): raise Problem('Saldo físico insuficiente no caixa atual.',409)
    auth=reservation['approver'] if reservation else approve(db,s,d)
    eid=record_entry(db,s,n,o,c,'refund',d.get('method'),amount,d,note,auth,original)
    db.execute('INSERT INTO f_alloc VALUES(?,?,?)',(eid,pid,-amount))
    if d.get('cancel') is True:
        left=next(x for x in part_list(db,o['id']) if x['id']==p['id'])['paid']
        if left or p['stage']=='Entregue': raise Problem('Quite a devolução de todos os pagamentos antes de cancelar uma OS não entregue.',409)
        db.execute("UPDATE f_parts SET stage='Cancelada' WHERE id=?",(pid,))
    elif p['stage']=='Design':
        left=next(x for x in part_list(db,o['id']) if x['id']==p['id'])['paid']
        if left*100<p['total']*settings(db,s)['deposit']: db.execute("UPDATE f_parts SET stage='Aguardando entrada' WHERE id=?",(pid,))
    log(db,s,n,'estorno',eid,{'original':original,'part':pid,'amount':amount,'reason':note,'approved':auth})
    if reservation: db.execute('UPDATE f_refunds SET executed=? WHERE id=?',(eid,reservation['id']))
    return detail(db,s,o['id'])

EXTRA="""
CREATE TABLE IF NOT EXISTS f_handover(cash_id INTEGER PRIMARY KEY, previous INTEGER, reference INTEGER, gap INTEGER, acknowledged INTEGER NOT NULL, reason TEXT NOT NULL, still_open INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS f_cash_people(movement INTEGER PRIMARY KEY, actor TEXT NOT NULL, approver TEXT);
"""
SCHEMA+=EXTRA

def cash_summary(db,c,manager=False,window=None):
    x=dict(c)
    filt='' if not window else ' AND m.created>=? AND m.created<?'
    args=(c['id'],)+(() if not window else window)
    x['movements']=rows(db,"SELECT m.*,p.approver,COALESCE(p.actor,?) actor FROM movements m LEFT JOIN f_cash_people p ON p.movement=m.id WHERE m.cash_id=?"+filt+" ORDER BY m.id DESC",(c['operator'],)+args)
    end=one(db,'SELECT * FROM f_cash_meta WHERE cash_id=?',(c['id'],))
    x['expected']=end['expected'] if end else cash_expected(db,c)
    x['difference']=c['counted']-x['expected'] if c['ended'] and c['counted'] is not None else None
    x['closed_by']=end['closed_by'] if end else c['operator'] if c['ended'] else None
    x['observation']=end['observation'] if end else ''
    hand=one(db,'SELECT h.*,c.operator previous_operator,c.started previous_started FROM f_handover h LEFT JOIN cash c ON c.id=h.previous WHERE h.cash_id=?',(c['id'],))
    x['handover']=dict(hand) if hand else None
    x['totals']={m:sum((-a['amount'] if a['kind']=='refund' else a['amount']) for a in x['movements'] if a['method']==m and a['kind'] in ('receive','refund')) for m in METHODS}
    if manager and x['difference']:
        hints=[]
        if x['handover'] and x['handover']['gap']:
            hints.append('Houve divergência na troca de turno; confira as contagens e a passagem da gaveta.')
        if x['difference']<0 and not any(a['kind']=='withdraw' for a in x['movements']):
            hints.append('Não há sangria registrada neste recorte. Confira se houve retirada não lançada; isso não comprova a causa.')
        x['analysis']=' '.join(hints) or 'Nenhuma causa automática sustentada pelos lançamentos. Conferência manual necessária.'
    return x

def cash_action(db,s,n,u,d):
    action=d.get('action')
    amount=money(d.get('amount'),action in ('open','close'))
    note=text(d.get('note'),600)
    if action=='open':
        if one(db,'SELECT 1 FROM cash WHERE store=? AND operator=? AND ended IS NULL',(s,n)): raise Problem('Você já tem um caixa aberto.',409)
        previous=one(db,'SELECT * FROM cash WHERE store=? ORDER BY (ended IS NULL) DESC,id DESC LIMIT 1',(s,))
        still_open=bool(previous and previous['ended'] is None)
        reference=(cash_expected(db,previous) if still_open else previous['counted']) if previous else None
        gap=amount-reference if reference is not None else 0
        if (still_open or gap) and not isinstance(d.get('ack'),bool):
            raise Problem('Confira a passagem de caixa antes de continuar.',409,handover={'operator':previous['operator'],'reference':reference,'gap':gap,'still_open':still_open})
        if gap and d.get('ack') is False and not note: raise Problem('Informe a justificativa ou indique “Não sei”.',409)
        cid=db.execute('INSERT INTO cash(store,operator,started,initial,acknowledged) VALUES(?,?,?,?,?)',(s,n,now(),amount,int(d.get('ack') is True))).lastrowid
        db.execute('INSERT INTO f_handover VALUES(?,?,?,?,?,?,?)',(cid,previous['id'] if previous else None,reference,gap,int(d.get('ack') is True),note,int(still_open)))
        log(db,s,n,'abertura de caixa',cid,{'initial':amount,'handover_gap':gap})
        return {'message':'Caixa aberto.'}
    c=current_cash(db,s,n,d.get('cash'))
    auth=None
    if c['operator']!=n or d.get('admin') is True:
        if d.get('pin'): auth=approve(db,s,d)
        elif c['operator']!=n and u['role']=='Master' and d.get('admin') is not True: auth=n
        else: raise Problem('Informe o código de autorização para operar nesse caixa.',403)
    expected=cash_expected(db,c)
    if action=='close':
        if amount!=expected and not note:
            raise Problem('Informe o motivo da diferença ou selecione “Não sei”.',409,difference=amount-expected)
        db.execute('UPDATE cash SET ended=?,counted=? WHERE id=?',(now(),amount,c['id']))
        db.execute('INSERT INTO f_cash_meta VALUES(?,?,?,?)',(c['id'],auth or n,note,expected))
        log(db,s,n,'fechamento',c['id'],{'expected':expected,'counted':amount,'note':note,'approval':auth})
        return {'message':'Caixa fechado.','report':cash_summary(db,one(db,'SELECT * FROM cash WHERE id=?',(c['id'],)),permitted(u,'relatorios'))}
    if action not in ('withdraw','supply') or not note: raise Problem('Informe o motivo da movimentação.')
    if action=='withdraw' and amount>expected: raise Problem('A sangria excede o dinheiro disponível.',409)
    mid=db.execute("INSERT INTO movements(cash_id,kind,method,amount,note,created) VALUES(?,?,'Dinheiro',?,?,?)",(c['id'],action,amount,note,now())).lastrowid
    db.execute('INSERT INTO f_cash_people VALUES(?,?,?)',(mid,n,auth))
    log(db,s,n,action,mid,{'cash':c['id'],'approved':auth,'amount':amount,'reason':note})
    return {'message':'Movimentação registrada.'}

def quote(db,s,n,u,d,source=None):
    cfg=settings(db,s)
    days_count=integer(d.get('validity') or cfg['validity'],1,365)
    if days_count!=cfg['validity']: need(u,'validade')
    cid=integer(d.get('client'),1,10**12)
    client(db,s,cid)
    items,gross,total,discount,auth=price_lines(db,s,u,d)
    expiry=(today()+timedelta(days=days_count)).isoformat()
    qid=db.execute('INSERT INTO f_quotes(store,client,actor,created,expires,items,gross,total,notes,discount,approval,revised_from) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
       (s,cid,n,now(),expiry,items,gross,total,text(d.get('notes'),1600),discount,auth,source)).lastrowid
    log(db,s,n,'orçamento' if not source else 'revisão de orçamento',qid,{'discount':discount,'approved':auth,'revised_from':source,'total':total})
    return {'id':qid,'total':total,'expires':expiry}

def user_save(db,s,n,d):
    username=text(d.get('name'),40).lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,39}',username): raise Problem('Use de 3 a 40 letras, números, pontos ou traços no usuário.')
    existing=account(db,username)
    password=text(d.get('password'),128)
    pin=text(d.get('new_pin'),128)
    if (password and len(password)<10) or (not existing and not password): raise Problem('Senha de usuário com pelo menos 10 caracteres.')
    if pin and (len(pin)<8 or len(set(pin))<3): raise Problem('O código individual precisa de 8 caracteres e não pode ser repetitivo.')
    if d.get('remove_pin') is True: pin_hash=None
    else: pin_hash=generate_password_hash(pin) if pin else existing['pin'] if existing else None
    if d.get('role') not in ('Master','Atendente','Produção'): raise Problem('Perfil inválido.')
    stores=d.get('stores')
    if not isinstance(stores,list) or not stores or any(x not in ('1','2','3') for x in stores): raise Problem('Selecione as lojas permitidas.')
    flags=d.get('flags',[])
    if not isinstance(flags,list) or any(x not in ('relatorios','validade','autorizar','financeiro','design','impressao','producao') for x in flags): raise Problem('Permissões inválidas.')
    if username==n and (d['role']!='Master' or set(stores)!={'1','2','3'} or d.get('active') is False): raise Problem('Não remova seu próprio acesso Master.')
    if d['role']=='Master' and set(stores)!={'1','2','3'}: raise Problem('Master deve ter acesso a todas as lojas.')
    active=int(d.get('active') is not False)
    db.execute('INSERT INTO f_users VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET password=excluded.password,role=excluded.role,stores=excluded.stores,active=excluded.active,flags=excluded.flags,discount=excluded.discount,pin=excluded.pin',
        (username,generate_password_hash(password) if password else existing['password'],d['role'],js(stores),active,js(flags),integer(d.get('limit',0),0,100),pin_hash))
    log(db,s,n,'permissões de usuário',username,{'active':active,'role':d['role'],'stores':stores,'flags':flags})
    return {'message':'Usuário salvo.'}

def date_window(start,end):
    a=date.fromisoformat(day(start))
    b=date.fromisoformat(day(end))
    if not 0<=(b-a).days<=92: raise Problem('Use um período de até 93 dias.')
    def begin(d): return datetime.combine(d,datetime.min.time(),BR).astimezone(timezone.utc).isoformat()
    return begin(a),begin(b+timedelta(days=1))

def report(db,s,n,u,params):
    window=date_window(params.get('from') or str(today()),params.get('to') or str(today()))
    key=text(params.get('operator'))
    where="store=? AND started<? AND (ended IS NULL OR ended>=?)"
    a,b=window
    args=[s,b,a]
    if not permitted(u,'relatorios') or key:
        where+=' AND operator=?'
        args.append(key if permitted(u,'relatorios') else n)
    cs=rows(db,'SELECT * FROM cash WHERE '+where+' ORDER BY id DESC LIMIT 300',args)
    return [cash_summary(db,c,permitted(u,'relatorios'),window) for c in cs]

def body():
    d=request.get_json(silent=True)
    if not isinstance(d,dict): raise Problem('Formato inválido; envie JSON.')
    return d

def quote_row(db,s,qid):
    r=one(db,'SELECT * FROM f_quotes WHERE id=? AND store=?',(qid,s))
    if not r: raise Problem('Orçamento não encontrado.',404)
    return r

def quote_view(db,s,r):
    return {**dict(r),'items':obj(r['items']),'client_data':dict(client(db,s,r['client']))}

def production_view(r):
    return {k:r[k] for k in ('id','seq','due','artwork','stage','created','actor')} | {
        'items':[{k:x[k] for k in ('product','sizes','quantity','collar','notes')} for x in r['items']],
        'pct': min(100,100*r['paid']//r['total']) if r['total'] else 100}

@bp.route('/api/finance/<path:endpoint>',methods=['GET','POST'])
def api(endpoint):
    db=db_open()
    try:
        s,n,u=identity(db)
        finance=u['role']!='Produção' or permitted(u,'financeiro')
        if not finance and endpoint not in ('inicio','pedidos') and not re.fullmatch(r'pedidos/\d+(?:/status)?',endpoint): raise Problem('Acesso somente à produção.',403)
        if request.method=='GET':
            if endpoint=='inicio':
                return jsonify(user=n,role=u['role'],store=s,finance=finance,settings=settings(db,s) if finance else None,stages=STAGES,methods=METHODS,master=u['role']=='Master',reports=permitted(u,'relatorios'),production_departments=[stage for stage,flag in PRODUCTION_ROLES.items() if permitted(u,flag)])
            if endpoint=='caixas':
                c=one(db,'SELECT * FROM cash WHERE store=? AND operator=? AND ended IS NULL',(s,n))
                return jsonify(cash=cash_summary(db,c,permitted(u,'relatorios')) if c else None,open=rows(db,'SELECT id,operator,started FROM cash WHERE store=? AND ended IS NULL ORDER BY id DESC',(s,)))
            if endpoint=='relatorios':
                data=report(db,s,n,u,request.args)
                return jsonify(cashes=data,operators=sorted({x['operator'] for x in data}))
            if endpoint=='auditoria':
                need(u,'relatorios')
                return jsonify(rows(db,'SELECT * FROM f_audit WHERE store=? ORDER BY id DESC LIMIT 200',(s,)))
            if endpoint=='clientes':
                return jsonify(rows(db,'SELECT c.*,COALESCE((SELECT SUM(amount) FROM f_credit WHERE client=c.id),0) credit FROM f_clients c WHERE store=? ORDER BY name LIMIT 500',(s,)))
            if endpoint=='catalogo':
                return jsonify(rows(db,'SELECT p.* FROM products p WHERE store=? AND id=(SELECT MAX(id) FROM products WHERE store=p.store AND name=p.name AND minimum=p.minimum) ORDER BY name,minimum',(s,)))
            if endpoint=='catalogo/opcoes':
                return jsonify([{'name':r['name'],'fabrics':obj(r['fabrics']),'sizes':obj(r['sizes'])} for r in rows(db,'SELECT name,fabrics,sizes FROM f_product_options WHERE store=? ORDER BY name',(s,))])
            if endpoint=='contas':
                return jsonify(rows(db,'SELECT * FROM accounts WHERE store=? AND active=1 ORDER BY kind,name',(s,)))
            if endpoint=='usuarios':
                need(u,'administrar')
                data=rows(db,'SELECT name,role,stores,active,flags,discount,pin IS NOT NULL has_pin FROM f_users ORDER BY name')
                from app import USERS
                seen={x['name'] for x in data}
                for username,profile in USERS.items():
                    if username not in seen: data.append({'name':username,'role':profile['role'],'stores':js(profile['stores']),'active':1,'flags':'[]','discount':0,'has_pin':0})
                return jsonify(data)
            if endpoint=='orcamentos':
                return jsonify([quote_view(db,s,q) for q in rows(db,'SELECT * FROM f_quotes WHERE store=? ORDER BY id DESC LIMIT 200',(s,))])
            if endpoint=='pedidos':
                data=rows(db,"SELECT o.id,o.serial,o.actor,o.created,o.external,c.name customer,(SELECT COUNT(*) FROM f_parts p WHERE p.order_id=o.id) count,(SELECT COUNT(*) FROM f_parts p WHERE p.order_id=o.id AND p.seq>1 AND p.stage NOT IN ('Entregue','Cancelada')) extras,(SELECT COUNT(*) FROM f_parts p WHERE p.order_id=o.id AND p.stage='Cancelada') cancellations FROM f_orders o JOIN f_clients c ON c.id=o.client WHERE o.store=? ORDER BY o.id DESC LIMIT 300",(s,))
                for o in data:
                    x=o.pop('external')
                    o['source_ref']=x[len(COPY_PREFIX):] if is_copy(x) else None
                return jsonify(data)
            m=re.fullmatch(r'pedidos/(\d+)',endpoint)
            if m:
                data=detail(db,s,int(m[1]))
                if not finance:
                    data={'id':data['id'],'serial':data['serial'],'name':data['client_data']['name'],'copied':data['copied'],'source_ref':data['source_ref'],'parts':[production_view(x) for x in data['parts']]}
                return jsonify(data)
            raise Problem('Página não encontrada.',404)
        d=body()
        db.execute('BEGIN IMMEDIATE')
        nonce=request.headers.get('Idempotency-Key','')
        digest=None
        if nonce:
            if not re.fullmatch(r'[a-f0-9-]{36}',nonce): raise Problem('Identificador de operação inválido.')
            digest=hashlib.sha256((endpoint+'\n'+js(d)).encode()).hexdigest()
            existing=one(db,'SELECT * FROM f_requests WHERE store=? AND actor=? AND nonce=?',(s,n,nonce))
            if existing:
                if existing['request_hash']!=digest: raise Problem('Identificador já utilizado para outra operação.',409)
                return jsonify(obj(existing['result']))
        result={'message':'Registro salvo.'}
        if endpoint=='caixas': result=cash_action(db,s,n,u,d)
        elif endpoint=='clientes':
            name=text(d.get('name'))
            contact=re.sub(r'\D','',text(d.get('contact'),32))
            if not name or not 8<=len(contact)<=15: raise Problem('Informe nome e telefone completo do cliente.')
            existing=one(db,'SELECT id,name FROM f_clients WHERE store=? AND contact=?',(s,contact))
            if existing:
                if existing['name'].casefold()!=name.casefold(): raise Problem('Já existe um cliente com esse telefone.',409)
                result={'id':existing['id'],'message':'Cliente já cadastrado.'}
            else:
                cid=db.execute('INSERT INTO f_clients(store,name,contact) VALUES(?,?,?)',(s,name,contact)).lastrowid
                log(db,s,n,'cliente cadastrado',cid)
                result={'id':cid,'message':'Cliente cadastrado.'}
        elif endpoint=='catalogo/opcoes':
            need(u,'administrar')
            product=text(d.get('name'))
            if not product or not one(db,'SELECT 1 FROM products WHERE store=? AND name=?',(s,product)): raise Problem('Cadastre primeiro o produto no catálogo.')
            fabrics=d.get('fabrics'); sizes=d.get('sizes')
            if not isinstance(fabrics,list) or not isinstance(sizes,list) or len(fabrics)>30 or len(sizes)>60: raise Problem('Opções de produto inválidas.')
            if any(not isinstance(v,str) or not v.strip() or len(v)>60 for v in fabrics+sizes): raise Problem('Revise tecidos e tamanhos.')
            fabrics=list(dict.fromkeys(v.strip() for v in fabrics)); sizes=list(dict.fromkeys(v.strip() for v in sizes))
            if not sizes: raise Problem('Selecione ao menos um tamanho.')
            db.execute('INSERT INTO f_product_options(store,name,fabrics,sizes) VALUES(?,?,?,?) ON CONFLICT(store,name) DO UPDATE SET fabrics=excluded.fabrics,sizes=excluded.sizes',(s,product,js(fabrics),js(sizes)))
            log(db,s,n,'opções de produto',product,{'fabrics':fabrics,'sizes':sizes})
        elif endpoint=='catalogo':
            need(u,'administrar')
            product=text(d.get('name'))
            if not product: raise Problem('Informe o produto.')
            minimum=integer(d.get('minimum'),1,100000)
            price=money(d.get('price'))
            db.execute('INSERT INTO products(store,name,minimum,price) VALUES(?,?,?,?)',(s,product,minimum,price))
            log(db,s,n,'preço de catálogo',product,{'minimum':minimum,'price':price})
        elif endpoint=='contas':
            need(u,'administrar')
            name=text(d.get('name'))
            kind=d.get('kind')
            linked=None
            if not name or kind not in ('PIX','Maquininha'): raise Problem('Confira nome e tipo.')
            if kind=='Maquininha':
                linked=integer(d.get('linked'),1,10**12)
                if not one(db,"SELECT 1 FROM accounts WHERE id=? AND store=? AND kind='PIX' AND active=1",(linked,s)): raise Problem('Selecione a conta desta loja.')
            aid=db.execute('INSERT INTO accounts(store,kind,name,linked) VALUES(?,?,?,?)',(s,kind,name,linked)).lastrowid
            log(db,s,n,'destino cadastrado',aid,{'type':kind,'name':name})
        elif endpoint=='contas/transferir':
            need(u,'administrar')
            terminal=integer(d.get('terminal'),1,10**12)
            target=d.get('target')
            r=one(db,"SELECT * FROM accounts WHERE store=? AND id=? AND kind='Maquininha' AND active=1",(s,terminal))
            if not r or target not in u['stores'] or target==s: raise Problem('Selecione a maquininha desta loja e outra loja de destino.')
            linked=one(db,"SELECT * FROM accounts WHERE id=? AND store=? AND kind='PIX' AND active=1",(r['linked'],s))
            if not linked: raise Problem('Conta vinculada não encontrada.',409)
            if d.get('move_account') is True:
                if one(db,'SELECT 1 FROM accounts WHERE linked=? AND id<>? AND active=1',(r['linked'],terminal)):
                    raise Problem('A conta é compartilhada. Escolha uma conta já cadastrada na loja de destino.',409)
                db.execute('UPDATE accounts SET store=? WHERE id=?',(target,linked['id']))
                new_link=linked['id']
            else:
                new_link=integer(d.get('linked'),1,10**12)
                if not one(db,"SELECT id FROM accounts WHERE id=? AND kind='PIX' AND active=1 AND store=?",(new_link,target)):
                    raise Problem('Informe uma conta PIX válida na loja de destino.')
            db.execute('UPDATE accounts SET store=?,linked=? WHERE id=?',(target,new_link,terminal))
            log(db,s,n,'maquininha transferida',terminal,{'from':s,'to':target,'old':linked['id'],'linked':new_link})
            log(db,target,n,'maquininha recebida',terminal,{'from':s,'to':target,'linked':new_link})
        elif endpoint=='usuarios': result=user_save(db,s,n,d) if permitted(u,'administrar') else need(u,'administrar')
        elif endpoint=='config':
            need(u,'administrar')
            v=integer(d.get('validity'),1,365)
            dep=integer(d.get('deposit'),0,100)
            db.execute('INSERT INTO f_settings VALUES(?,?,?) ON CONFLICT(store) DO UPDATE SET validity=excluded.validity,deposit=excluded.deposit',(s,v,dep))
            log(db,s,n,'configuração',s,{'validity':v,'deposit':dep})
        elif endpoint=='orcamentos': result=quote(db,s,n,u,d)
        elif endpoint=='pedidos/importar':
            need(u,'administrar')
            if d.get('schema')!='dstak-os-teste/1': raise Problem('Use o formato de intercâmbio DSTAK de teste.')
            reference=text(d.get('external'),100)
            if not reference or is_copy(reference): raise Problem('Informe uma referência válida para a OS.')
            previous=one(db,'SELECT id FROM f_orders WHERE store=? AND external=?',(s,reference))
            if previous: return jsonify(detail(db,s,previous['id']))
            person=d.get('customer')
            if not isinstance(person,dict): raise Problem('Informe os dados do cliente.')
            name=text(person.get('name'))
            contact=re.sub(r'\D','',text(person.get('contact'),32))
            if not name or not 8<=len(contact)<=15: raise Problem('Informe nome e telefone do cliente.')
            exists=one(db,'SELECT * FROM f_clients WHERE store=? AND contact=?',(s,contact))
            if exists and exists['name'].casefold()!=name.casefold(): raise Problem('Confira o nome: telefone já vinculado a outro cadastro.',409)
            cid=exists['id'] if exists else db.execute('INSERT INTO f_clients(store,name,contact) VALUES(?,?,?)',(s,name,contact)).lastrowid
            oid=add_order(db,s,n,cid,text(d.get('notes'),1600),reference)
            pid=add_part(db,oid,n,price_lines(db,s,u,d),d)
            log(db,s,n,'importação de OS de teste',oid,{'reference':reference,'part':pid})
            result=detail(db,s,oid)
        elif endpoint=='pedidos':
            cid=integer(d.get('client'),1,10**12)
            client(db,s,cid)
            external=text(d.get('external'),100) or None
            if is_copy(external): raise Problem('Referência reservada para cópias de consulta.')
            if external and one(db,'SELECT 1 FROM f_orders WHERE store=? AND external=?',(s,external)): raise Problem('Essa referência já está vinculada a um pedido.',409)
            oid=add_order(db,s,n,cid,text(d.get('notes'),1600),external)
            pid=add_part(db,oid,n,price_lines(db,s,u,d),d)
            log(db,s,n,'pedido cadastrado',oid,{'external':external,'part':pid})
            result=detail(db,s,oid)
        elif (m:=re.fullmatch(r'orcamentos/(\d+)/(converter|revisar)',endpoint)):
            r=quote_row(db,s,int(m[1]))
            if r['converted']: raise Problem('Esse orçamento já gerou uma OS.',409)
            if m[2]=='revisar':
                if r['expires']>=today().isoformat(): raise Problem('O orçamento ainda está válido. Preserve os valores oferecidos.',409)
                d['client']=r['client']; d['notes']=d.get('notes',r['notes'])
                result=quote(db,s,n,u,d,r['id'])
            else:
                if r['expires']<today().isoformat(): raise Problem('Orçamento vencido. Revise a tabela de preços antes de converter.',409)
                oid=add_order(db,s,n,r['client'],r['notes'])
                pid=add_part(db,oid,n,(r['items'],r['gross'],r['total'],r['discount'],r['approval']),d)
                db.execute('UPDATE f_quotes SET converted=? WHERE id=?',(oid,r['id']))
                log(db,s,n,'orçamento convertido',r['id'],{'order':oid,'part':pid})
                result=detail(db,s,oid)
        elif (m:=re.fullmatch(r'pedidos/(\d+)/(extra|receber|estornar|autorizar-devolucao|realizar-devolucao|status)',endpoint)):
            o=order(db,s,int(m[1]))
            action=m[2]
            if is_copy(o['external']): raise Problem('Esta OS é uma cópia de consulta, sem movimentações.',409)
            if action=='extra':
                pid=add_part(db,o['id'],n,price_lines(db,s,u,d),d)
                log(db,s,n,'OS extra criada',pid,{'order':o['id']})
                result=detail(db,s,o['id'])
            elif action=='receber': result=collect(db,s,n,o,d)
            elif action=='estornar': result=refund(db,s,n,o,d)
            elif action=='autorizar-devolucao': result=authorize_refund(db,s,n,o,d)
            elif action=='realizar-devolucao': result=complete_refund(db,s,n,o,d)
            else:
                p=getpart(db,o['id'],integer(d.get('part'),1,10**12))
                stage=d.get('stage')
                if stage not in STAGES[1:-1] or p['stage'] in ('Cancelada','Entregue'): raise Problem('Etapa inválida ou encerrada.',409)
                x=next(x for x in part_list(db,o['id']) if x['id']==p['id'])
                if x['paid']*100<p['total']*settings(db,s)['deposit']: raise Problem('Ainda falta a entrada mínima para iniciar produção.',409)
                if stage=='Entregue' and (not finance or x['paid']<p['total']): raise Problem('Apenas o atendimento pode registrar entrega. Confira se a OS está quitada.',409)
                if not finance and (p['stage'] not in PRODUCTION_ROLES or not permitted(u,PRODUCTION_ROLES[p['stage']])): raise Problem('Você não tem permissão para movimentar a etapa atual.',403)
                if not finance and STAGES.index(stage)!=STAGES.index(p['stage'])+1: raise Problem('Encaminhe a OS para a próxima etapa.',409)
                art=link(d.get('artwork')) if d.get('artwork') else p['artwork']
                db.execute('UPDATE f_parts SET stage=?,artwork=? WHERE id=?',(stage,art,p['id']))
                log(db,s,n,'etapa atualizada',p['id'],{'before':p['stage'],'after':stage})
                result={'message':'Etapa atualizada.'}
        else: raise Problem('Operação não encontrada.',404)
        if nonce:
            db.execute('INSERT INTO f_requests VALUES(?,?,?,?,?)',(s,n,nonce,digest,js(result)))
        db.commit()
        return jsonify(result)
    except Problem as e:
        db.rollback()
        if isinstance(e,PinProblem):
            db.execute('BEGIN IMMEDIATE')
            failure(db,e.key,limit=6)
        return jsonify(error=e.message,**e.data),e.status
    except sqlite3.OperationalError as e:
        db.rollback()
        if 'locked' not in str(e).lower(): raise
        return jsonify(error='Caixa ocupado no momento. Atualize antes de tentar novamente.'),503
    finally: db.close()

@bp.get('/documentos/<kind>/<int:id>')
def document(kind,id):
    db=db_open()
    try:
        s,n,u=identity(db)
        finance=u['role']!='Produção' or permitted(u,'financeiro')
        if not finance and kind!='producao': abort(403)
        if kind=='orcamento':
            q=quote_view(db,s,quote_row(db,s,id))
            return render_template('document.html',kind=kind,store=s,q=q)
        if kind in ('interno','cliente','producao'):
            o=detail(db,s,id)
            if o['copied'] and kind!='producao': abort(404)
            p=None
            if kind=='producao':
                p=next((production_view(x) for x in o['parts'] if x['id']==request.args.get('os',type=int)),None)
                if not p: raise Problem('Escolha a OS vinculada a imprimir.',404)
                o={'serial':o['serial'],'copied':o['copied'],'source_ref':o['source_ref'],'client_data':{'name':o['client_data']['name']}}
            return render_template('document.html',kind=kind,store=s,o=o,p=p)
        if kind in ('caixa','dia'):
            if kind=='caixa':
                c=one(db,'SELECT * FROM cash WHERE id=? AND store=?',(id,s))
                if not c or (c['operator']!=n and not permitted(u,'relatorios')): abort(404)
                cs=[cash_summary(db,c,permitted(u,'relatorios'))]
            else: cs=report(db,s,n,u,request.args)
            return render_template('document.html',kind=kind,store=s,cs=cs)
        abort(404)
    except Problem as e: abort(e.status,description=e.message)
    finally: db.close()

SCHEMA+="""CREATE TABLE IF NOT EXISTS f_art(id INTEGER PRIMARY KEY, store TEXT NOT NULL, actor TEXT NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL);"""

@bp.route('/artes',methods=['POST'])
def upload_art():
    db=db_open()
    try:
        s,n,_=identity(db)
        upload=request.files.get('file')
        data=upload.read(4_000_001) if upload else b''
        kinds=[(b'\x89PNG\r\n\x1a\n','image/png'),(b'\xff\xd8\xff','image/jpeg')]
        mime=next((m for sig,m in kinds if data.startswith(sig)),None)
        if data[:4]==b'RIFF' and data[8:12]==b'WEBP': mime='image/webp'
        if not mime or not 0<len(data)<=4_000_000: raise Problem('Use PNG, JPEG ou WebP de até 4 MB.')
        db.execute('BEGIN IMMEDIATE')
        if val(db,'SELECT COALESCE(SUM(LENGTH(data)),0) FROM f_art WHERE store=?',(s,))+len(data)>40_000_000:
            raise Problem('Limite de imagens deste ambiente de testes atingido.',409)
        mid=db.execute('INSERT INTO f_art(store,actor,mime,data) VALUES(?,?,?,?)',(s,n,mime,data)).lastrowid
        db.commit()
        return jsonify(url=f'/artes/{mid}')
    except Problem as e: return jsonify(error=e.message),e.status
    finally: db.close()

@bp.get('/artes/<int:id>')
def get_art(id):
    from flask import Response
    db=db_open()
    try:
        s,_,_=identity(db)
        r=one(db,'SELECT mime,data FROM f_art WHERE id=? AND store=?',(id,s))
        if not r: abort(404)
        return Response(r['data'],mimetype=r['mime'])
    except Problem as e: abort(e.status)
    finally: db.close()


@bp.get('/intercambio/orcamento/<int:id>')
def exchange(id):
    db=db_open()
    try:
        s,_,u=identity(db)
        if u['role']=='Produção' and not permitted(u,'financeiro'): abort(403)
        q=quote_view(db,s,quote_row(db,s,id))
        data={'schema':'dstak-os-teste/1','external':f'ORC-{s}-{id}','expires':q['expires'],
              'customer':{k:q['client_data'][k] for k in ('name','contact')},'notes':q['notes'],
              'discount':q['discount'],'items':q['items'],'quoted_total':q['total']}
        response=jsonify(data)
        response.headers['Content-Disposition']=f'attachment; filename=orcamento-dstak-teste-{id}.json'
        return response
    except Problem as e: abort(e.status)
    finally: db.close()
