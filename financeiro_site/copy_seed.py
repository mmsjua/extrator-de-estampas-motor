"""Optional, private, sanitized read-only snapshots for the staging release."""
from datetime import datetime, time
import hashlib
import json
import os
import re
from zoneinfo import ZoneInfo

COPY_PREFIX='COPIA-LEITURA-'
CATALOG=(('Camisa gola polo personalizada',7500),('Camisa gola careca sublimada',5500),('Regata personalizada para bloco',4500))
STAGES={'Design':'Design','Impressor':'Impressão','Produção':'Produção','Disponível para retirada':'Disponível para retirada','Finalizada':'Entregue'}
NOTICE='Cópia de consulta. Nenhum nome, telefone, arte ou pagamento real foi importado.'
def is_copy(external): return bool(external and external.startswith(COPY_PREFIX))

def seed_readonly(db):
    raw=os.environ.get('DSTAK_TEST_READONLY_ORDERS')
    if not raw: return
    marker=hashlib.sha256(raw.encode()).hexdigest()
    db.execute('CREATE TABLE IF NOT EXISTS f_copy_seed (marker TEXT PRIMARY KEY)')
    if db.execute('SELECT 1 FROM f_copy_seed WHERE marker=?',(marker,)).fetchone(): return
    source=json.loads(raw)
    if not isinstance(source,list) or len(source)>150: raise ValueError('Invalid staging snapshot')
    db.execute('BEGIN IMMEDIATE')
    try:
        if db.execute('SELECT 1 FROM f_copy_seed WHERE marker=?',(marker,)).fetchone():
            db.commit()
            return
        for name,price in CATALOG:
            if not db.execute('SELECT 1 FROM products WHERE store=? AND name=?',('1',name)).fetchone():
                db.execute('INSERT INTO products(store,name,minimum,price) VALUES(?,?,?,?)',('1',name,1,price))
        for ref,opened,due,stage,details in sorted(source,key=lambda x:int(x[0])):
            if not re.fullmatch(r'[0-9]{6}',ref) or stage not in STAGES or not 1<=len(details)<=30: raise ValueError('Invalid staging order')
            external=COPY_PREFIX+ref
            if db.execute('SELECT 1 FROM f_orders WHERE store=? AND external=?',('1',external)).fetchone(): continue
            order_date=datetime.combine(datetime.strptime(opened,'%d/%m/%Y').date(),time(),ZoneInfo('America/Recife')).isoformat()
            due_date='' if due=='—' else datetime.strptime(due,'%d/%m/%Y').date().isoformat()
            items=[]
            for name,total,raw_sizes in details:
                sizes=dict(raw_sizes)
                if not name or not 1<=total<=100000 or len(sizes)!=len(raw_sizes) or any(not x or type(n) is not int or n<1 for x,n in sizes.items()) or (sizes and sum(sizes.values())!=total): raise ValueError('Invalid staging sizes')
                items.append({'product':name[:120],'sizes':sizes,'quantity':total,'unit':0,'gross':0,'discount':0,'total':0,'collar':'','notes':''})
            contact='Cópia de teste '+ref
            cid=db.execute('INSERT INTO f_clients(store,name,contact) VALUES(?,?,?)',('1','Cliente fictício '+ref,contact)).lastrowid
            serial=int(ref)
            if db.execute('SELECT 1 FROM f_orders WHERE store=? AND serial=?',('1',serial)).fetchone():
                serial=db.execute('SELECT MAX(serial)+1 FROM f_orders WHERE store=?',('1',)).fetchone()[0]
            oid=db.execute('INSERT INTO f_orders(store,serial,client,actor,created,notes,external) VALUES(?,?,?,?,?,?,?)',
                ('1',serial,cid,'cópia de consulta',order_date,NOTICE,external)).lastrowid
            db.execute('INSERT INTO f_parts(order_id,seq,items,gross,total,approval,discount,due,artwork,stage,created,actor) VALUES(?,?,?,0,0,NULL,0,?,?,?,?,?)',
                (oid,1,json.dumps(items,ensure_ascii=False),due_date,'',STAGES[stage],order_date,'cópia de consulta'))
        db.execute('INSERT INTO f_copy_seed VALUES(?)',(marker,))
        db.commit()
    except BaseException:
        db.rollback()
        raise
