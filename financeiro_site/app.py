from flask import Flask, render_template_string, request, session, redirect
import os, secrets, hmac, sqlite3
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from flask import jsonify
from werkzeug.security import generate_password_hash, check_password_hash
USERS = {name: {"hash": generate_password_hash("dstak123"), "role": role, "stores": stores} for name, role, stores in [("teste","Master",("1","2","3")),("caixa1","Atendente",("1",)),("caixa2","Atendente",("2",)),("caixa3","Atendente",("3",))]}

app=Flask(__name__)
app.secret_key=os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax')
LOGIN = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DSTAK | Entrar</title><style>
*{box-sizing:border-box}body{margin:0;background:#101512;color:#f2f7f3;font:16px system-ui,sans-serif;color-scheme:dark;min-height:100dvh;display:grid;place-items:center;padding:24px}.shell{width:min(960px,100%);display:grid;grid-template-columns:1fr 1fr;border:1px solid #35443a;border-radius:24px;overflow:hidden;background:#1a211c}.brand{padding:48px;background:linear-gradient(145deg,#163b24,#101a13);display:flex;flex-direction:column;justify-content:space-between;min-height:540px}.logo{font-size:42px;font-weight:900;letter-spacing:-2px;color:#75ee96}.brand h1{font-size:34px;line-height:1.15}.muted,p{color:#bac9bf;line-height:1.5}.form{padding:42px}h2{font-size:28px;margin:12px 0 4px}label{display:block;font-weight:600;margin:20px 0 7px}input,select,button{font:inherit;border-radius:9px;padding:13px;border:1px solid #526258;background:#111713;color:white;width:100%}input:focus,select:focus,button:focus-visible{outline:2px solid #75ee96;outline-offset:2px}.password{display:flex;gap:6px}.password button{width:auto}.primary{background:#70e88f;color:#102317;font-weight:800;border:0;margin-top:24px;cursor:pointer}.secondary{background:none;border:0;color:#a7eab7;cursor:pointer;margin-top:8px}.tag{font-size:12px;color:#f5d28c}.error{color:#ffb3a8}.demo{border-top:1px solid #35443a;margin-top:24px;padding-top:14px;font-size:13px;color:#bac9bf}@media(max-width:700px){.shell{grid-template-columns:1fr}.brand{min-height:auto;padding:24px}.brand h1,.brand p{display:none}.form{padding:24px}.logo{font-size:32px}}
</style></head><body><div class="shell"><section class="brand"><div><div class="logo">DSTAK</div><span>GESTÃO INTEGRADA</span></div><div><h1>Seu atendimento, organizado do início ao fim.</h1><p>Caixa, orçamentos e financeiro em um só lugar.</p></div><span class="tag">AMBIENTE DE TESTES</span></section><section class="form"><h2>Bem-vindo</h2><p>Selecione sua loja e entre com seu usuário.</p><form method="post" action="/entrar"><label for="store">Loja</label><select id="store" name="store" required><option value="">Selecione a loja</option><option value="1">DSTAK Magazine (teste)</option><option value="2">Exclusive (teste)</option><option value="3">Loja 3 (teste)</option></select><label for="user">Usuário</label><input id="user" name="user" autocomplete="username" required placeholder="Digite seu usuário"><label for="pw">Senha</label><div class="password"><input id="pw" name="password" type="password" autocomplete="current-password" required placeholder="Digite sua senha"><button type="button" onclick="let p=document.getElementById('pw');p.type=p.type==='password'?'text':'password';this.textContent=p.type==='password'?'Mostrar':'Ocultar'">Mostrar</button></div>{% if error %}<p class="error" role="alert">{{error}}</p>{% endif %}<button class="primary">Entrar</button><button class="secondary" type="button" onclick="document.getElementById('recovery').hidden=false">Esqueci minha senha</button><p id="recovery" hidden>Recuperação por e-mail ainda não configurada neste ambiente de teste.</p></form><div class="demo">Acessos de teste: <b>teste</b> (Master), <b>caixa1</b>, <b>caixa2</b>, <b>caixa3</b> (respectivas lojas). Senha: <b>dstak123</b>. Não utilize dados reais.</div></section></div></body></html>"""

PAGE="""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>DSTAK Financeiro</title><style>
*{box-sizing:border-box}body{margin:0;background:#101311;color:#f3f6f3;font:16px system-ui,sans-serif;color-scheme:dark}aside{position:fixed;width:230px;inset:0 auto 0 0;background:#171d19;border-right:1px solid #303b32;padding:24px 16px}h1{color:#65e58b;font-size:24px;margin:0}small,p{color:#b5c2b8}nav{display:grid;gap:6px;margin-top:32px}button,select,input{font:inherit;border:1px solid #405247;border-radius:9px;padding:12px;color:#fff;background:#222c25}button{cursor:pointer;text-align:left}button:hover,button:focus-visible{border-color:#70e795}nav button.active{background:#294b34;color:#9bf5b3}main{margin-left:230px;padding:28px;max-width:1500px}header,.line{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}h2{margin:0;font-size:27px}h3{margin:0 0 12px}.tag{font-size:12px;color:#f5d28c;background:#40351e;padding:6px 10px;border-radius:6px}.panel,.tile{background:#1a211c;border:1px solid #344239;border-radius:13px;padding:22px}.panel{margin-top:20px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin-top:20px}.tile strong{display:block;font-size:25px;margin:10px 0}.primary{background:#64e58a;color:#102417;font-weight:750;border:0}.actions{display:flex;gap:10px;flex-wrap:wrap}.actions button{flex:1;min-width:145px}.muted{color:#b5c2b8;font-size:14px}.status{color:#f5d28c;font-weight:bold}.green{color:#80ed9e}label{display:block;margin:12px 0 5px}input{width:100%}dialog{width:min(440px,94vw);background:#1a211c;color:white;border:1px solid #52675a;border-radius:14px;padding:24px}dialog::backdrop{background:#000a}#message{min-height:24px;color:#a8edba}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:12px;border-bottom:1px solid #344239}section[hidden]{display:none}@media(max-width:760px){aside{position:static;width:auto;padding:16px}nav{display:flex;overflow:auto;margin-top:14px}nav button{white-space:nowrap}main{margin:0;padding:16px}.panel,.tile{padding:16px}}
</style></head><body><aside><h1>DSTAK</h1><small>Gestão financeira</small><nav id="nav"><button class="active" data-page="inicio">Visão geral</button><button data-page="caixa">Caixa</button><button data-page="orcamentos">Orçamentos</button><button data-page="recebimentos">Recebimentos</button><button data-page="relatorios">Relatórios</button>{% if session.role == "Master" %}<button data-page="configuracoes">Configurações</button>{% endif %}</nav></aside><main><header><div><small>Ambiente de avaliação</small><h2 id="title">Visão geral</h2></div><div><span class="tag">{{session.user}} · {{session.role}} · Loja {{session.store}}</span><form method="post" action="/sair" style="display:inline"><button>Sair</button></form></div></header><p>Escolha uma função para começar. Nenhuma operação nesta prévia movimenta dinheiro real.</p><section id="inicio"><div class="panel"><div class="line"><div><small>Caixa da sessão</small><h3 id="state" class="status">Caixa fechado</h3></div><button class="primary" onclick="go('caixa')">Acessar caixa →</button></div><p>Abra o caixa antes de registrar recebimentos em dinheiro.</p></div><div class="grid"><div class="tile"><small>Entradas</small><strong>R$ 0,00</strong><small>Recebimentos da sessão</small></div><div class="tile"><small>Saídas</small><strong>R$ 0,00</strong><small>Retiradas e devoluções</small></div><div class="tile"><small>Dinheiro inicial (simulado)</small><strong id="initial">R$ 0,00</strong><small>Valor contado na abertura</small></div></div><div class="panel"><h3>Acesso rápido</h3><div class="actions"><button onclick="go('orcamentos')">Novo orçamento</button><button onclick="go('recebimentos')">Receber pagamento</button><button onclick="go('relatorios')">Ver relatórios</button></div></div></section><section id="caixa" hidden><div class="panel"><h3>Controle de caixa</h3><p id="cashstatus">Nenhum caixa aberto nesta simulação.</p><div class="actions"><button class="primary" onclick="openCash()">Abrir caixa</button><button onclick="movement('withdraw')">Registrar retirada</button><button onclick="movement('supply')">Suprimento</button><button onclick="closeCash()">Fechar caixa</button></div><p id="message" role="status"></p><small>Dados de teste gravados temporariamente no servidor.</small><h3 style="margin-top:24px">Histórico do meu caixa</h3><pre id="history" style="white-space:pre-wrap"></pre></div></section><section id="orcamentos" hidden><div class="panel"><h3>Orçamentos</h3><p>Crie propostas sem abrir o caixa. A conversão em OS será integrada posteriormente.</p><form id="quoteform"><label>Cliente</label><input name="customer" required><label>Produto</label><select name="product" id="products" required></select><label>Quantidade</label><input name="quantity" type="number" min="1" required><label>Desconto (R$)</label><input name="discount" type="number" min="0" step=".01" value="0"><label>Validade (dias)</label><input name="validity" type="number" min="1" max="365" value="30"><button class="primary">Salvar orçamento</button></form><p id="quotemsg"></p><div id="quotes"></div></div></section><section id="recebimentos" hidden><div class="panel"><h3>Recebimentos</h3><p>Dinheiro, PIX, crédito e débito, vinculados ao pedido.</p><button onclick="movement('receive')">Registrar pagamento</button></div></section><section id="relatorios" hidden><div class="panel"><h3>Relatórios</h3><p>Conferência por loja, funcionário, caixa e forma de pagamento.</p><p id="expected"></p><div id="totals"></div><h3>Movimentações recentes</h3><div id="movements"></div></div></section>{% if session.role == "Master" %}<section id="configuracoes" hidden><div class="panel"><h3>Configurações</h3><p>Cadastros por loja e permissões de acesso.</p><h3>Produtos e faixas de preço</h3><form id="productform"><label>Produto</label><input name="name" required><label>Quantidade mínima</label><input name="minimum" type="number" min="1" value="1" required><label>Preço unitário (R$)</label><input name="price" type="number" min=".01" step=".01" required><button class="primary">Cadastrar faixa</button></form><p id="productmsg"></p><h3>Contas e maquininhas</h3><form id="accountform"><label>Tipo</label><select name="kind"><option>PIX</option><option>Maquininha</option></select><label>Identificação</label><input name="name" required maxlength="100"><label>Conta vinculada (para maquininha)</label><select name="linked" id="linked"><option value="">Selecione</option></select><button class="primary">Cadastrar</button></form><p id="accountmsg"></p><h3>Transferir maquininha e conta vinculada</h3><form id="transferform"><label>Maquininha</label><select name="terminal" id="terminals"></select><label>Loja de destino</label><select name="target"><option value="1">Loja 1</option><option value="2">Loja 2</option><option value="3">Loja 3</option></select><button>Transferir</button></form><p id="transfermsg"></p><div id="accountlist"></div><div class="actions"><button onclick="document.getElementById('accountform').scrollIntoView()">Contas PIX e maquininhas</button><button onclick="preview('Permissões')">Permissões</button></div></div></section>{% endif %}</main><dialog id="modal"><form id="form"><h3 id="mt"></h3><p id="desc"></p><div id="fields"><div id="movementfields" hidden><label>Forma de pagamento</label><select id="method"><option>Dinheiro</option><option>PIX</option><option>Crédito</option><option>Débito</option></select><label>Conta ou maquininha (PIX/cartão)</label><select id="destination"><option value="">Selecione</option></select><label>Motivo / descrição</label><input id="note" maxlength="300"><div id="customerfields"><label>Cliente</label><input id="customer"><label>Número do pedido</label><input id="orderref"></div></div><label id="ackbox" hidden><input id="ack" type="checkbox" style="width:auto"> Estou ciente de que existe outro caixa aberto.</label><label for="amount">Dinheiro contado (R$)</label><input id="amount" type="number" min="0" step=".01" required></div><div class="actions" style="margin-top:20px"><button type="button" onclick="modal.close()">Voltar</button><button id="confirm" class="primary">Confirmar</button></div></form></dialog><script>
const $=id=>document.getElementById(id),modal=$('modal');let opened=false,initial=0,mode='';const br=n=>n.toLocaleString('pt-BR',{style:'currency',currency:'BRL'});function go(p){document.querySelectorAll('main>section').forEach(s=>s.hidden=s.id!==p);document.querySelectorAll('nav button').forEach(b=>{b.classList.toggle('active',b.dataset.page===p);if(b.dataset.page===p)$('title').textContent=b.textContent})}document.querySelectorAll('nav button').forEach(b=>b.onclick=()=>go(b.dataset.page));function show(t,d,m){mode=m;document.getElementById("movementfields").hidden=true;document.getElementById('ackbox').hidden=true;document.getElementById('ack').checked=false;$('mt').textContent=t;$('desc').textContent=d;$('fields').hidden=!m;$('amount').disabled=!m;$('amount').value='';$('confirm').hidden=!m;modal.showModal()}function preview(t){show(t,'Função prevista para a próxima etapa. Esta tela ainda não registra operações.','')}function openCash(){if(opened){$('message').textContent='Já existe um caixa aberto nesta simulação.';return}show('Abrir caixa','Conte o dinheiro físico e informe o valor inicial.','open')}function closeCash(){if(!opened){$('message').textContent='Abra um caixa primeiro.';return}show('Fechar caixa','Conte novamente o dinheiro físico.','close')}function movement(m){show(m==='receive'?'Receber pagamento':m==='withdraw'?'Registrar sangria':'Registrar suprimento','Informe os dados da movimentação.',m);$('movementfields').hidden=false;$('customerfields').hidden=m!=='receive';$('method').disabled=m!=='receive';$('method').value='Dinheiro';$('note').value='';$('customer').value='';$('orderref').value='';}
async function refreshCash(){let r=await fetch('/api/caixa');let d=await r.json();$('expected').textContent='Dinheiro esperado no caixa atual: '+br(d.expected/100);let rows=d.movements||[];$('totals').textContent=['Dinheiro','PIX','Crédito','Débito'].map(m=>m+': '+br(rows.filter(x=>x.method===m&&x.kind==='receive').reduce((s,x)=>s+x.amount,0)/100)).join(' | ');$('movements').replaceChildren(...rows.map(x=>{let p=document.createElement('p');p.textContent=new Date(x.created).toLocaleString('pt-BR')+' · '+({receive:'Recebimento',withdraw:'Sangria',supply:'Suprimento'}[x.kind])+' · '+x.method+' · '+br(x.amount/100)+' · '+x.note+' '+(x.customer||'')+' '+(x.order_ref||'');return p}));opened=!!d.open;initial=d.open?d.open.initial/100:0;$('state').textContent=opened?'Caixa aberto':'Caixa fechado';$('initial').textContent=br(initial);$('cashstatus').textContent=opened?'Aberto em '+new Date(d.open.started).toLocaleString('pt-BR'):'Nenhum caixa aberto para este operador.';$('history').textContent=d.history.map(x=>new Date(x.started).toLocaleString('pt-BR')+' — '+(x.ended? 'Fechado '+new Date(x.ended).toLocaleString('pt-BR')+' | Contado: '+br(x.counted/100):'Aberto')).join('\n');}
$('form').onsubmit=async e=>{e.preventDefault();let r=await fetch('/api/caixa',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:mode,amount:$('amount').value,ack:document.getElementById('ack').checked,method:$('method').value,note:$('note').value,customer:$('customer').value,order:$('orderref').value,destination:$('destination').value})});let d=await r.json();if(!r.ok){$('desc').textContent=d.error;document.getElementById('ackbox').hidden=!d.ack;return;}modal.close();$('message').textContent=d.message;await refreshCash();};refreshCash();
{% if session.role == "Atendente" %}go("caixa");{% endif %}
async function catalog(){let r=await fetch('/api/catalogo');if(!r.ok)return;let d=await r.json();$('products').replaceChildren(...[...new Set(d.products.map(x=>x.name))].map(n=>new Option(n,n)));$('quotes').replaceChildren(...d.quotes.map(q=>{let p=document.createElement('p');p.textContent='#'+q.id+' · '+q.customer+' · '+q.product+' × '+q.quantity+' · '+br(q.total/100)+' · validade '+q.validity+' dias';return p}));}function bindForm(id,msg,action){let f=$(id);if(!f)return;f.onsubmit=async e=>{e.preventDefault();let r=await fetch('/api/catalogo',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...Object.fromEntries(new FormData(f)),action})});let d=await r.json();$(msg).textContent=d.error||d.message;if(r.ok){f.reset();catalog();}}}bindForm('productform','productmsg','product');bindForm('quoteform','quotemsg','quote');catalog();
async function accounts(){let r=await fetch('/api/contas');if(!r.ok)return;let d=await r.json();$('destination').replaceChildren(new Option('Selecione',''),...d.accounts.map(x=>new Option(x.kind+' · '+x.name,x.id)));if($('linked')){$('terminals').replaceChildren(...d.accounts.filter(x=>x.kind==='Maquininha').map(x=>new Option(x.name,x.id)));$('linked').replaceChildren(new Option('Selecione',''),...d.accounts.filter(x=>x.kind==='PIX').map(x=>new Option(x.name,x.id)));$('accountlist').replaceChildren(...d.accounts.map(x=>{let p=document.createElement('p');p.textContent=x.kind+' · '+x.name;return p}));}}if($('accountform'))$('accountform').onsubmit=async e=>{e.preventDefault();let r=await fetch('/api/contas',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});let d=await r.json();$('accountmsg').textContent=d.error||d.message;if(r.ok){e.target.reset();accounts()}};accounts();
if($('transferform'))$('transferform').onsubmit=async e=>{e.preventDefault();let r=await fetch('/api/transferir',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});let d=await r.json();$('transfermsg').textContent=d.error||d.message;if(r.ok)accounts();};
</script></body></html>"""
@app.get("/")
def home():
    if not session.get("demo") or session.get("user") not in USERS: return render_template_string(LOGIN,error=None)
    return render_template_string(PAGE)
@app.post("/entrar")
def entrar():
    name=request.form.get("user","").strip().lower()
    user=USERS.get(name)
    if not user or request.form.get("store") not in user["stores"] or not check_password_hash(user["hash"],request.form.get("password","")):
        return render_template_string(LOGIN,error="Confira a loja, o usuário e a senha."),401
    session.clear()
    session["demo"]=True
    session["user"]=name
    session["role"]=user["role"]
    session["store"]=request.form["store"]
    return redirect("/")
@app.post("/sair")
def sair():
    session.clear()
    return redirect("/")
@app.get("/saude")
def health():
    return {"status":"ok","ambiente":"financeiro-dstak-teste","operacional":False}

def cashdb():
    db=sqlite3.connect(os.environ.get("CASH_DB","/tmp/dstak-financeiro-test.sqlite"),timeout=10)
    db.row_factory=sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS cash (id INTEGER PRIMARY KEY, store TEXT NOT NULL, operator TEXT NOT NULL, started TEXT NOT NULL, ended TEXT, initial INTEGER NOT NULL, counted INTEGER, acknowledged INTEGER DEFAULT 0)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_open ON cash(store,operator) WHERE ended IS NULL")
    db.execute("CREATE TABLE IF NOT EXISTS movements (id INTEGER PRIMARY KEY, cash_id INTEGER NOT NULL, kind TEXT NOT NULL, method TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL, customer TEXT, order_ref TEXT, created TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, store TEXT, name TEXT, minimum INTEGER, price INTEGER)")
    db.execute("CREATE TABLE IF NOT EXISTS quotes (id INTEGER PRIMARY KEY, store TEXT, operator TEXT, customer TEXT, product TEXT, quantity INTEGER, unit INTEGER, discount INTEGER, total INTEGER, created TEXT, validity INTEGER)")
    if "destination" not in [x[1] for x in db.execute("PRAGMA table_info(movements)")]:
        try: db.execute("ALTER TABLE movements ADD COLUMN destination INTEGER")
        except sqlite3.OperationalError: pass
    db.execute("CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, store TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, linked INTEGER, active INTEGER DEFAULT 1)")
    db.execute("CREATE TABLE IF NOT EXISTS customer_credit (id INTEGER PRIMARY KEY, customer TEXT NOT NULL, store TEXT NOT NULL, operator TEXT NOT NULL, amount INTEGER NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL)")
    return db

@app.route("/api/caixa",methods=["GET","POST"])
def cash_api():
    name=session.get("user")
    store=session.get("store")
    if name not in USERS or store not in USERS[name]["stores"]: return jsonify(error="Entre novamente."),401
    db=cashdb()
    try:
        if request.method=="POST": db.execute("BEGIN IMMEDIATE")
        current=db.execute("SELECT * FROM cash WHERE store=? AND operator=? AND ended IS NULL",(store,name)).fetchone()
        if request.method=="GET":
            history=db.execute("SELECT * FROM cash WHERE store=? AND operator=? ORDER BY id DESC LIMIT 30",(store,name)).fetchall()
            return jsonify(open=dict(current) if current else None,history=[dict(x) for x in history],movements=[dict(x) for x in db.execute("SELECT m.* FROM movements m JOIN cash c ON c.id=m.cash_id WHERE c.store=? AND c.operator=? ORDER BY m.id DESC LIMIT 100",(store,name))],expected=expected_cash(db,current) if current else 0)
        data=request.get_json(silent=True) or {}
        try:
            value=Decimal(str(data.get("amount","")))
            if not value.is_finite() or value<0 or value>1000000 or value!=value.quantize(Decimal(".01")): raise ValueError()
            cents=int(value*100)
        except (InvalidOperation,ValueError): return jsonify(error="Informe um valor válido."),400
        now=datetime.now(timezone.utc).isoformat()
        if data.get("action")=="open":
            if current: return jsonify(error="Você já possui caixa aberto."),409
            other=db.execute("SELECT operator FROM cash WHERE store=? AND ended IS NULL",(store,)).fetchone()
            if other and data.get("ack") is not True: return jsonify(error="Existe outro caixa aberto nesta loja. Confirme para continuar.",ack=True),409
            db.execute("INSERT INTO cash(store,operator,started,initial,acknowledged) VALUES(?,?,?,?,?)",(store,name,now,cents,int(bool(other))))
            message="Caixa aberto com sucesso."
        elif data.get("action") in ("receive","withdraw","supply"):
            if not current: return jsonify(error="Abra seu caixa primeiro."),409
            kind=data["action"]
            method=data.get("method") if kind=="receive" else "Dinheiro"
            note=str(data.get("note","")).strip()[:300]
            customer=str(data.get("customer","")).strip()[:120]
            order_ref=str(data.get("order","")).strip()[:80]
            if cents<=0 or not note or method not in ("Dinheiro","PIX","Crédito","Débito") or (kind=="receive" and (not customer or not order_ref)): return jsonify(error="Preencha valor, motivo e dados obrigatórios."),400
            if kind=="withdraw" and cents>expected_cash(db,current): return jsonify(error="Saldo físico insuficiente."),409
            destination=None
            if method!="Dinheiro":
                account=db.execute("SELECT * FROM accounts WHERE id=? AND store=? AND active=1 AND kind=?",(data.get("destination"),store,"PIX" if method=="PIX" else "Maquininha")).fetchone()
                if not account: return jsonify(error="Selecione uma conta ou maquininha válida."),400
                destination=account["id"]
            db.execute("INSERT INTO movements(cash_id,kind,method,amount,note,customer,order_ref,created,destination) VALUES(?,?,?,?,?,?,?,?,?)",(current["id"],kind,method,cents,note,customer,order_ref,now,destination))
            message="Movimentação registrada."
        elif data.get("action")=="close":
            if not current: return jsonify(error="Não existe caixa aberto."),409
            db.execute("UPDATE cash SET ended=?,counted=? WHERE id=?",(now,cents,current["id"]))
            message="Caixa fechado. Diferença: R$ %.2f"%((cents-expected_cash(db,current))/100)
        else: return jsonify(error="Operação inválida."),400
        db.commit()
        return jsonify(message=message)
    finally: db.close()

def expected_cash(db,current):
    net=db.execute("SELECT COALESCE(SUM(CASE WHEN kind='withdraw' THEN -amount ELSE amount END),0) FROM movements WHERE cash_id=? AND method='Dinheiro'",(current["id"],)).fetchone()[0]
    return current["initial"]+net

@app.route("/api/catalogo",methods=["GET","POST"])
def catalog_api():
    name=session.get("user")
    store=session.get("store")
    if name not in USERS or store not in USERS[name]["stores"]: return jsonify(error="Entre novamente."),401
    db=cashdb()
    try:
        if request.method=="GET":
            return jsonify(products=[dict(x) for x in db.execute("SELECT * FROM products WHERE store=? ORDER BY name,minimum",(store,))],quotes=[dict(x) for x in db.execute("SELECT * FROM quotes WHERE store=? ORDER BY id DESC LIMIT 100",(store,))])
        d=request.get_json(silent=True) or {}
        try:
            if d.get("action")=="product":
                if USERS[name]["role"]!="Master": return jsonify(error="Acesso restrito."),403
                product=str(d.get("name","")).strip()[:120]
                minimum=int(d["minimum"])
                price=Decimal(str(d["price"]))
                if not product or minimum<1 or not price.is_finite() or price<=0 or price>1000000 or price!=price.quantize(Decimal(".01")): raise ValueError()
                db.execute("INSERT INTO products(store,name,minimum,price) VALUES(?,?,?,?)",(store,product,minimum,int(price*100)))
            elif d.get("action")=="quote":
                customer=str(d.get("customer","")).strip()[:120]
                quantity=int(d["quantity"])
                validity=int(d["validity"])
                discount=Decimal(str(d.get("discount",0)))
                if not customer or quantity<1 or quantity>100000 or not 1<=validity<=365 or not discount.is_finite() or discount<0 or discount>1000000 or discount!=discount.quantize(Decimal(".01")): raise ValueError()
                row=db.execute("SELECT * FROM products WHERE store=? AND name=? AND minimum<=? ORDER BY minimum DESC,id DESC LIMIT 1",(store,d.get("product"),quantity)).fetchone()
                if not row: return jsonify(error="Nenhuma faixa de preço disponível."),400
                off=int(discount*100)
                if off>row["price"]*quantity or (off and USERS[name]["role"]!="Master"): return jsonify(error="Desconto não autorizado."),403
                db.execute("INSERT INTO quotes(store,operator,customer,product,quantity,unit,discount,total,created,validity) VALUES(?,?,?,?,?,?,?,?,?,?)",(store,name,customer,row["name"],quantity,row["price"],off,row["price"]*quantity-off,datetime.now(timezone.utc).isoformat(),validity))
            else: raise ValueError()
        except (ValueError,KeyError,TypeError,InvalidOperation): return jsonify(error="Confira os campos informados."),400
        db.commit()
        return jsonify(message="Registro salvo.")
    finally: db.close()

@app.route("/api/contas",methods=["GET","POST"])
def accounts_api():
    name=session.get("user")
    store=session.get("store")
    if name not in USERS or store not in USERS[name]["stores"]: return jsonify(error="Entre novamente."),401
    db=cashdb()
    try:
        if request.method=="GET": return jsonify(accounts=[dict(x) for x in db.execute("SELECT * FROM accounts WHERE store=? AND active=1 ORDER BY kind,name",(store,))])
        if USERS[name]["role"]!="Master": return jsonify(error="Acesso restrito."),403
        d=request.get_json(silent=True) or {}
        kind=d.get("kind")
        label=str(d.get("name","")).strip()[:100]
        linked=None
        if not label or kind not in ("PIX","Maquininha"): return jsonify(error="Confira os campos."),400
        if kind=="Maquininha":
            row=db.execute("SELECT id FROM accounts WHERE id=? AND store=? AND kind='PIX' AND active=1",(d.get("linked"),store)).fetchone()
            if not row: return jsonify(error="Selecione a conta vinculada."),400
            linked=row["id"]
        db.execute("INSERT INTO accounts(store,kind,name,linked) VALUES(?,?,?,?)",(store,kind,label,linked))
        db.commit()
        return jsonify(message="Cadastro salvo.")
    finally: db.close()

@app.post("/api/transferir")
def transfer_account():
    if session.get("user") not in USERS or USERS[session["user"]]["role"]!="Master": return jsonify(error="Acesso restrito."),403
    d=request.get_json(silent=True) or {}
    store=session.get("store")
    target=d.get("target")
    if target not in ("1","2","3") or target==store: return jsonify(error="Selecione outra loja."),400
    db=cashdb()
    try:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT * FROM accounts WHERE id=? AND store=? AND kind='Maquininha' AND active=1",(d.get("terminal"),store)).fetchone()
        if not row: return jsonify(error="Maquininha inválida."),400
        if db.execute("SELECT 1 FROM accounts WHERE linked=? AND id<>? AND active=1",(row["linked"],row["id"])).fetchone(): return jsonify(error="Conta compartilhada com outra maquininha. Resolva o vínculo antes de transferir."),409
        db.execute("UPDATE accounts SET store=? WHERE id IN (?,?)",(target,row["id"],row["linked"]))
        db.commit()
        return jsonify(message="Transferência registrada. Movimentos anteriores preservados.")
    finally: db.close()
