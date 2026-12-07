import os, re
from datetime import datetime
from decimal import Decimal
from flask import Flask,request,redirect,session,render_template_string,abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash,check_password_hash
app=Flask(__name__)
app.secret_key=os.environ['SECRET_KEY']
url=os.environ.get('DATABASE_URL','sqlite:////tmp/sistema-os-demo.db')
if url.startswith('postgres://'):url='postgresql+psycopg://'+url[11:]
if url.startswith('postgresql://'):url='postgresql+psycopg://'+url[13:]
app.config.update(SQLALCHEMY_DATABASE_URI=url,SQLALCHEMY_TRACK_MODIFICATIONS=False,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=7000000)
db=SQLAlchemy(app)
class Store(db.Model):
 id=db.Column(db.Integer,primary_key=True);name=db.Column(db.String(100));logo=db.Column(db.Text)
class User(db.Model):
 id=db.Column(db.Integer,primary_key=True);name=db.Column(db.String(80),unique=True);password=db.Column(db.String(255));store_id=db.Column(db.Integer);role=db.Column(db.String(15),default='loja')
class UserStoreBlock(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 user_id=db.Column(db.Integer,nullable=False)
 store_id=db.Column(db.Integer,nullable=False)
 __table_args__=(db.UniqueConstraint('user_id','store_id'),)
class Order(db.Model):
 id=db.Column(db.Integer,primary_key=True);store_id=db.Column(db.Integer);attendant=db.Column(db.String(100));client=db.Column(db.String(100));phone=db.Column(db.String(30));created=db.Column(db.DateTime,default=datetime.utcnow);delivery=db.Column(db.String(20));product=db.Column(db.String(40));collar=db.Column(db.String(40));sleeve=db.Column(db.String(30));sizes=db.Column(db.Text);notes=db.Column(db.Text);art=db.Column(db.Text);total=db.Column(db.Numeric(12,2));method=db.Column(db.String(30))
class Payment(db.Model):
 id=db.Column(db.Integer,primary_key=True);order_id=db.Column(db.Integer);amount=db.Column(db.Numeric(12,2));created=db.Column(db.DateTime,default=datetime.utcnow)
class RecoveryEmail(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 user_id=db.Column(db.Integer,unique=True,nullable=False)
 email=db.Column(db.String(255),unique=True,nullable=False)
class RecoveryToken(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 user_id=db.Column(db.Integer,nullable=False)
 digest=db.Column(db.String(64),unique=True,nullable=False)
 expires=db.Column(db.DateTime,nullable=False)
with app.app_context():db.create_all()
def me():return db.session.get(User,session.get('uid')) if session.get('uid') else None
def allowed_store(store_id):
 u=me()
 return bool(u and db.session.get(Store,store_id) and (u.role=='admin' or not UserStoreBlock.query.filter_by(user_id=u.id,store_id=store_id).first()))
def selected_store():
 u=me()
 if not u:return None
 sid=session.get('active_store',u.store_id)
 if not allowed_store(sid):sid=u.store_id if allowed_store(u.store_id) else next((x.id for x in Store.query.order_by(Store.id).all() if allowed_store(x.id)),None)
 return sid
def access(o):return allowed_store(o.store_id)
def visible_orders():
 sid=selected_store()
 return Order.query.filter_by(store_id=sid) if sid is not None else Order.query.filter(Order.id==-1)
def paid(o):return sum((x.amount for x in Payment.query.filter_by(order_id=o.id)),Decimal(0))
def pct(o):return round(100*float(paid(o)/o.total)) if o.total else 0
@app.before_request
def protect():
 import secrets
 if 'csrf' not in session:session['csrf']=secrets.token_hex(20)
 if request.method=='POST' and request.form.get('csrf')!=session['csrf']:abort(403)
 if request.endpoint not in ('setup','login','health','forgot_password','reset_password') and not me():return redirect('/login')
def page(title,body,**ctx):
 html='''<!doctype html><html lang="pt-br"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title><style>
@media screen{
body.dstak-app{background:#050807!important;color:#f7fff9!important;font-family:system-ui,-apple-system,Arial,sans-serif!important}
body.dstak-app header{display:none!important}
body.dstak-app main{background:transparent!important;box-shadow:none!important;border:0!important;max-width:620px!important;margin:0 auto!important;padding:22px 20px 95px!important;color:#fff!important}
body.dstak-app main>h2:first-child{font-size:25px!important;color:#fff!important;border:0!important;margin:4px 0 20px!important;padding:0!important}
body.dstak-app label{color:#f3fff6!important;font-size:14px!important;font-weight:700!important;margin:17px 0!important}
body.dstak-app input,body.dstak-app select,body.dstak-app textarea{display:block!important;width:100%!important;background:linear-gradient(135deg,#151a19,#242a2b)!important;color:#fff!important;border:1px solid #5c6665!important;border-radius:12px!important;min-height:56px!important;padding:15px!important;margin-top:8px!important;font-size:16px!important}
body.dstak-app input:focus,body.dstak-app select:focus,body.dstak-app textarea:focus{outline:2px solid #13d93f!important;outline-offset:1px!important}
body.dstak-app button,body.dstak-app .mobile-cta{background:#05d83d!important;color:#fff!important;font-size:18px!important;font-weight:800!important;border:0!important;border-radius:14px!important;min-height:57px!important;box-shadow:none!important}
body.dstak-app a{color:#20ed57}
body.dstak-app .mobile-auth{min-height:calc(100dvh - 120px);display:flex;flex-direction:column;justify-content:center}
body.dstak-app .mobile-brand{position:relative;text-align:center;padding:40px 12px 35px;margin-bottom:18px}
body.dstak-app .mobile-brand:before{content:"";position:absolute;top:0;left:-30px;width:85%;height:3px;background:#08e643;transform:rotate(-17deg);border-radius:100%}
body.dstak-app .mobile-brand strong{display:block;font-size:clamp(49px,13vw,77px);font-weight:950;font-style:italic;letter-spacing:-4px;line-height:1}
body.dstak-app .mobile-brand strong:after{content:"";display:block;width:60%;height:9px;background:#06d942;border-radius:100% 10% 100% 20%;margin:4px auto 0;transform:rotate(-6deg)}
body.dstak-app .mobile-brand span{display:block;font-size:21px;font-weight:750;letter-spacing:4px;margin-top:14px}
body.dstak-app .mobile-help{text-align:center;color:#b9c5bc;font-size:13px;margin:26px 0}
body.dstak-app .mobile-nav{position:fixed;bottom:0;left:0;right:0;background:#101314;border-top:1px solid #242b28;display:flex;justify-content:space-around;padding:12px 0 max(12px,env(safe-area-inset-bottom));z-index:100}
body.dstak-app .mobile-nav a{color:#e8eee9;text-decoration:none;text-align:center;font-size:11px;min-width:57px}
body.dstak-app .mobile-nav a b{display:block;font-size:22px;line-height:1.3;color:#0ee547}
body.dstak-app .mobile-grid{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:12px!important}
body.dstak-app .mobile-tile{background:linear-gradient(140deg,#1d2228,#12161b)!important;border:1px solid #303940!important;border-radius:17px!important;min-height:126px!important;text-align:center;align-items:center;padding:16px 8px!important;color:white!important}
body.dstak-app .mobile-tile.primary{background:linear-gradient(140deg,#00b832,#08e343)!important;border-color:#11ea4c!important}
body.dstak-app .mobile-tile span{font-size:32px!important}
body.dstak-app .mobile-order{background:#181c21!important;border:1px solid #2c3338!important}
body.dstak-app .mobile-welcome{color:#aebbb2!important}
body.dstak-app .art{background:#161d1b!important}
@media print{body.dstak-app .mobile-nav{display:none!important}}
}
</style><style>body{font:15px Arial;margin:0;background:#f2f5fa;color:#20314b}header{background:#203e68;color:white;padding:18px}nav{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}nav a{color:white;margin-right:6px;display:inline-block;padding:6px 3px}nav a[href='/stores']{background:#fff;color:#203e68;border-radius:6px;padding:7px 12px;font-weight:bold}main{max-width:900px;margin:20px auto;background:white;padding:22px;border-radius:10px}input,textarea,select{padding:10px;border:1px solid #aab9c9;border-radius:5px;max-width:100%;box-sizing:border-box}label{display:block;margin:10px 0}button{padding:10px 20px;background:#145bb2;color:white;border:0;border-radius:5px;cursor:pointer}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px} .art{height:340px;border:2px dashed #9caac0;display:flex;justify-content:center;align-items:center;overflow:hidden}.art img{max-width:100%;max-height:100%;object-fit:contain}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}@media(max-width:650px){.grid{grid-template-columns:1fr}}@media print{header,.no-print{display:none}main{margin:0;padding:0;max-width:none;border:0}h2{margin:2mm 0;font-size:16px}p{margin:2mm 0;font-size:11px}.art{height:105mm;break-inside:avoid} .art img{max-width:100%;max-height:100%;object-fit:contain}@page{size:A4 portrait;margin:9mm}}/* Visual renovado: somente telas, sem alterar OS impressa */
@media screen {
:root{font-synthesis:none}
*{box-sizing:border-box}
body{font-family:Inter,system-ui,-apple-system,"Segoe UI",Arial,sans-serif;background:#f3f6fb;color:#1c2b41;line-height:1.55}
header{background:linear-gradient(110deg,#102b50,#174c7a);padding:20px max(22px,calc((100vw - 1080px)/2));box-shadow:0 8px 22px #12345a20}
header>b{display:block;font-size:20px;letter-spacing:-.4px;font-weight:750}
nav{display:flex;flex-wrap:wrap;gap:7px;margin-top:15px}
nav a{color:#e6efff;text-decoration:none;margin:0;padding:9px 13px;border-radius:9px;font-size:13px;font-weight:600;transition:background .15s}
nav a:hover,nav a:focus-visible{background:#ffffff23;color:white}
nav a[href='/stores']{background:#e9f4ff;color:#124d84;padding:9px 14px;box-shadow:0 2px 7px #0000001a}
nav a[href='/stores']:hover{background:white}
main{max-width:1060px;margin:26px auto 55px;padding:30px 34px;border:1px solid #e6edf5;border-radius:18px;box-shadow:0 12px 36px #213c6010;background:white}
main>h2:first-child{font-size:25px;letter-spacing:-.6px;margin:0 0 22px;font-weight:750;color:#183455}
h3{color:#183455;font-size:17px;margin:25px 0 12px}
a{color:#1665ac}
input,select,textarea{background:#fff;border:1px solid #cbd7e6;border-radius:9px;padding:11px 12px;font:inherit;transition:border-color .15s,box-shadow .15s}
input:focus,select:focus,textarea:focus{outline:none;border-color:#357fd0;box-shadow:0 0 0 3px #3a83d21c}
label{font-size:13px;font-weight:650;color:#38506d}
label input,label select,label textarea{display:block;width:100%;margin-top:6px;font-weight:400;color:#1b2b40}
button{border:0;border-radius:9px;background:#1767b5;padding:11px 19px;font-weight:700;box-shadow:0 3px 8px #1767b526;transition:transform .15s,background .15s}
button:hover{background:#0d528f;transform:translateY(-1px)}
button:focus-visible{outline:3px solid #92c7ff}
table{width:100%;border:1px solid #e5ebf3;border-collapse:separate;border-spacing:0;border-radius:12px;overflow:hidden;font-size:14px}
th{background:#edf4fb;color:#36516d;font-size:12px;text-transform:uppercase;letter-spacing:.4px}
td,th{padding:13px 15px;border-bottom:1px solid #e7edf5}
tr:last-child td{border-bottom:0}
tr:nth-child(even) td{background:#fafcff}
tr:hover td{background:#f0f7ff}
fieldset{border-color:#dbe5f0!important;border-radius:12px!important;padding:14px!important}
.art{background:#f7faff;border:2px dashed #b6cce3;border-radius:12px;height:340px}
.os-sheet{box-shadow:0 0 0 1px #edf1f5;border-radius:7px;padding:14px}
@media(max-width:700px){header{padding:18px 15px}header>b{font-size:18px}nav{gap:4px}nav a{font-size:12px;padding:9px 10px}main{margin:12px 9px 35px;padding:19px 14px;border-radius:13px}main>h2:first-child{font-size:21px}.grid{grid-template-columns:1fr}td,th{padding:10px 8px;font-size:12px}table{display:block;overflow-x:auto;white-space:nowrap}.os-sheet{overflow-x:auto}}
}
/* Refinamento visual 29-11-2026: sem mudanças nas regras ou na impressão */
@media screen {
body{background:radial-gradient(circle at 90% 0%,#e5f0ff 0,transparent 36%),#f4f7fc}
header{background:linear-gradient(125deg,#10233e 0%,#174675 65%,#126caa 100%);border-bottom:1px solid #ffffff26}
header>b{font-size:clamp(19px,2.4vw,25px);letter-spacing:-.65px}
nav a{border:1px solid transparent}
nav a:hover,nav a:focus-visible{border-color:#ffffff40;background:#ffffff20}
main{box-shadow:0 20px 65px #183b6214,0 2px 8px #183b6208}
main>h2:first-child{padding-bottom:15px;border-bottom:1px solid #edf1f7}
button{background:linear-gradient(120deg,#1767b5,#0b80b8);letter-spacing:.1px}
button:active{transform:translateY(0)}
input,select,textarea{min-height:42px}
input:focus-visible,select:focus-visible,textarea:focus-visible{outline:2px solid #8ac5ff;outline-offset:1px}
a:focus-visible{outline:3px solid #7ebeff;outline-offset:3px}
@media(max-width:700px){main{box-shadow:0 8px 25px #183b6210}nav{gap:6px}nav a{border:1px solid #ffffff20}button{min-height:43px}}
@media(prefers-reduced-motion:reduce){button,input,select,textarea,nav a{transition:none!important}}
}

/* OS DSTAK: identidade escura verde-lima apenas nas telas */
@media screen {
body{background:#101611;color:#e9f3e7}
header{background:linear-gradient(125deg,#101810,#1c2a1d);border-bottom:1px solid #405d32}
header>b{color:#a6ed50}
nav a{color:#e1efda}
nav a[href='/stores']{background:#a6ed50;color:#14200f}
main{background:#1b241d;color:#e9f3e7;border-color:#354735;box-shadow:0 16px 48px #0005}
main>h2:first-child,h3,label{color:#dcefd5}
a{color:#b4f26c}
input,select,textarea{background:#111a13;color:#f0f8ed;border-color:#4a6049}
input:focus,select:focus,textarea:focus{border-color:#a6ed50;box-shadow:0 0 0 3px #a6ed5030}
button{background:#a6ed50;color:#14200f;box-shadow:none}
button:hover{background:#c2fa7d;color:#14200f}
th{background:#263626;color:#d9f5c4}
table{border-color:#3e513c}
td,th{border-bottom-color:#3e513c}
tr:nth-child(even) td{background:#222f23}
tr:hover td{background:#314332}
.art{background:#152017;border-color:#648b4a}
.os-sheet{background:white;color:#273849}
.os-sheet .os-bar{background:#8198a4;color:white}
.os-sheet .os-field,.os-sheet .os-choices,.os-sheet .os-sizes,.os-sheet .os-notes{color:#273849}
}
</style><header><b>OS DSTAK</b>{% if me %}<nav><a href="/">Pedidos</a><a href="/new">Nova OS</a><a href="/search">Pesquisar</a><a href="/finance">Balanço</a><a href="/reports">Relatórios</a><a href="/stores">Outras Lojas</a>{% if me.role=='admin' %}<a href="/admin">Administração</a>{% endif %}<a href="/logout">Sair</a></nav>{% endif %}</header><main><h2>{{title}}</h2>'''+body+'''</main>{% if mobile_ui and me %}<nav class="mobile-nav"><a href="/mobile"><b>⌂</b>Início</a><a href="/"><b>☷</b>Pedidos</a><a href="/new"><b>⊕</b>Nova OS</a><a href="/reports"><b>▥</b>Relatórios</a><a href="/stores"><b>♙</b>Lojas</a></nav>{% endif %}<style>
@media screen and (max-width:650px){
body{font-size:16px}
header{padding:12px 14px}
header nav{gap:5px}
header nav a{font-size:12px;padding:8px}
main{margin:8px;padding:16px 12px 80px;border-radius:12px}
main>h2:first-child{font-size:21px}
input,select,textarea,button{font-size:16px;min-height:44px}
input:not([type=checkbox]),select,textarea{width:100%}
button{min-height:48px}
table{display:block;overflow-x:auto;-webkit-overflow-scrolling:touch}
.art{height:240px}
form .grid{grid-template-columns:1fr}
}
</style></html>'''
 html=html.replace('<body>', '<body class="dstak-app">') if request.path in ('/setup','/login','/mobile','/new','/stores') else html
 return render_template_string(html,title=title,me=me(),mobile_ui=request.path in ('/mobile','/new','/stores'),csrf=session['csrf'],**ctx)

# Interface mobile isolada: não modifica as rotas de desktop.
@app.route('/mobile')
def mobile_home():
 orders=visible_orders().order_by(Order.id.desc()).limit(12).all()
 store=db.session.get(Store,selected_store()) if selected_store() else None
 return page('DSTAK no celular','''<style>
@media screen {
body{background:#0b1511;color:#f2fff5}
header{background:#10251b;padding:14px 18px}
header nav{display:none}
main{margin:0 auto;padding:18px 16px 100px;background:#0b1511;border:0;box-shadow:none;max-width:640px}
main>h2:first-child{color:#f3fff6;font-size:24px}
.mobile-welcome{color:#a9c8b5;margin-bottom:18px}
.mobile-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.mobile-tile{display:flex;flex-direction:column;justify-content:center;min-height:112px;padding:18px 14px;border-radius:17px;background:#183628;color:white;text-decoration:none;font-size:17px;font-weight:700}
.mobile-tile span{font-size:27px;margin-bottom:9px}
.mobile-tile.primary{background:#23a75b;color:#06190d}
.mobile-list{margin-top:24px}
.mobile-list h3{color:#fff}
.mobile-order{display:flex;justify-content:space-between;gap:12px;background:#14271d;padding:15px;border-radius:12px;margin-bottom:9px;color:#fff;text-decoration:none}
.mobile-order small{color:#a6c7b0}
.mobile-bottom{position:fixed;bottom:0;left:0;right:0;background:#10251b;display:flex;justify-content:space-around;padding:12px 4px max(12px,env(safe-area-inset-bottom));z-index:50;border-top:1px solid #305641}
.mobile-bottom a{color:#d6ffe1;text-decoration:none;font-size:13px;text-align:center;min-width:65px}
}
@media print{.mobile-bottom{display:none}}
</style>
<p class="mobile-welcome">Loja: <strong>{{store_name}}</strong></p>
<div class="mobile-grid">
<a class="mobile-tile primary" href="/new"><span>＋</span>Nova OS</a>
<a class="mobile-tile" href="/"><span>📋</span>Pedidos</a>
<a class="mobile-tile" href="/search"><span>🔎</span>Pesquisar</a>
<a class="mobile-tile" href="/stores"><span>🏬</span>Trocar loja</a>
<a class="mobile-tile" href="/reports"><span>📊</span>Relatórios</a>
{% if me.role=='admin' %}<a class="mobile-tile" href="/admin"><span>⚙️</span>Administração</a>{% endif %}
</div>
<section class="mobile-list"><h3>Últimos pedidos</h3>
{% for o in orders %}<a class="mobile-order" href="/os/{{o.id}}"><span><b>OS {{'%06d'|format(o.id)}}</b><br><small>{{o.client}}</small></span><small>{{pct(o)}}% pago</small></a>{% else %}<p>Nenhum pedido nesta loja.</p>{% endfor %}
</section>
<nav class="mobile-bottom"><a href="/mobile">⌂<br>Início</a><a href="/new">＋<br>Nova OS</a><a href="/search">⌕<br>Buscar</a><a href="/stores">▦<br>Lojas</a></nav>
''',orders=orders,pct=pct,store_name=store.name if store else 'Sem loja')

@app.route('/health')
def health():return {'ok':True}
@app.route('/setup',methods=['GET','POST'])
def setup():
 if User.query.first():abort(404)
 if request.method=='POST':
  if len(request.form.get('password',''))<3:return 'Senha mínima de 3 caracteres',400
  s=Store(name=request.form['store']);db.session.add(s);db.session.flush();db.session.add(User(name=request.form['name'],password=generate_password_hash(request.form['password']),store_id=s.id,role='admin'));db.session.commit();return redirect('/login')
 return page('Primeiro acesso','''<section class="mobile-auth"><div class="mobile-brand"><strong>DSTAK</strong><span>OS MOBILE</span></div><h2 style="text-align:center;color:#fff">Configurar primeira loja</h2><p class="mobile-help">Crie o acesso inicial somente para este ambiente de testes.</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Loja<input name="store" placeholder="Nome da loja" required></label><label>Usuário administrador<input name="name" placeholder="Nome de usuário" autocomplete="username" required></label><label>Senha<input name="password" type="password" minlength="3" placeholder="Crie uma senha exclusiva" autocomplete="new-password" required></label><button style="width:100%;margin-top:20px">Criar acesso</button></form><p class="mobile-help">Acesso ao sistema de Ordens de Serviço</p></section>''')
def allowed_login_store(u, raw_store):
 try: sid=int(raw_store)
 except (ValueError,TypeError): return False
 return bool(db.session.get(Store,sid) and (u.role=='admin' or (u.store_id==sid and not UserStoreBlock.query.filter_by(user_id=u.id,store_id=sid).first())))
@app.route('/login',methods=['GET','POST'])
def login():
 if not User.query.first():return redirect('/setup')
 if request.method=='POST':
  u=User.query.filter_by(name=request.form.get('name')).first()
  if u and check_password_hash(u.password,request.form.get('password','')) and allowed_login_store(u,request.form.get('store')):session.clear();session['uid']=u.id;session['active_store']=int(request.form.get('store',u.store_id));return redirect('/mobile')
 return page('Acessar DSTAK','''<section class="mobile-auth"><div class="mobile-brand"><strong>DSTAK</strong><span>OS MOBILE</span></div><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Loja<select name="store" required>{% for store in stores %}<option value="{{store.id}}">{{store.name}}</option>{% endfor %}</select></label><label>Usuário<input name="name" autocomplete="username" placeholder="Usuário" required></label><label>Senha<input type="password" name="password" autocomplete="current-password" placeholder="Senha" required></label><button type="submit" style="width:100%;margin-top:24px">➜ Entrar</button></form><p class="mobile-help"><a href="/forgot-password">Esqueci minha senha</a></p><p class="mobile-help">Acesso ao sistema de Ordens de Serviço</p></section>''',stores=Store.query.order_by(Store.name).all())
@app.route('/forgot-password',methods=['GET','POST'])
def forgot_password():
 import secrets,hashlib,smtplib
 from email.message import EmailMessage
 from datetime import timedelta
 notice=''
 if request.method=='POST':
  address=request.form.get('email','').strip().lower()
  entry=RecoveryEmail.query.filter_by(email=address).first()
  if entry and all(os.environ.get(k) for k in ('SMTP_HOST','SMTP_FROM')):
   raw=secrets.token_urlsafe(32)
   token=RecoveryToken(user_id=entry.user_id,digest=hashlib.sha256(raw.encode()).hexdigest(),expires=datetime.utcnow()+timedelta(minutes=30))
   RecoveryToken.query.filter_by(user_id=entry.user_id).delete()
   db.session.add(token);db.session.commit()
   msg=EmailMessage()
   msg['Subject']='OS DSTAK - Recuperação de senha'
   msg['From']=os.environ['SMTP_FROM']
   msg['To']=entry.email
   msg.set_content('Para redefinir sua senha, acesse este link (válido por 30 minutos):\\n'+request.url_root.rstrip('/')+'/reset-password/'+raw)
   try:
    host=os.environ['SMTP_HOST'];port=int(os.environ.get('SMTP_PORT','587'))
    if port==465:
     with smtplib.SMTP_SSL(host,port,timeout=10) as smtp:
      if os.environ.get('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.environ.get('SMTP_PASSWORD',''))
      smtp.send_message(msg)
    else:
     with smtplib.SMTP(host,port,timeout=10) as smtp:
      smtp.starttls()
      if os.environ.get('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.environ.get('SMTP_PASSWORD',''))
      smtp.send_message(msg)
   except Exception:
    app.logger.exception('Falha no envio de recuperação de senha')
  notice='Se o e-mail estiver cadastrado e o envio estiver configurado, você receberá um link de recuperação.'
 return page('Recuperar senha','''<section style="max-width:460px"><p>{{notice}}</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>E-mail cadastrado<input type="email" name="email" required autocomplete="email"></label><button>Enviar link de recuperação</button></form><p><a href="/login">Voltar ao login</a></p></section>''',notice=notice)
@app.route('/reset-password/<token>',methods=['GET','POST'])
def reset_password(token):
 import hashlib
 record=RecoveryToken.query.filter_by(digest=hashlib.sha256(token.encode()).hexdigest()).first()
 if not record or record.expires<datetime.utcnow():return 'Link inválido ou expirado.',400
 if request.method=='POST':
  password=request.form.get('password','')
  if len(password)<3:return 'Senha mínima de 3 caracteres.',400
  u=db.session.get(User,record.user_id)
  if not u:return 'Usuário não encontrado.',400
  u.password=generate_password_hash(password)
  RecoveryToken.query.filter_by(user_id=u.id).delete()
  db.session.commit()
  return redirect('/login')
 return page('Nova senha','''<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Nova senha<input type="password" name="password" minlength="3" required autocomplete="new-password"></label><button>Salvar nova senha</button></form>''')
@app.route('/logout')
def logout():session.clear();return redirect('/login')
@app.route('/')
def home():
 orders=visible_orders().order_by(Order.id.desc()).limit(100).all()
 return page('Pedidos','''<p><b>Loja atual: {{store_name}}</b></p><div class="no-print" style="display:flex;flex-wrap:wrap;gap:12px;margin:14px 0"><a href="/stores" style="display:inline-block;background:#145bb2;color:#fff;padding:13px 18px;border-radius:7px;font-weight:bold;text-decoration:none">🏬 Outras Lojas — Ver pedidos de outra loja</a><a href="/new" style="padding:13px 8px">+ Abrir pedido</a></div><table><tr><th>OS</th><th>Cliente</th><th>Pagamento</th></tr>{% for o in orders %}<tr><td><a href="/os/{{o.id}}">{{'%06d'|format(o.id)}}</a></td><td>{{o.client}}</td><td>{{pct(o)}}% pago</td></tr>{% endfor %}</table>''',orders=orders,pct=pct,store_name=(db.session.get(Store,selected_store()).name if selected_store() else 'Sem acesso'))
FORM='''<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><div class="grid"><label>Atendente<input name="attendant" value="{{o.attendant if o else ''}}" required></label><label>Cliente<input name="client" value="{{o.client if o else ''}}" required></label><label>WhatsApp<input name="phone" value="{{o.phone if o else ''}}"></label><label>Data de entrega<input type="date" name="delivery" value="{{o.delivery if o else ''}}"></label><label>Tipo de confecção<select name="product"><option value="">Selecione</option>{% for tipo in ["Sublimação","Bordado","Serigrafia"] %}<option value="{{tipo}}" {% if o and o.product==tipo %}selected{% endif %}>{{tipo}}</option>{% endfor %}</select></label><label>Gola<select name="collar"><option>Careca</option><option>Polo</option><option>V</option></select></label><label>Manga<select name="sleeve"><option>Curta</option><option>Longa</option></select></label></div><fieldset style="border:1px solid #ccd6e2;border-radius:8px;margin:12px 0"><legend><b>Tamanhos e quantidades</b></legend><div style="font-size:12px;color:#526477">Preencha somente os tamanhos solicitados. Para pedidos antigos, o texto salvo continua disponível abaixo.</div><div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(72px,1fr));gap:6px">{% for t in ['2','4','6','8','10','12','14','16','P','M','G','GG','EX'] %}<label style="font-size:12px;text-align:center">{{t}}<input type="number" min="0" name="size_{{t}}" style="width:100%" placeholder="Qtd."></label>{% endfor %}</div><label>Resumo dos tamanhos<textarea name="sizes" id="sizes" rows="2" style="width:100%">{{o.sizes if o else ''}}</textarea></label></fieldset><label><b>ARTE — espaço ampliado</b> (Ctrl+V ou escolher arquivo)<input type="file" id="file" accept="image/*"></label><div class="art" id="area" tabindex="0"><img id="img" src="{{o.art if o and o.art else ''}}"></div><input type="hidden" name="art" id="art" value="{{o.art if o and o.art else ''}}"><label>Observações<textarea name="notes" style="width:100%">{{o.notes if o else ''}}</textarea></label><div class="grid"><label>Valor total<input name="total" type="number" step=".01" min="0" value="{{o.total if o else ''}}" required></label><label>Pagamento recebido agora<input name="entry" type="number" step=".01" min="0" value="0"></label><label>Forma de pagamento<select name="method"><option>Pix</option><option>Dinheiro</option><option>Cartão</option></select></label></div><button>Salvar</button></form><script>document.querySelectorAll('[name^="size_"]').forEach(el=>el.addEventListener('input',()=>{let parts=[...document.querySelectorAll('[name^="size_"]')].filter(x=>Number(x.value)>0).map(x=>x.name.slice(5)+': '+x.value);document.getElementById('sizes').value=parts.join(' | ')}));function add(f){if(!f||!f.type.startsWith('image/'))return;let r=new FileReader;r.onload=()=>{document.getElementById('img').src=r.result;document.getElementById('art').value=r.result};r.readAsDataURL(f)}document.getElementById('file').onchange=e=>add(e.target.files[0]);document.getElementById('area').addEventListener('paste',e=>{for(let i of e.clipboardData.items)if(i.type.startsWith('image/')){add(i.getAsFile());e.preventDefault();break}});</script>'''
def save(o):
 f=request.form
 for k in ('attendant','client','phone','delivery','product','collar','sleeve','sizes','notes','method'):setattr(o,k,f.get(k,''))
 if f.get('art','').startswith('data:image/') and len(f['art'])<5000000:o.art=f['art']
 try:total=Decimal(f.get('total') or 0);entry=Decimal(f.get('entry') or 0)
 except:abort(400)
 if total<0 or entry<0 or entry>total-paid(o):abort(400)
 o.total=total;db.session.flush()
 if entry:db.session.add(Payment(order_id=o.id,amount=entry))
@app.route('/new',methods=['GET','POST'])
def new():
 if request.method=='POST':
  o=Order(store_id=selected_store());db.session.add(o);save(o);db.session.commit();return redirect('/os/'+str(o.id))
 return page('Nova OS',FORM,o=None)
@app.route('/os/<int:id>/edit',methods=['GET','POST'])
def edit(id):
 o=db.get_or_404(Order,id)
 if not access(o):abort(403)
 if request.method=='POST':save(o);db.session.commit();return redirect('/os/'+str(id))
 return page('Editar OS',FORM,o=o)
@app.route('/os/<int:id>')
def detail(id):
 o=db.get_or_404(Order,id)
 if not access(o):abort(403)
 s=db.session.get(Store,o.store_id)
 return page('OS %06d'%id,'''<style>
.os-sheet{font:12px Arial,sans-serif;color:#273849;background:white;max-width:794px;margin:auto}.os-sheet *{box-sizing:border-box}
.os-top{display:flex;justify-content:space-between;align-items:start;border-bottom:5px solid #728a98;padding-bottom:12px}
.os-top h1{font-size:29px;margin:0;color:#5b707b;letter-spacing:.5px}.os-sub{color:#687b85}.os-number{border:1px solid #cad5da;padding:13px;min-width:130px;text-align:center}
.os-fields{display:grid;grid-template-columns:1fr 1fr;border:1px solid #cbd6dc;margin-top:9px}
.os-field{padding:8px;border:1px solid #e2e8eb;min-height:28px}.os-field.wide{grid-column:span 2}
.os-bar{background:#8198a4;color:white;font-weight:bold;padding:6px 9px;text-transform:uppercase;letter-spacing:.4px}
.os-main{display:grid;grid-template-columns:2fr 1fr;gap:10px;margin-top:12px}
.os-art{height:420px;border:1px solid #cbd6dc;display:flex;align-items:center;justify-content:center;overflow:hidden}
.os-art img{max-width:100%;max-height:100%;object-fit:contain}
.os-choices{border:1px solid #cbd6dc;padding:10px;min-height:398px;line-height:1.8}
.os-choices b{color:#526977}.os-choices p{margin:5px 0 11px}
.os-section{margin-top:12px}.os-sizes{border:1px solid #cbd6dc;padding:12px;min-height:85px;white-space:pre-wrap}
.os-notes{border:1px solid #cbd6dc;padding:10px;min-height:45px;white-space:pre-wrap}
.os-logo{max-height:44px;max-width:160px;object-fit:contain}
@media(max-width:650px){.os-sheet{min-width:550px}.os-main{grid-template-columns:2fr 1fr}}
@media print{@page{size:A4 portrait;margin:8mm}html,body{width:100%;background:white}main{width:auto!important;box-shadow:none!important}.os-sheet{width:100%;max-width:none;break-inside:avoid}.os-sheet{font-size:10px}.os-top h1{font-size:24px}.os-art{height:91mm}.os-choices{min-height:87mm}.os-sizes{min-height:19mm}.os-section{margin-top:8px}.os-bar{padding:4px 7px}.os-fields{margin-top:5px}.os-field{padding:5px;min-height:18px}.os-notes{min-height:14mm}.no-print{display:none!important}}
</style>
<div class="os-sheet">
<div class="os-top"><div>{% if s.logo %}<img class="os-logo" src="{{s.logo}}">{% endif %}<h1>ORDEM DE SERVIÇO</h1><div class="os-sub">Confecção e personalização</div></div><div class="os-number"><b>Nº DA OS</b><p>{{'%06d'|format(o.id)}}</p></div></div>
<div class="os-fields"><div class="os-field wide"><b>Nome do cliente:</b> {{o.client}}</div><div class="os-field"><b>Telefone / WhatsApp:</b> {{o.phone}}</div><div class="os-field"><b>Atendente:</b> {{o.attendant}}</div><div class="os-field"><b>Data do pedido:</b> {{o.created.strftime('%d/%m/%Y') if o.created else ''}}</div><div class="os-field"><b>Data de entrega:</b> {{o.delivery}}</div></div>
<div class="os-main"><div><div class="os-bar">ARTE</div><div class="os-art">{% if o.art %}<img src="{{o.art}}">{% endif %}</div></div>
<div><div class="os-bar">INFORMAÇÕES DA CONFECÇÃO</div><div class="os-choices"><b>Tipo de confecção</b><p>{{o.product or '________________'}}</p><b>Gola</b><p>{{o.collar or '________________'}}</p><b>Manga</b><p>{{o.sleeve or '________________'}}</p><b>Bolso / Zíper</b><p>________________</p><b>Detalhes adicionais</b><p>________________</p></div></div></div>
<div class="os-section"><div class="os-bar">TAMANHOS E QUANTIDADES</div><div class="os-sizes"><b>Infantil:</b> 2　4　6　8　10　12　14　16<br><b>Adulto:</b> P　M　G　GG　EX<br><b>Quantidades solicitadas:</b> {{o.sizes}}</div></div>
<div class="os-section"><div class="os-bar">OBSERVAÇÕES</div><div class="os-notes">{{o.notes}}</div></div>
<div class="os-section"><div class="os-bar">APROVAÇÃO E PAGAMENTO</div><div class="os-fields"><div class="os-field"><b>Aprovação da arte:</b> ( ) Sim ( ) Não</div><div class="os-field"><b>Pagamento:</b> {{pct(o)}}% recebido</div></div></div>
</div>
<div class="no-print" style="margin-top:20px"><button onclick="window.print()">Imprimir / PDF</button> <a href="/os/{{o.id}}/edit">Editar</a><p><b>Interno:</b> R$ {{o.total}} total | R$ {{paid(o)}} recebido | R$ {{o.total-paid(o)}} restante</p><form method="post" action="/os/{{o.id}}/pay"><input type="hidden" name="csrf" value="{{csrf}}"><input name="amount" type="number" min=".01" step=".01" placeholder="Novo pagamento"><button>Registrar</button></form></div>''',o=o,s=s,pct=pct,paid=paid)

@app.route('/os/<int:id>/pay',methods=['POST'])
def pay(id):
 o=db.get_or_404(Order,id)
 if not access(o):abort(403)
 try:a=Decimal(request.form.get('amount') or 0)
 except:abort(400)
 if a<=0 or a>o.total-paid(o):abort(400)
 db.session.add(Payment(order_id=id,amount=a));db.session.commit();return redirect('/os/'+str(id))
@app.route('/search')
def search():
 q=request.args.get('q','').strip();orders=[]
 if q:
  orders=[o for o in visible_orders().order_by(Order.id.desc()).all() if (q.lower() in (o.client or '').lower() or q in str(o.id).zfill(6) or (any(c.isdigit() for c in q) and re.sub(r'\D','',q) in re.sub(r'\D','',o.phone or '')))][:100]
 return page('Pesquisar OS','''<form><input name="q" value="{{q}}" placeholder="Cliente, WhatsApp ou OS"><button>Pesquisar</button></form>{% for o in orders %}<p><a href="/os/{{o.id}}">OS {{'%06d'|format(o.id)}} — {{o.client}} — {{o.phone}}</a></p>{% endfor %}''',q=q,orders=orders)
@app.route('/finance')
def finance():
 stores=[db.session.get(Store,selected_store())] if selected_store() else []
 rows=[]
 for s in stores:
  oo=Order.query.filter_by(store_id=s.id).all();rows.append((s.name,sum((o.total for o in oo),Decimal(0)),sum((paid(o) for o in oo),Decimal(0))))
 return page('Balanço','''<table><tr><th>Loja</th><th>Total</th><th>Recebido</th><th>Restante</th></tr>{% for n,t,p in rows %}<tr><td>{{n}}</td><td>R$ {{t}}</td><td>R$ {{p}}</td><td>R$ {{t-p}}</td></tr>{% endfor %}</table>''',rows=rows)
@app.route('/admin',methods=['GET','POST'])
def admin():
 if me().role!='admin':abort(403)
 if request.method=='POST':
  f=request.form
  if f.get('kind')=='recovery_email':
   user=db.session.get(User,int(f.get('user_id','0')))
   if not user:abort(404)
   email=f.get('email','').strip().lower()
   entry=RecoveryEmail.query.filter_by(user_id=user.id).first()
   if entry:
    if email:entry.email=email
    else:db.session.delete(entry)
   elif email:db.session.add(RecoveryEmail(user_id=user.id,email=email))
   db.session.commit()
   return redirect('/admin')
  if f.get('kind')=='store':db.session.add(Store(name=f['name']))
  elif f.get('kind')=='permission':
   uid=int(f['user']);sid=int(f['store'])
   u=db.get_or_404(User,uid);db.get_or_404(Store,sid)
   if u.role=='admin':abort(400)
   block=UserStoreBlock.query.filter_by(user_id=uid,store_id=sid).first()
   if f.get('allow')=='yes' and block:db.session.delete(block)
   elif f.get('allow')=='no' and not block:db.session.add(UserStoreBlock(user_id=uid,store_id=sid))
  elif f.get('kind')=='user':
   if len(f.get('password',''))<3:abort(400)
   db.session.add(User(name=f['name'],password=generate_password_hash(f['password']),store_id=int(f['store'])))
  elif f.get('kind')=='logo':
   s=db.get_or_404(Store,int(f['store']))
   if f.get('logo','').startswith('data:image/') and len(f['logo'])<2000000:s.logo=f['logo']
  db.session.commit();return redirect('/admin')
 recovery_users=[(u.id,u.name,(RecoveryEmail.query.filter_by(user_id=u.id).first().email if RecoveryEmail.query.filter_by(user_id=u.id).first() else '')) for u in User.query.order_by(User.name).all()]
 return page('Administração','''<h3>E-mails para recuperação de senha</h3><p>O envio utiliza SMTP_HOST, SMTP_PORT, SMTP_FROM, SMTP_USER e SMTP_PASSWORD configurados no servidor.</p>{% for uid,name,email in recovery_users %}<form method="post" class="grid" style="align-items:end"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="recovery_email"><input type="hidden" name="user_id" value="{{uid}}"><label>{{name}}<input type="email" name="email" value="{{email}}" placeholder="E-mail de recuperação"></label><button>Salvar e-mail</button></form>{% endfor %}<hr><div class="grid no-print" style="margin-bottom:20px"><a href="/stores" style="padding:16px;border:1px solid #648b4a;border-radius:12px">🏬 Lojas e acessos</a><a href="/reports?period=day&store=all" style="padding:16px;border:1px solid #648b4a;border-radius:12px">📊 Relatórios de todas as lojas</a></div><h3>Cadastrar loja</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="store"><input name="name" placeholder="Nome da loja"><button>Cadastrar</button></form><h3>Login de filial</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="user"><input name="name" placeholder="Login"><input name="password" type="password" minlength="3" placeholder="Senha 3+ caracteres" required><select name="store">{% for s in stores %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><button>Criar</button></form><h3>Permissões de acesso às lojas</h3><p>Todos os usuários têm acesso por padrão. O Master pode restringir cada loja.</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="permission"><select name="user">{% for u in users if u.role!='admin' %}<option value="{{u.id}}">{{u.name}}</option>{% endfor %}</select><select name="store">{% for s in stores %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><select name="allow"><option value="no">Bloquear acesso</option><option value="yes">Liberar acesso</option></select><button>Aplicar</button></form><h3>Bloqueios atuais</h3>{% for b in blocks %}<p>{{user_names.get(b.user_id,'Usuário')}} — {{store_names.get(b.store_id,'Loja')}} (bloqueado)</p>{% endfor %}<h3>Logomarca</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="logo"><select name="store">{% for s in stores %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><input type="file" id="file" accept="image/*"><input type="hidden" id="logo" name="logo"><button>Salvar</button></form><script>document.getElementById('file').onchange=e=>{let r=new FileReader;r.onload=()=>document.getElementById('logo').value=r.result;r.readAsDataURL(e.target.files[0])}</script>''',stores=Store.query.all(),users=User.query.all(),blocks=UserStoreBlock.query.all(),user_names={u.id:u.name for u in User.query.all()},store_names={x.id:x.name for x in Store.query.all()},recovery_users=recovery_users)

@app.route('/stores',methods=['GET','POST'])
def stores_panel():
 if request.method=='POST':
  sid=int(request.form.get('store',0))
  if not allowed_store(sid):abort(403)
  session['active_store']=sid
  return redirect('/')
 stores=[x for x in Store.query.order_by(Store.name).all() if allowed_store(x.id)]
 return page('Outras Lojas','''<p>Escolha uma loja para consultar pedidos, planilhas e relatórios. Os valores permanecem separados.</p><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><select name="store">{% for s in stores %}<option value="{{s.id}}" {% if s.id==active %}selected{% endif %}>{{s.name}}</option>{% endfor %}</select><button>Entrar na loja</button></form>''',stores=stores,active=selected_store())

@app.route('/reports')
def reports():
 from datetime import timedelta
 from sqlalchemy import func
 u=me()
 period=request.args.get('period','day')
 if period not in ('day','week','month'):abort(400)
 today=datetime.now().date()
 if period=='day':start=today
 elif period=='week':start=today-timedelta(days=today.weekday())
 else:start=today.replace(day=1)
 end=today+timedelta(days=1)
 available=[s for s in Store.query.order_by(Store.name).all() if allowed_store(s.id)]
 selected=request.args.get('store','current')
 if selected=='all':
  if u.role!='admin':abort(403)
  chosen=available
 elif selected=='current':
  chosen=[s for s in available if s.id==selected_store()]
 else:
  try:sid=int(selected)
  except ValueError:abort(400)
  if not allowed_store(sid):abort(403)
  chosen=[s for s in available if s.id==sid]
 ids=[s.id for s in chosen]
 orders=(Order.query.filter(Order.store_id.in_(ids),Order.created>=datetime.combine(start,datetime.min.time()),Order.created<datetime.combine(end,datetime.min.time())).all() if ids else [])
 def totals(items):
  total=sum((o.total or Decimal(0) for o in items),Decimal(0))
  received=sum((paid(o) for o in items),Decimal(0))
  return {'count':len(items),'total':total,'received':received,'remaining':total-received}
 by_store=[(s.name,totals([o for o in orders if o.store_id==s.id])) for s in chosen]
 by_seller={}
 for o in orders:by_seller.setdefault((o.store_id,o.attendant or 'Não informado'),[]).append(o)
 sellers=[(next((s.name for s in chosen if s.id==sid),'Loja'),name,totals(items)) for (sid,name),items in sorted(by_seller.items())]
 return page('Relatórios por loja','''<div class="no-print"><form method="get" class="grid" style="align-items:end"><label>Período<select name="period"><option value="day" {% if period=='day' %}selected{% endif %}>Hoje</option><option value="week" {% if period=='week' %}selected{% endif %}>Semana</option><option value="month" {% if period=='month' %}selected{% endif %}>Mês</option></select></label><label>Loja<select name="store"><option value="current" {% if selected=='current' %}selected{% endif %}>Loja atual</option>{% if me.role=='admin' %}<option value="all" {% if selected=='all' %}selected{% endif %}>Todas as lojas</option>{% endif %}{% for s in stores %}<option value="{{s.id}}" {% if selected==s.id|string %}selected{% endif %}>{{s.name}}</option>{% endfor %}</select></label><button type="submit">Aplicar filtros</button></form><p><button type="button" onclick="window.print()">Imprimir / Salvar PDF</button></p></div><p><b>{{start.strftime('%d/%m/%Y')}} a {{today.strftime('%d/%m/%Y')}}</b></p><h3>Resumo geral</h3><table><tr><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr><tr><td>{{summary.count}}</td><td>R$ {{summary.total}}</td><td>R$ {{summary.received}}</td><td>R$ {{summary.remaining}}</td></tr></table><h3>Resultado por loja</h3><table><tr><th>Loja</th><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr>{% for name,t in by_store %}<tr><td>{{name}}</td><td>{{t.count}}</td><td>R$ {{t.total}}</td><td>R$ {{t.received}}</td><td>R$ {{t.remaining}}</td></tr>{% endfor %}</table><h3>Por atendente</h3><table><tr><th>Loja</th><th>Atendente</th><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr>{% for store,name,t in sellers %}<tr><td>{{store}}</td><td>{{name}}</td><td>{{t.count}}</td><td>R$ {{t.total}}</td><td>R$ {{t.received}}</td><td>R$ {{t.remaining}}</td></tr>{% endfor %}</table>''',period=period,selected=selected,stores=available,start=start,today=today,summary=totals(orders),by_store=by_store,sellers=sellers)
