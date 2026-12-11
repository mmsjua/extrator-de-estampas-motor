import base64, json, os, re, uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlencode
from os_export import make_order_pdf,make_order_jpeg
from decimal import Decimal, InvalidOperation
from werkzeug.exceptions import HTTPException
from werkzeug.datastructures import ImmutableMultiDict
from flask import jsonify, url_for, Flask,request,redirect,session,render_template_string,abort,flash,get_flashed_messages,Response,send_file
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import load_only
from werkzeug.security import generate_password_hash,check_password_hash
app=Flask(__name__)
app.secret_key=os.environ['SECRET_KEY']
url=os.environ.get('DATABASE_URL','sqlite:////tmp/sistema-os-demo.db')
if url.startswith('postgres://'):url='postgresql+psycopg://'+url[11:]
if url.startswith('postgresql://'):url='postgresql+psycopg://'+url[13:]
app.config.update(SQLALCHEMY_DATABASE_URI=url,SQLALCHEMY_TRACK_MODIFICATIONS=False,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=12000000,MAX_FORM_MEMORY_SIZE=12000000)
app.config.update(PERMANENT_SESSION_LIFETIME=timedelta(days=365),SESSION_REFRESH_EACH_REQUEST=True)
db=SQLAlchemy(app)
class Store(db.Model):
 id=db.Column(db.Integer,primary_key=True);name=db.Column(db.String(100));logo=db.Column(db.Text)
class GeneralBrand(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 logo=db.Column(db.Text,nullable=False)
class User(db.Model):
 id=db.Column(db.Integer,primary_key=True);name=db.Column(db.String(80),unique=True);password=db.Column(db.String(255));store_id=db.Column(db.Integer);role=db.Column(db.String(15),default='loja')
class UserSettings(db.Model):
 user_id=db.Column(db.Integer,primary_key=True)
 active=db.Column(db.Boolean,nullable=False,default=True)
 profile=db.Column(db.String(30),nullable=False,default='Atendente')
 last_login=db.Column(db.DateTime)
 permissions=db.Column(db.JSON)
 session_version=db.Column(db.Integer,nullable=False,default=0)
class AdminActivity(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 user_id=db.Column(db.Integer)
 actor=db.Column(db.String(80))
 action=db.Column(db.String(150))
 created=db.Column(db.DateTime,default=datetime.utcnow)
PERMISSIONS={'orders':'Visualizar pedidos','new':'Abrir pedidos','edit':'Editar pedidos','delete':'Excluir/restaurar pedidos','finish':'Finalizar pedidos','stage':'Alterar localização','pay':'Registrar pagamentos','finance':'Balanço','reports':'Relatórios','logos':'Alterar logomarcas','stores':'Alternar lojas'}
PROFILES={'Gerente':list(PERMISSIONS),'Atendente':['orders','new','edit','stage','pay'],'Designer':['orders','stage'],'Impressor':['orders','stage'],'Produção':['orders','stage','finish'],'Financeiro':['orders','pay','finance','reports']}
def settings_for(u):
 return db.session.get(UserSettings,u.id) if u else None
def can(permission):
 u=me()
 if not u:return False
 if u.role=='admin':return True
 p=settings_for(u)
 return not p or p.permissions is None or permission in p.permissions
def activity(action):
 u=me()
 if u:db.session.add(AdminActivity(user_id=u.id,actor=u.name,action=action))
class UserStoreBlock(db.Model):
 id=db.Column(db.Integer,primary_key=True)
 user_id=db.Column(db.Integer,nullable=False)
 store_id=db.Column(db.Integer,nullable=False)
 __table_args__=(db.UniqueConstraint('user_id','store_id'),)
class Order(db.Model):
 id=db.Column(db.Integer,primary_key=True);store_id=db.Column(db.Integer);attendant=db.Column(db.String(100));client=db.Column(db.String(100));phone=db.Column(db.String(30));created=db.Column(db.DateTime,default=datetime.utcnow);delivery=db.Column(db.String(20));product=db.Column(db.String(40));collar=db.Column(db.String(40));sleeve=db.Column(db.String(30));sizes=db.Column(db.Text);notes=db.Column(db.Text);art=db.Column(db.Text);total=db.Column(db.Numeric(12,2));method=db.Column(db.String(30))
class OrderFormOptions(db.Model):
 field=db.Column(db.String(20),primary_key=True)
 options=db.Column(db.JSON,nullable=False)

class OrderDraft(db.Model):
 id=db.Column(db.String(36),primary_key=True)
 user_id=db.Column(db.Integer,nullable=False)
 store_id=db.Column(db.Integer,nullable=False)
 order_id=db.Column(db.Integer)
 payload=db.Column(db.JSON,nullable=False,default=dict)
 updated=db.Column(db.DateTime,default=datetime.utcnow)
 saved_order_id=db.Column(db.Integer)
class OrderPieces(db.Model):
 order_id=db.Column(db.Integer,db.ForeignKey('order.id'),primary_key=True)
 pieces=db.Column(db.JSON,nullable=False)
class OrderLocation(db.Model):
 order_id=db.Column(db.Integer,db.ForeignKey('order.id'),primary_key=True)
 stage=db.Column(db.String(40),nullable=False)
MATERIAL_STAGES=('Design','Impressor','Produção','Disponível para retirada')
def material_stage(o):
 record=db.session.get(OrderLocation,o.id) if o and o.id else None
 return record.stage if record else 'Não informado'
class OrderCompletion(db.Model):
 order_id=db.Column(db.Integer,db.ForeignKey('order.id'),primary_key=True)
 completed_at=db.Column(db.DateTime,nullable=False,default=datetime.utcnow)
class OrderDeletion(db.Model):
 order_id=db.Column(db.Integer,db.ForeignKey('order.id'),primary_key=True)
 deleted_at=db.Column(db.DateTime,nullable=False,default=datetime.utcnow)
class Payment(db.Model):
 id=db.Column(db.Integer,primary_key=True);order_id=db.Column(db.Integer);amount=db.Column(db.Numeric(12,2));created=db.Column(db.DateTime,default=datetime.utcnow)
class PaymentMethod(db.Model):
 payment_id=db.Column(db.Integer,db.ForeignKey('payment.id'),primary_key=True)
 method=db.Column(db.String(30),nullable=False)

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
def me():
 u=db.session.get(User,session.get('uid')) if session.get('uid') else None
 p=settings_for(u)
 if p and (not p.active or session.get('version',0)!=p.session_version):return None
 return u
def allowed_store(store_id):
 return user_can_access_store(me(),store_id)
def user_can_access_store(user,store_id):
 return bool(user and store_id is not None and db.session.get(Store,store_id) and (not settings_for(user) or settings_for(user).active) and (user.role=='admin' or not UserStoreBlock.query.filter_by(user_id=user.id,store_id=store_id).first()))
def selected_store():
 u=me()
 if not u:return None
 sid=session.get('active_store',u.store_id)
 if not allowed_store(sid):sid=u.store_id if allowed_store(u.store_id) else next((x.id for x in Store.query.order_by(Store.id).all() if allowed_store(x.id)),None)
 return sid
def access(o):return allowed_store(o.store_id)
def order_query(deleted=False):
 marker=db.session.query(OrderDeletion).filter_by(order_id=Order.id).exists()
 return Order.query.filter(marker if deleted else ~marker)

def visible_orders(deleted=False):
 sid=selected_store()
 return order_query(deleted).filter_by(store_id=sid) if sid is not None else order_query(deleted).filter(Order.id==-1)
def paid(o):
 if o.id is None:return Decimal(0)
 return sum((x.amount for x in Payment.query.filter_by(order_id=o.id)),Decimal(0))
def payment_breakdown(o):
 totals={}
 rows=(db.session.query(Payment.amount,PaymentMethod.method)
       .outerjoin(PaymentMethod,PaymentMethod.payment_id==Payment.id)
       .filter(Payment.order_id==o.id).order_by(Payment.id))
 for amount,method in rows:
  name=method or o.method or 'Não informada'
  totals[name]=totals.get(name,Decimal(0))+amount
 return totals

def money_amount(raw):
 try:amount=Decimal(raw or '0')
 except InvalidOperation:abort(400)
 if not amount.is_finite() or not 0<=amount<=Decimal('9999999999.99') or amount!=amount.quantize(Decimal('.01')):abort(400)
 return amount

def payment_entries(form,methods):
 amounts=form.getlist('pay_amount')
 names=form.getlist('pay_method')
 if len(amounts)!=len(names) or len(amounts)>50:abort(400)
 entries=[]
 for raw,method in zip(amounts,names):
  amount=money_amount(raw)
  if not amount:continue
  if not amount or method not in methods:abort(400)
  entries.append((amount,method))
 return entries

def record_payments(order_id,entries):
 for amount,method in entries:
  payment=Payment(order_id=order_id,amount=amount)
  db.session.add(payment)
  db.session.flush()
  db.session.add(PaymentMethod(payment_id=payment.id,method=method))

def pct(o):return round(100*float(paid(o)/o.total)) if o.total else 0
@app.before_request
def protect():
 import secrets
 if 'csrf' not in session:session['csrf']=secrets.token_hex(20)
 if request.method=='POST' and request.form.get('csrf')!=session['csrf']:
  if request.endpoint=='login':return redirect('/' if me() else '/login?expired=1',code=303)
  abort(403)
 if request.endpoint not in ('setup','login','health','forgot_password','reset_password','general_brand_image') and not me():return redirect('/login')
 gates={'home':'orders','detail':'orders','search':'orders','download_order_file':'orders','new':'new','edit':'edit','change_order_deletion':'delete','complete_order':'finish','reopen_order':'finish','change_material_stage':'stage','pay':'pay','finance':'finance','reports':'reports','manage_logos':'logos','stores_panel':'stores'}
 permission=gates.get(request.endpoint)
 if permission and not can(permission):abort(403)
def general_brand():
 record=db.session.get(GeneralBrand,1)
 if record:return record.logo,None
 return None,None

@app.route('/logomarca-geral')
def general_brand_image():
 logo,_=general_brand()
 return brand_image_response(logo)

@app.route('/lojas/<int:store_id>/logomarca')
def store_brand_image(store_id):
 if not allowed_store(store_id):abort(403)
 logo=db.session.query(Store.logo).filter(Store.id==store_id).scalar()
 return brand_image_response(logo)

def brand_image_response(logo):
 if not logo:abort(404)
 header,separator,encoded=logo.partition(',')
 types={'data:image/png;base64':'image/png','data:image/jpeg;base64':'image/jpeg',
        'data:image/webp;base64':'image/webp','data:image/gif;base64':'image/gif',
        'data:image/bmp;base64':'image/bmp','data:image/svg+xml;base64':'image/svg+xml'}
 mime=types.get(header)
 if not separator or not mime:abort(404)
 try:image=base64.b64decode(encoded,validate=True)
 except ValueError:abort(404)
 return Response(image,mimetype=mime,headers={'Cache-Control':'no-cache',
                 'X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'"})

def page(title,body,**ctx):
 user=me()
 login_page=request.endpoint=='login'
 active_brand_store=db.session.get(Store,selected_store()) if user and selected_store() is not None else None
 general_logo,_=general_brand()
 html='''<!doctype html><html lang="pt-br" data-theme="dark"><meta charset="utf-8"><script>try{document.documentElement.dataset.theme=localStorage.getItem("osdstak-theme")==="light"?"light":"dark"}catch(e){}</script><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title><style>body{font:15px Arial;margin:0;background:#f2f5fa;color:#20314b}header{background:#203e68;color:white;padding:18px}nav{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}nav a{color:white;margin-right:6px;display:inline-block;padding:6px 3px}nav a[href='/stores']{background:#fff;color:#203e68;border-radius:6px;padding:7px 12px;font-weight:bold}main{max-width:900px;margin:20px auto;background:white;padding:22px;border-radius:10px}input,textarea,select{padding:10px;border:1px solid #aab9c9;border-radius:5px;max-width:100%;box-sizing:border-box}label{display:block;margin:10px 0}label[hidden]{display:none}button{padding:10px 20px;background:#145bb2;color:white;border:0;border-radius:5px;cursor:pointer}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px} .art{height:340px;border:2px dashed #9caac0;display:flex;justify-content:center;align-items:center;overflow:hidden}.art img{max-width:100%;max-height:100%;object-fit:contain}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}@media(max-width:650px){.grid{grid-template-columns:1fr}}@media print{header,.no-print{display:none}main{margin:0;padding:0;max-width:none;border:0}h2{margin:2mm 0;font-size:16px}p{margin:2mm 0;font-size:11px}.art{height:105mm;break-inside:avoid} .art img{max-width:100%;max-height:100%;object-fit:contain}@page{size:A4 portrait;margin:9mm}}/* Visual renovado: somente telas, sem alterar OS impressa */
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
input,select,textarea{background:#111a13;color:#a6ed50!important;-webkit-text-fill-color:#a6ed50;border-color:#4a6049}
label input,label select,label textarea,main input:not([type=hidden]){color:#a6ed50!important;-webkit-text-fill-color:#a6ed50!important;caret-color:#a6ed50!important}
main input::placeholder{color:#9bad91!important;-webkit-text-fill-color:#9bad91!important;opacity:1}
main input:-webkit-autofill,main input:-webkit-autofill:hover,main input:-webkit-autofill:focus{-webkit-text-fill-color:#a6ed50!important;box-shadow:0 0 0 1000px #111a13 inset!important;caret-color:#a6ed50!important}
input:focus,select:focus,textarea:focus{border-color:#a6ed50;box-shadow:0 0 0 3px #a6ed5030}
button{background:#a6ed50;color:#14200f;box-shadow:none}
button:hover{background:#c2fa7d;color:#14200f}
th{background:#263626;color:#d9f5c4}
table{border-color:#3e513c}
td,th{border-bottom-color:#3e513c}
tr:nth-child(even) td{background:#222f23}
tr:hover td{background:#314332}
.art{background:#152017;border-color:#648b4a}
}
.site-brand{display:flex;align-items:center;gap:12px;color:#a6ed50}
.site-brand img{display:block;width:auto;height:auto;max-height:80px;max-width:min(300px,60vw);object-fit:contain}
@media screen{
body{color-scheme:dark}header{padding:16px clamp(16px,4vw,48px)}main{max-width:1320px;margin:22px auto;padding:24px;width:calc(100% - 32px);box-sizing:border-box}nav a{border-radius:8px;text-decoration:none;padding:10px 12px}nav a[aria-current=page]{background:#354b2a;color:#d9ffb1;outline:1px solid #71984e}nav a[href='/new']{background:#a6ed50;color:#14200f;font-weight:800}nav a[href='/logout']{margin-left:auto}label{font-weight:650}input,select,textarea{color:#eef7e9!important;-webkit-text-fill-color:#eef7e9!important}label input,label select,label textarea,main input:not([type=hidden]){color:#eef7e9!important;-webkit-text-fill-color:#eef7e9!important}input[type=checkbox],input[type=radio]{accent-color:#a6ed50;min-height:0}a:focus-visible,button:focus-visible{outline:3px solid #a6ed50;outline-offset:3px}.stage-form{display:flex;gap:6px;align-items:center;margin:0}.stage-form select{font-size:13px;min-height:36px;padding:6px;max-width:210px}.stage-form button{font-size:12px;min-height:36px;padding:6px 10px}.stage-filter{display:flex;align-items:end;gap:10px;flex-wrap:wrap;margin:12px 0}.stage-filter label{margin:0;min-width:220px}.stage-filter button{min-height:42px}.order-client{font-weight:700}.store-caption{font-size:13px;color:#c0d5b9}.orders-table td{vertical-align:middle}
@media(max-width:700px){main{width:calc(100% - 16px);padding:14px;margin:10px auto}nav a{padding:8px}nav a[href='/logout']{margin-left:0}.stage-filter label{min-width:0;flex:1}.stage-form select{max-width:180px}}
}
@media screen{
#theme-toggle{position:absolute;right:clamp(16px,4vw,48px);top:16px;padding:8px 12px;border:1px solid #648b4a;border-radius:8px;font-size:13px}
header{position:relative}.site-brand{padding-right:130px}
html[data-theme="light"] body{color-scheme:light;background:#f2f5ef;color:#243322}
html[data-theme="light"] header{background:#fff;border-color:#c8d8bf}
html[data-theme="light"] main{background:#fff;color:#243322;border-color:#d0ddc9;box-shadow:0 8px 30px #24332212}
html[data-theme="light"] main>h2:first-child,html[data-theme="light"] h3,html[data-theme="light"] label,html[data-theme="light"] .store-caption,html[data-theme="light"] .site-brand{color:#304b29}
html[data-theme="light"] a,html[data-theme="light"] nav a{color:#32631b}
html[data-theme="light"] nav a[aria-current=page],html[data-theme="light"] .orders-switch a[aria-current=page],html[data-theme="light"] .draft-tabs a[aria-current]{background:#dceccf!important;color:#294d1b!important}
html[data-theme="light"] nav a:hover{background:#e7f1df;color:#294d1b}
html[data-theme="light"] input:not([type=hidden]),html[data-theme="light"] select,html[data-theme="light"] textarea{background:#fff!important;color:#243322!important;-webkit-text-fill-color:#243322!important;caret-color:#243322!important;border-color:#aabda2!important}
html[data-theme="light"] input::placeholder{color:#687a62!important;-webkit-text-fill-color:#687a62!important}
html[data-theme="light"] input:-webkit-autofill{box-shadow:0 0 0 1000px #fff inset!important;-webkit-text-fill-color:#243322!important}
html[data-theme="light"] table,html[data-theme="light"] td,html[data-theme="light"] th{border-color:#d4dfce!important}
html[data-theme="light"] th,html[data-theme="light"] .orders-table th{background:#e2edd9!important;color:#304b29!important}
html[data-theme="light"] td,html[data-theme="light"] .orders-table td{background:#fff!important;color:#243322!important}
html[data-theme="light"] tr:nth-child(even) td{background:#f3f7ef!important}
html[data-theme="light"] tr:hover td{background:#eaf3e2!important}
html[data-theme="light"] .orders-filters,html[data-theme="light"] .draft-tabs,html[data-theme="light"] .art,html[data-theme="light"] fieldset{background:#f5f8f2!important;border-color:#c8d8bf!important;color:#243322!important}
html[data-theme="light"] .orders-page a:not(.orders-new),html[data-theme="light"] .orders-store,html[data-theme="light"] .orders-store strong,html[data-theme="light"] .draft-tabs a{color:#32631b!important}
html[data-theme="light"] .orders-table .orders-finish{color:#32631b!important;border-color:#8ba77b!important;background:#f5f8f2!important}
html[data-theme="light"] .orders-deadlines a[aria-current]{background:#dceccf!important;color:#294d1b!important}
html[data-theme="light"] [style*="background:#1"],html[data-theme="light"] [style*="background:#2"]{background:#f1f6ed!important;color:#243322!important}
html[data-theme="light"] [style*="color:#a6ed50"],html[data-theme="light"] [style*="color:#dce"],html[data-theme="light"] [style*="color:#e9"]{color:#32631b!important}

/* Correção definitiva de layout: recebimentos e grades por peça */
[data-payments] [data-payment-rows] > .grid{display:grid!important;grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:12px!important;align-items:end!important}
[data-payments] [data-payment-rows] > .grid > label{min-width:0!important;margin:0!important}
[data-payments] [data-payment-rows] > .grid > button[data-remove-payment]{grid-column:1/-1!important;justify-self:start!important;display:inline-flex!important;align-items:center!important;justify-content:center!important;flex:none!important;width:max-content!important;min-width:0!important;max-width:100%!important;margin:0!important;padding:10px 16px!important}
[data-payments] button[data-add-payment]{display:inline-flex!important;align-items:center!important;justify-content:center!important;width:max-content!important;min-width:0!important;max-width:100%!important;margin:10px 0 0!important;padding:10px 16px!important}
[data-size-heading]{display:block!important;grid-column:1/-1!important}
[data-size][disabled],label[hidden],[hidden]{display:none!important}
@media(max-width:650px){[data-payments] [data-payment-rows] > .grid{grid-template-columns:minmax(0,1fr)!important}}
}</style><header><button type="button" id="theme-toggle" aria-label="Alternar tema">☀ Tema claro</button><script>(()=>{const b=document.getElementById("theme-toggle"),root=document.documentElement;function update(){const light=root.dataset.theme==="light";b.textContent=light?"☾ Tema escuro":"☀ Tema claro";b.setAttribute("aria-pressed",String(light));}b.addEventListener("click",()=>{root.dataset.theme=root.dataset.theme==="light"?"dark":"light";try{localStorage.setItem("osdstak-theme",root.dataset.theme)}catch(e){}update();});update();})();</script><div class="site-brand">{% if me and not login_page and active_brand_store %}{% if active_brand_store.logo %}<img src="{{url_for('store_brand_image',store_id=active_brand_store.id)}}" alt="Logomarca de {{active_brand_store.name}}">{% else %}<b>{{active_brand_store.name}}</b>{% endif %}{% else %}{% if login_page and has_general_logo %}<img src="{{url_for('general_brand_image')}}" alt="Logomarca do login">{% else %}<b>OS DSTAK</b>{% endif %}{% endif %}</div>{% if me and not login_page %}{% if active_brand_store %}<div class="store-caption">Loja atual: {{active_brand_store.name}}</div>{% endif %}<nav aria-label="Menu principal"><a href="/" {% if request.path=="/" %}aria-current="page"{% endif %}>Pedidos</a>{% if can('new') %}<a href="/new" {% if request.path=="/new" %}aria-current="page"{% endif %}>+ Nova OS</a>{% endif %}{% if can("new") or can("edit") %}<a href="/rascunhos">Rascunhos</a>{% endif %}<a href="/search" {% if request.path=="/search" %}aria-current="page"{% endif %}>Pesquisar</a>{% if can('finance') %}<a href="/finance">Balanço</a>{% endif %}{% if can('reports') %}<a href="/reports">Relatórios</a>{% endif %}{% if can('stores') %}<a href="/stores">Outras Lojas</a>{% endif %}{% if can('logos') %}<a href="/logomarca">Logomarca</a>{% endif %}{% if me.role=='admin' %}<a href="/admin">Administração</a>{% endif %}<a href="/logout">Sair</a></nav>{% endif %}</header><main><h2>{{title}}</h2>'''+body+'</main></html>'
 return render_template_string(html,title=title,me=user,has_general_logo=bool(general_logo),login_page=login_page,active_brand_store=active_brand_store,csrf=session['csrf'],can=can,**ctx)
@app.route('/health')
def health():return {'ok':True}
@app.route('/setup',methods=['GET','POST'])
def setup():
 if User.query.first():abort(404)
 if request.method=='POST':
  if len(request.form.get('password',''))<3:return 'Senha mínima de 3 caracteres',400
  s=Store(name=request.form['store']);db.session.add(s);db.session.flush();db.session.add(User(name=request.form['name'],password=generate_password_hash(request.form['password']),store_id=s.id,role='admin'));db.session.commit();return redirect('/login')
 return page('Configurar primeira loja','''<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Loja<input name="store" required></label><label>Usuário administrador<input name="name" required></label><label>Senha (mínimo 3 caracteres)<input name="password" type="password" minlength="3" required></label><button>Criar</button></form>''')
@app.after_request
def prevent_cached_login(response):
 if request.endpoint=='login':response.headers['Cache-Control']='no-store'
 return response

@app.route('/login',methods=['GET','POST'])
def login():
 # A tela de login permanece acessivel mesmo quando nao ha usuarios no banco.
 error='Sua sessão expirou. Escolha a loja e entre novamente.' if request.args.get('expired')=='1' else ''
 username=''
 stores=Store.query.order_by(Store.name,Store.id).all()
 store_id=request.form.get('store_id',type=int)
 if request.method=='POST':
  username=request.form.get('name','').strip()
  u=User.query.filter(db.func.lower(User.name)==username.lower()).first()
  if u and check_password_hash(u.password,request.form.get('password','')) and user_can_access_store(u,store_id):
   session.clear()
   p=settings_for(u)
   if not p:
    p=UserSettings(user_id=u.id);db.session.add(p);db.session.flush()
   p.last_login=datetime.utcnow()
   session.update(uid=u.id,active_store=store_id,version=p.session_version)
   session.permanent=True
   activity('Entrou no sistema');db.session.commit()
   return redirect('/')
  app.logger.warning('Login recusado: usuário não encontrado ou senha incorreta; banco configurado=%s', bool(os.environ.get('DATABASE_URL')))
  error='Confira a loja, o usuário e a senha e tente novamente.'
 return page('Login — OS DSTAK','''<section class="login-panel" style="max-width:440px;margin:0 auto;padding:14px 0 22px"><p style="color:#58718c;margin-top:0">Entre com seu usuário e senha para acessar as ordens de serviço.</p>{% if error %}<p role="alert" style="padding:12px;border:1px solid #d59a55;border-radius:8px;color:#ffe0ad">{{error}}</p>{% endif %}<form method="post" id="login-form"><input type="hidden" name="csrf" value="{{csrf}}"><label>Loja<select name="store_id" style="display:block;width:100%" required autofocus><option value="">Escolha a loja</option>{% for s in stores %}<option value="{{s.id}}" {% if s.id==store_id %}selected{% endif %}>{{s.name}}</option>{% endfor %}</select></label><label>Usuário<input name="name" value="{{username}}" autocomplete="username" placeholder="Digite seu usuário" required></label><label>Senha<input type="password" name="password" autocomplete="current-password" placeholder="Digite sua senha" required></label><button type="submit" style="width:100%;margin-top:12px">Entrar no sistema</button></form><p><a href="/forgot-password">Esqueci minha senha</a></p><p style="font-size:13px;color:#61748a;margin-top:22px">Ainda não tem acesso? Solicite ao administrador o cadastro do seu usuário e senha. O cadastro fica em <b>Administração → Login de filial</b>.</p></section><script>
const loginForm = document.getElementById('login-form');
const loginButton = loginForm.querySelector('button[type="submit"]');
loginForm.addEventListener('submit', () => { loginButton.disabled = true; });
window.addEventListener('pageshow', () => { loginButton.disabled = false; });
</script>''',error=error,username=username,stores=stores,store_id=store_id)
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
BUSINESS_TIMEZONE=ZoneInfo('America/Sao_Paulo')
DUE_STATUSES={'on_time':'No prazo','due_soon':'Entrega próxima','overdue':'Atrasado','unscheduled':'Sem data'}

def local_order_date(value):
 return value.replace(tzinfo=timezone.utc).astimezone(BUSINESS_TIMEZONE).strftime('%d/%m/%Y') if value else ''

def delivery_date(value):
 try:return date.fromisoformat(value)
 except (ValueError,TypeError):return None

def delivery_status(delivery,today):
 if delivery is None:return 'unscheduled'
 days=(delivery-today).days
 if days<0:return 'overdue'
 if days<=2:return 'due_soon'
 return 'on_time'

def utc_midnight(day):
 return datetime.combine(day,time.min,BUSINESS_TIMEZONE).astimezone(timezone.utc).replace(tzinfo=None)

@app.route('/')
def home():
 view=request.args.get('view')
 completed=view=='completed'
 deleted=view=='deleted'
 show_due=not (completed or deleted)
 due_filter=request.args.get('due')
 stage_filter=request.args.get('stage','')
 today=datetime.now(BUSINESS_TIMEZONE).date()
 completion_exists=db.session.query(OrderCompletion).filter_by(order_id=Order.id).exists()
 orders=visible_orders(deleted)
 if not deleted:orders=orders.filter(completion_exists if completed else ~completion_exists)
 orders=(orders
         .options(load_only(Order.id,Order.client,Order.created,Order.delivery,Order.total))
         .order_by(Order.id.desc()))
 rows=[]
 for order in orders:
  delivery=delivery_date(order.delivery)
  status=delivery_status(delivery,today)
  if show_due and due_filter in DUE_STATUSES and status!=due_filter:continue
  if stage_filter in (*MATERIAL_STAGES,'Não informado') and material_stage(order)!=stage_filter:continue
  rows.append((order,delivery,status))
 store=db.session.get(Store,selected_store()) if selected_store() else None
 return page('Pedidos','''<style>
.orders-toolbar,.orders-filters{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.orders-toolbar{margin-bottom:18px}
.orders-store{margin:0;color:#b8cbb6}
.orders-store strong{display:block;color:#eef7e9;font-size:17px;margin-top:3px}
.orders-actions,.orders-switch,.orders-deadlines{display:flex;align-items:center;gap:4px;flex-wrap:wrap}
.orders-page a{font-weight:650;text-decoration:none}
.orders-actions a,.orders-switch a,.orders-deadlines a{border-radius:7px;padding:8px 10px;line-height:1.3}
.orders-actions .orders-new{background:#a6ed50;color:#14200f}
.orders-filters{padding:10px;border:1px solid #415740;border-radius:10px;margin-bottom:14px;background:#162117}
.orders-switch{margin:0;gap:3px}
.orders-switch a{color:#bdcdb8}
.orders-switch a[aria-current="page"]{background:#344a31;color:#f0f9e9}
.orders-deadlines a{position:relative;color:#d6e4d1;font-size:12px}
.orders-deadlines a[aria-current="page"]{background:#344a31;color:#f0f9e9}
.orders-deadlines .due-badge::before{content:"";width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:5px;background:var(--due-bg)}
.due-badge.on_time{--due-bg:#baf277;--due-text:#14200f}
.due-badge.due_soon{--due-bg:#ffad66;--due-text:#3d2008}
.due-badge.overdue{--due-bg:#ffb5b5;--due-text:#4d1010}
.due-badge.unscheduled{--due-bg:#e3e7e1;--due-text:#222}
.orders-table-wrap{overflow-x:auto;border:1px solid #415740;border-radius:10px}
.orders-table{min-width:700px;margin:0!important;border:0!important;border-radius:0!important;box-shadow:none!important}
.orders-table th,.orders-table td{padding:12px;vertical-align:middle}
.orders-table td:first-child a{font-variant-numeric:tabular-nums}
.orders-table th:not(:nth-child(2)),.orders-table td:not(:nth-child(2)){white-space:nowrap}
.orders-table .due-badge{display:inline-block;padding:4px 8px;border-radius:5px;background:var(--due-bg);color:var(--due-text);font-weight:bold;font-size:12px}
.orders-table .orders-finish{min-height:0;padding:6px 9px;white-space:nowrap;background:transparent;border:1px solid #66875a;color:#e7f5df;box-shadow:none}
.orders-table .orders-finish:hover{background:#344a31;color:#fff}
</style>
<section class="orders-page" aria-label="Lista de pedidos">
<div class="orders-toolbar">
<p class="orders-store">Loja atual: <strong>{{store.name if store else 'Sem acesso'}}</strong></p>
<div class="orders-actions"><a href="/stores">Outras lojas</a><a class="orders-new" href="/new">+ Abrir pedido</a></div>
</div>
<div class="orders-filters">
<div class="orders-switch" role="navigation" aria-label="Situação dos pedidos">
<a href="/" {% if show_due %}aria-current="page"{% endif %}>Em aberto</a>
<a href="/?view=completed" {% if completed %}aria-current="page"{% endif %}>Finalizados</a>
{% if can("new") or can("edit") %}<a href="/rascunhos">Rascunhos</a>{% endif %}
<a href="/?view=deleted" {% if deleted %}aria-current="page"{% endif %}>Lixeira</a>
</div>
{% if show_due %}
<div class="orders-deadlines" role="navigation" aria-label="Prazo de entrega">
<a href="/" {% if not due_filter %}aria-current="page"{% endif %}>Todos os prazos</a>
{% for status,label in statuses.items() %}<a class="due-badge {{status}}" href="/?due={{status}}" {% if due_filter==status %}aria-current="page"{% endif %}>{{label}}</a>{% endfor %}
</div>
{% endif %}
</div>
<form method="get" class="no-print stage-filter"><input type="hidden" name="view" value="{{'deleted' if deleted else 'completed' if completed else ''}}"><input type="hidden" name="due" value="{{due_filter or ''}}"><label>Localização do material<select name="stage" onchange="this.form.submit()"><option value="">Todos os setores</option>{% for stage in stages %}<option {% if stage==stage_filter %}selected{% endif %}>{{stage}}</option>{% endfor %}</select></label><button>Filtrar</button></form><div class="orders-table-wrap">
<table class="orders-table">
<thead><tr><th>OS</th><th>Cliente</th><th>Localização do material</th><th>Data do pedido</th><th>Entrega</th>{% if show_due %}<th>Prazo</th>{% endif %}<th>Pagamento</th><th>Ação</th></tr></thead>
<tbody>{% for order,delivery,status in rows %}
<tr><td>{% if deleted %}{{'%06d'|format(order.id)}}{% else %}<a href="/os/{{order.id}}">{{'%06d'|format(order.id)}}</a>{% endif %}</td><td>{% if deleted %}{{order.client}}{% else %}<a class="order-client" href="/os/{{order.id}}">{{order.client}}</a>{% endif %}</td><td>{% if show_due and can("stage") %}<form class="stage-form" method="post" action="/os/{{order.id}}/localizacao"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="due" value="{{due_filter or ''}}"><input type="hidden" name="filter_stage" value="{{stage_filter}}"><select name="stage" aria-label="Localização da OS {{order.id}}">{% for stage in stages %}<option {% if stage==material_stage(order) %}selected{% endif %}>{{stage}}</option>{% endfor %}</select><button type="submit">Salvar</button></form>{% else %}{{material_stage(order)}}{% endif %}</td>
<td>{{local_order_date(order.created)}}</td><td>{{delivery.strftime('%d/%m/%Y') if delivery else '—'}}</td>
{% if show_due %}<td><span class="due-badge {{status}}">{{statuses[status]}}</span></td>{% endif %}
<td>{{pct(order)}}% pago</td>
<td>{% if can("delete" if deleted else "finish") %}<form method="post" action="/os/{{order.id}}/{{'restaurar' if deleted else 'reabrir' if completed else 'finalizar'}}"><input type="hidden" name="csrf" value="{{csrf}}"><button type="submit" class="orders-finish">{{'Restaurar pedido' if deleted else 'Reabrir pedido' if completed else 'Finalizar pedido'}}</button></form>{% endif %}</td>
</tr>{% else %}<tr><td colspan="{{8 if show_due else 7}}">Nenhum pedido {{'excluído' if deleted else 'finalizado' if completed else 'em aberto'}} neste filtro.</td></tr>{% endfor %}</tbody></table></div></section>''',
 rows=rows,completed=completed,deleted=deleted,show_due=show_due,due_filter=due_filter,statuses=DUE_STATUSES,
 store=store,pct=pct,local_order_date=local_order_date,stages=(*MATERIAL_STAGES,'Não informado'),stage_filter=stage_filter,material_stage=material_stage)

@app.route('/os/<int:id>/localizacao',methods=['POST'])
def change_material_stage(id):
 order=order_query().filter_by(id=id).with_for_update().first_or_404()
 if order.store_id!=selected_store() or not access(order):abort(403)
 if db.session.get(OrderCompletion,id):abort(400)
 stage=request.form.get('stage')
 if stage not in MATERIAL_STAGES:abort(400)
 db.session.merge(OrderLocation(order_id=id,stage=stage))
 db.session.commit()
 return redirect(url_for('home',due=request.form.get('due',''),stage=request.form.get('filter_stage','')),code=303)

@app.route('/os/<int:id>/finalizar',methods=['POST'])
def complete_order(id):
 order=order_query().filter_by(id=id).with_for_update().first_or_404()
 if order.store_id!=selected_store() or not access(order):abort(403)
 if not db.session.get(OrderCompletion,id):
  db.session.add(OrderCompletion(order_id=id))
  db.session.commit()
 return redirect('/',code=303)

@app.route('/os/<int:id>/reabrir',methods=['POST'])
def reopen_order(id):
 order=order_query().filter_by(id=id).with_for_update().first_or_404()
 if order.store_id!=selected_store() or not access(order):abort(403)
 marker=db.session.get(OrderCompletion,id)
 if marker:db.session.delete(marker)
 activity('Reabriu OS '+str(id))
 db.session.commit()
 return redirect('/',code=303)

@app.route('/os/<int:id>/excluir',methods=['POST'],defaults={'restore':False})
@app.route('/os/<int:id>/restaurar',methods=['POST'],defaults={'restore':True})
def change_order_deletion(id,restore):
 order=Order.query.filter_by(id=id).with_for_update().first_or_404()
 if order.store_id!=selected_store() or not access(order):abort(403)
 marker=db.session.get(OrderDeletion,id)
 if restore and marker:db.session.delete(marker)
 elif not restore and not marker:db.session.add(OrderDeletion(order_id=id))
 db.session.commit()
 return redirect('/?view=deleted' if restore else '/',code=303)

FORM='''<form id="order-form" method="post" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="draft_id" value="{{draft_id}}"><div style="display:flex;gap:12px;align-items:center;margin-bottom:12px"><span id="draft-status" role="status">Rascunho ainda não salvo</span><button type="button" id="save-draft">Salvar rascunho</button></div><div id="draft-error" role="alert" style="color:#ffb454"></div><div class="grid"><label>Atendente<input name="attendant" value="{{o.attendant if o else ''}}" required></label><label>Cliente<input name="client" value="{{o.client if o else ''}}" required></label><label>WhatsApp<input name="phone" value="{{o.phone if o else ''}}"></label><label>Data de entrega<input type="date" name="delivery" value="{{o.delivery if o else ''}}"></label><label>Localização do material<select name="material_stage" required>{% if o and current_stage=='Não informado' %}<option selected>Não informado</option>{% endif %}{% for stage in stages %}<option {% if stage==current_stage %}selected{% endif %}>{{stage}}</option>{% endfor %}</select></label></div><section aria-labelledby="pieces-title" style="margin:16px 0">
<h3 id="pieces-title">Peças do pedido</h3>
<p>Adicione uma peça para cada modelo e preencha as quantidades pedidas.</p>
<div id="pieces"></div>
<button type="button" id="add-piece">+ Adicionar peça</button>
<input type="hidden" name="pieces" id="pieces-data" value="{{pieces|tojson|forceescape}}">
</section>
<datalist id="fabric-options">{% for value in fabrics %}<option value="{{value}}"></option>{% endfor %}</datalist><template id="piece-template"><fieldset style="margin:12px 0;padding:12px;border:1px solid #648b4a;border-radius:8px">
<legend></legend><div class="grid">
<label style="grid-column:1/-1;font-size:16px;font-weight:800;border-left:8px solid #64748b;padding:8px 12px;border-radius:6px">MODELO DA ARTE<select style="font-size:18px;font-weight:750;min-height:52px" data-field="art_id"><option value="">Sem vínculo / selecionar depois</option></select></label><label>Peça<select data-field="kind">{% for value in kinds %}<option>{{value}}</option>{% endfor %}</select></label>
<label>Confecção<select data-field="product"><option value="">Selecione</option>{% for value in products %}<option>{{value}}</option>{% endfor %}</select></label>
<label>Tecido<input data-field="fabric" list="fabric-options" maxlength="80" placeholder="Digite o tecido"></label><label data-panel hidden style="display:none;grid-column:1/-1">Medidas do painel (cm)<input data-field="dimensions" maxlength="60" placeholder="Ex.: 150 x 150" disabled></label><label data-shirt>Gola<select data-field="collar"><option value="">Selecione</option>{% for value in collars %}<option>{{value}}</option>{% endfor %}</select></label>
<label data-shirt>Manga<select data-field="sleeve"><option value="">Selecione</option>{% for value in sleeves %}<option>{{value}}</option>{% endfor %}</select></label>
</div>{% macro quantity_grid(sizes) %}
<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(64px,1fr));gap:8px;margin:8px 0">
{% for size in sizes %}<label>{{size}}<input type="number" data-size="{{size}}" min="0" max="999999" step="1" placeholder="Qtd."></label>{% endfor %}
</div>
{% endmacro %}
{{quantity_grid(size_options|reject('in',babylook_sizes))}}
<section data-babylook hidden aria-label="Tamanhos Babylook" style="border-top:1px solid #4a6049;padding-top:8px;margin-top:14px">
<h4 style="margin:4px 0">Tamanhos Babylook</h4>
{{quantity_grid(size_options|select('in',babylook_sizes))}}
</section><label data-legacy hidden>Quantidades do pedido antigo<textarea data-field="legacy"></textarea></label>
<button type="button" data-remove>Remover peça</button></fieldset></template>
<section aria-labelledby="art-title">
<h3 id="art-title">Artes e modelos</h3>
<p>Selecione várias imagens ou clique na área abaixo e cole com Ctrl+V.</p>
<label>Adicionar imagens<input type="file" id="art-files" accept="image/png,image/jpeg,image/webp,image/gif,image/bmp" multiple></label>
<div id="art-area" tabindex="0" aria-label="Área para colar imagens" style="padding:12px;border:1px dashed #648b4a;border-radius:8px">
<div id="art-previews" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:12px"></div>
<p id="art-empty">Nenhum modelo anexado.</p>
</div>
<p id="art-feedback" role="status" aria-live="polite"></p>
<input type="hidden" name="art_models" id="art-models" value="{{art_models|tojson|forceescape}}">
<template id="art-template"><div style="padding:10px;border:1px solid #4a6049;border-radius:8px">
<img alt="" style="display:block;width:100%;height:190px;object-fit:contain;background:#f7faf4;border-radius:5px">
<label style="font-size:16px;font-weight:800">NOME DO MODELO<input style="font-size:18px;font-weight:750;min-height:50px" maxlength="80" placeholder="Ex.: Gola careca — frente"></label>
<button type="button">Remover imagem</button></div></template>
</section><label>Observações<textarea name="notes" style="width:100%">{{o.notes if o else ''}}</textarea></label><div class="grid"><label>Valor total<input name="total" type="number" step=".01" min="0" value="{{o.total if o else ''}}" required></label></div><fieldset data-payments style="margin:12px 0;padding:12px;border:1px solid #648b4a;border-radius:8px">
<legend>Pagamentos recebidos</legend>
{% if existing_payments %}<h3>Pagamentos já registrados</h3><p>Altere a forma sem lançar novamente o valor recebido.</p>{% for payment,method in existing_payments %}<label>R$ {{payment.amount}} — Forma de pagamento<select name="existing_method_{{payment.id}}"><option value="" disabled {% if not method %}selected{% endif %}>Selecione</option>{% for m in methods %}<option {% if m==method %}selected{% endif %}>{{m}}</option>{% endfor %}</select></label>{% endfor %}{% endif %}<p>Novos recebimentos (opcional). Preencha o valor somente se recebeu outro pagamento.</p><div data-payment-rows></div>
<template data-payment-template><div class="grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:end;margin:12px 0;padding:12px;border:1px solid #c9d5c4;border-radius:10px">
<label>Forma de pagamento<select name="pay_method"><option value="">Selecione</option>{% for method in methods %}<option>{{method}}</option>{% endfor %}</select></label>
<label>Valor recebido<input name="pay_amount" type="number" min=".01" step=".01" placeholder="0,00"></label>
<button type="button" data-remove-payment style="grid-column:1/-1;justify-self:start;display:inline-block!important;width:fit-content!important;min-width:0!important;max-width:100%!important;padding:10px 16px!important;margin:0!important">Remover forma</button>
</div></template>
<button type="button" data-add-payment style="display:inline-block;width:auto;max-width:100%;padding:10px 16px;margin:8px 0">+ Adicionar forma de pagamento</button>
</fieldset><button type="submit" id="save-order">Salvar</button></form><script>
const piecesList = document.getElementById('pieces');
const pieceTemplate = document.getElementById('piece-template');
function numberPieces() {
  [...piecesList.children].forEach((row, index) => {
    row.querySelector('legend').textContent = 'Peça ' + (index + 1);
    row.querySelector('[data-remove]').disabled = piecesList.children.length === 1;
  });
}
function addPiece(piece = {}) {
  const row = pieceTemplate.content.firstElementChild.cloneNode(true);
  const fields = Object.fromEntries([...row.querySelectorAll('[data-field]')].map(input => [input.dataset.field, input]));
  for (const [key, input] of Object.entries(fields)) {
    input.value = piece[key] || (key === 'kind' ? input.options[0]?.value || '' : '');
  }
  fields.art_id.dataset.pending = piece.art_id || '';
  fields.art_id.addEventListener('change',()=>{fields.art_id.dataset.pending=fields.art_id.value;paintModel(fields.art_id);});
  row.querySelector('[data-legacy]').hidden = !piece.legacy;
  for (const input of row.querySelectorAll('[data-size]')) {
    input.value = piece.quantities?.[input.dataset.size] || '';
  }
  const babylookSection = row.querySelector('[data-babylook]');
  const updateOptions = () => {
    const isPanel = fields.kind.value === 'Painel';
    fields.dimensions.disabled = !isPanel;
    fields.dimensions.closest('label').hidden = !isPanel;
    fields.dimensions.closest('label').style.display = isPanel ? 'block' : 'none';
    const kind = fields.kind.value;
    const sizes = [...(({{piece_sizes|tojson}})[kind] || []), ...(kind === piece.kind ? Object.keys(piece.quantities || {}) : [])];
    const numberSizes = {{pants_sizes|tojson}};
    const childSizes = ['2','4','6','8','10','12','14','16'];
    const letterSizes = ['P','M','G','GG','XG','XGG','EX'];
    const sizeGrid = row.querySelector('[data-size]').closest('div');
    const orderedLabels = [...sizeGrid.querySelectorAll('label')];
    const groups = [
      {name:'Tamanhos infantis', items:childSizes},
      {name:'Tamanhos por letras', items:letterSizes},
      {name:'Numeração', items:numberSizes}
    ];
    sizeGrid.querySelectorAll('[data-size-heading]').forEach(el=>el.remove());
    for (const group of groups) {
      const active = orderedLabels.filter(label => group.items.includes(label.querySelector('[data-size]').dataset.size) && sizes.includes(label.querySelector('[data-size]').dataset.size));
      if (!active.length) continue;
      const heading = document.createElement('strong');
      heading.dataset.sizeHeading='';
      heading.textContent=group.name;
      heading.style.cssText='grid-column:1/-1;margin-top:12px;padding:8px 10px;border-left:4px solid #a5ed4c;background:rgba(165,237,76,.08);border-radius:4px';
      sizeGrid.append(heading);
      active.forEach(label=>sizeGrid.append(label));
    }
    orderedLabels.filter(label => !groups.some(group=>group.items.includes(label.querySelector('[data-size]').dataset.size))).forEach(label=>sizeGrid.append(label));
    for (const input of row.querySelectorAll('[data-size]')) {
      input.disabled = !sizes.includes(input.dataset.size);
      input.closest('label').hidden = input.disabled;
    }
    babylookSection.hidden = !babylookSection.querySelector('[data-size]:enabled');
    for (const label of row.querySelectorAll('[data-shirt]')) {
      label.hidden = ['Short', 'Bermuda', 'Painel', 'Calça'].includes(fields.kind.value) && !piece.collar && !piece.sleeve;
      label.querySelector('select').disabled = label.hidden;
    }
  };
  fields.kind.addEventListener('change', updateOptions);
  row.querySelector('[data-remove]').addEventListener('click', () => { row.remove(); numberPieces(); });
  updateOptions();
  piecesList.append(row);
  numberPieces();
  if (typeof refreshArtOptions === 'function' && artOptionsReady) refreshArtOptions();
}
let artOptionsReady=false;
const existingPieces = {{pieces|tojson}};
if (existingPieces.length) existingPieces.forEach(addPiece);
else addPiece();
document.getElementById('add-piece').addEventListener('click', () => addPiece());
piecesList.closest('form').addEventListener('submit', () => {
  document.getElementById('pieces-data').value = JSON.stringify([...piecesList.children].map(row => ({
    ...Object.fromEntries([...row.querySelectorAll('[data-field]:enabled')].map(input => [input.dataset.field, input.value])),
    quantities: Object.fromEntries([...row.querySelectorAll('[data-size]:enabled')].filter(input => Number(input.value) > 0).map(input => [input.dataset.size, Number(input.value)]))
  })));
});

const artModels = {{art_models|tojson}};
const modelPalette=['#1769aa','#a12474','#287c45','#b45309','#6843b5','#007c83','#b92e38','#52631c','#4256a3','#97532b','#8a398f','#246b66'];
function paintModel(select){const i=artModels.findIndex(m=>m.id===select.value);const color=i<0?'#64748b':modelPalette[i%modelPalette.length];select.closest('label').style.borderLeftColor=color;select.closest('fieldset').style.borderLeft='8px solid '+color;}
let nextArtId=0;
function newArtId(){let id;do{id='art-'+Date.now().toString(36)+'-'+(++nextArtId);}while(artModels.some(m=>m.id===id));return id;}
artModels.forEach((m,i)=>{if(!m.id)m.id='legacy-'+(i+1);});
function refreshArtOptions(){
 for(const select of piecesList.querySelectorAll('[data-field="art_id"]')){
  const current=select.dataset.pending||select.value;
  select.replaceChildren(new Option('Sem vínculo / selecionar depois',''));
  artModels.forEach((m,i)=>select.add(new Option((m.name||'Modelo '+(i+1))+' — '+(i+1),m.id)));
  select.value=artModels.some(m=>m.id===current)?current:'';
  select.dataset.pending=select.value;paintModel(select);
 }
}
artOptionsReady=true;
const artFiles = document.getElementById('art-files');
const artArea = document.getElementById('art-area');
const artPreviews = document.getElementById('art-previews');
const artFeedback = document.getElementById('art-feedback');
let readingArt = false;

function renderArtModels() {
  artPreviews.replaceChildren();
  document.getElementById('art-empty').hidden = artModels.length > 0;
  artModels.forEach((model, index) => {
    const card = document.getElementById('art-template').content.firstElementChild.cloneNode(true);
    const image = card.querySelector('img');
    const name = card.querySelector('input');
    const remove = card.querySelector('button');
    card.style.borderTop='8px solid '+modelPalette[index%modelPalette.length];
    image.src = model.image;
    image.alt = model.name || 'Modelo ' + (index + 1);
    name.value = model.name;
    name.addEventListener('input', () => { model.name = name.value; refreshArtOptions(); });
    remove.addEventListener('click', () => {
      if ([...piecesList.querySelectorAll('[data-field="art_id"]')].some(el=>el.value===model.id) && !confirm('Esta arte está vinculada a materiais. Remover somente a arte e manter as quantidades sem vínculo?')) return;
      artModels.splice(index, 1);
      artFeedback.textContent = 'Imagem removida.';
      renderArtModels();
    });
    artPreviews.append(card);
  });
  refreshArtOptions();
}

async function addArtFiles(files) {
  if (readingArt) return;
  readingArt = true;
  artFiles.disabled = true;
  artFeedback.textContent = 'Carregando imagens…';
  let skipped = 0;
  try {
    for (const file of files) {
      if (!['image/png','image/jpeg','image/webp','image/gif','image/bmp'].includes(file.type) || artModels.length >= 12 || file.size > 4500000) {
        skipped++;
        continue;
      }
      try {
        const image = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        if (image.length + artModels.reduce((total, model) => total + model.image.length, 0) > 6000000) {
          skipped++;
          continue;
        }
        artModels.push({id:newArtId(),name: file.name.replace(/[.][^.]+$/, '').slice(0, 80), image});
      } catch {
        skipped++;
      }
    }
    renderArtModels();
    artFeedback.textContent = skipped ? 'Algumas imagens não couberam ou têm formato incompatível. Use até 12 imagens e reduza o tamanho dos arquivos.' : 'Imagens adicionadas.';
  } finally {
    readingArt = false;
    artFiles.disabled = false;
    artArea.dispatchEvent(new Event('change',{bubbles:true}));
  }
}
artFiles.addEventListener('change', () => {
  const files = [...artFiles.files];
  artFiles.value = '';
  addArtFiles(files);
});
artArea.addEventListener('paste', event => {
  const files = [...event.clipboardData.files];
  if (files.length) {
    event.preventDefault();
    addArtFiles(files);
  }
});
artArea.closest('form').addEventListener('submit', event => {
  if (readingArt) {
    event.preventDefault();
    artFeedback.textContent = 'Aguarde o carregamento das imagens antes de salvar.';
    return;
  }
  document.getElementById('art-models').value = JSON.stringify(artModels);
});
renderArtModels();
</script><script>
for (const group of document.querySelectorAll('[data-payments]')) {
 const rows = group.querySelector('[data-payment-rows]');
 const template = group.querySelector('[data-payment-template]');
 function addPaymentRow() {
  const row = template.content.firstElementChild.cloneNode(true);
  const method = row.querySelector('select');
  const amount = row.querySelector('input');
  method.addEventListener('change', () => { amount.required = false; });
  amount.addEventListener('input', () => { method.required = Boolean(amount.value); });
  row.querySelector('[data-remove-payment]').addEventListener('click', () => { row.remove(); });
  rows.append(row);
 }
 group.querySelector('[data-add-payment]').addEventListener('click', addPaymentRow);
 addPaymentRow();
}
</script><script>
(()=>{
 const form=document.getElementById('order-form'), status=document.getElementById('draft-status'), err=document.getElementById('draft-error');
 const key=form.elements.draft_id.value, scope={{draft_scope|tojson}}, storageKey='osdraft:'+scope+':'+key;
 const orderId={{(o.id if o else '')|tojson}};
 form.action=location.pathname;
 let server={{draft_payload|tojson}}, local=null;
 try{local=JSON.parse(localStorage.getItem(storageKey)||'null');}catch{}
 const restored=local||server;
 if(Object.keys(restored).length)status.textContent='Rascunho recuperado automaticamente';
 function restorePayload(restored){
  for(const [k,v] of Object.entries(restored)){
   if(['pieces','art_models','pay_amount','pay_method'].includes(k))continue;
   const el=form.elements.namedItem(k);if(el && 'value' in el)el.value=v[0]||'';
  }
  try{if(restored.art_models?.[0]){const recovered=JSON.parse(restored.art_models[0]);if(Array.isArray(recovered)){artModels.splice(0,artModels.length,...recovered);renderArtModels();}}
  if(restored.pieces?.[0]){const recovered=JSON.parse(restored.pieces[0]);if(Array.isArray(recovered)&&recovered.length){piecesList.replaceChildren();recovered.forEach(addPiece);}}
  if(restored.pay_amount){const group=form.querySelector('[data-payments]'), rows=group.querySelector('[data-payment-rows]');rows.replaceChildren();restored.pay_amount.forEach((v,i)=>{group.querySelector('[data-add-payment]').click();const row=rows.lastElementChild;row.querySelector('input').value=v;row.querySelector('select').value=restored.pay_method[i]||'';});}
  }catch(e){err.textContent='Parte do rascunho não pôde ser recuperada.';}
 }
 if(Object.keys(restored).length)restorePayload(restored);
 function collect(){
  document.getElementById('pieces-data').value=JSON.stringify([...piecesList.children].map(row=>({...Object.fromEntries([...row.querySelectorAll('[data-field]:enabled')].map(el=>[el.dataset.field,el.value])),quantities:Object.fromEntries([...row.querySelectorAll('[data-size]:enabled')].filter(el=>Number(el.value)>0).map(el=>[el.dataset.size,Number(el.value)]))})));
  document.getElementById('art-models').value=JSON.stringify(artModels);
  const data=new FormData(form);data.set('pieces',document.getElementById('pieces-data').value);data.set('art_models',document.getElementById('art-models').value);data.set('draft_order',orderId);
  const payload={};for(const [k,v] of data){if(typeof v==='string'&&!['csrf','draft_id','draft_order'].includes(k))(payload[k]??=[]).push(v);}
  return {data,payload};
 }
 let last=JSON.stringify(server),busy=false,submitting=false,queued=false;
 let baseline=JSON.stringify(collect().payload),dirty=Object.keys(restored).length>0, timer;
 const database=new Promise((resolve,reject)=>{const req=indexedDB.open('osdstak-drafts',1);req.onupgradeneeded=()=>req.result.createObjectStore('drafts');req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});
 database.catch(()=>{});
 async function backup(payload){try{const db=await database;await new Promise((resolve,reject)=>{const tx=db.transaction('drafts','readwrite');tx.objectStore('drafts').put(payload,storageKey);tx.oncomplete=resolve;tx.onerror=reject;tx.onabort=reject;});return true;}catch{return false;}}
 async function clearBackup(){try{localStorage.removeItem(storageKey);const db=await database;db.transaction('drafts','readwrite').objectStore('drafts').delete(storageKey);}catch{}}
 database.then(db=>new Promise((resolve,reject)=>{const req=db.transaction('drafts').objectStore('drafts').get(storageKey);req.onsuccess=()=>resolve(req.result);req.onerror=reject;})).then(saved=>{if(saved&&!local&&JSON.stringify(saved)!==JSON.stringify(server)&&!dirty){restorePayload(saved);dirty=true;status.textContent='Rascunho recuperado do navegador';persist(true);}}).catch(()=>{});
 history.replaceState(null,'',location.pathname+'?draft='+encodeURIComponent(key));
 async function persist(force=false){
  if(submitting)return;
  if(busy||readingArt){queued=true;return;}
  queued=false;
  const {data,payload}=collect(), snapshot=JSON.stringify(payload);
  if(!force&&(!dirty||snapshot===last))return;
  busy=true;status.textContent='Salvando rascunho…';
  let localOk=false;try{localStorage.setItem(storageKey,snapshot);localOk=true;}catch{}
  localOk=(await backup(payload))||localOk;
  try{const res=await fetch('/rascunhos/salvar',{method:'POST',body:new URLSearchParams(data)});if(!res.ok)throw Error('HTTP '+res.status);const result=await res.json();if(!result.ok||result.draft_id!==key)throw Error();last=snapshot;if(JSON.stringify(collect().payload)===snapshot){await clearBackup();}if(result.saved_order_id){await clearBackup();status.textContent='Pedido salvo definitivamente';}else{status.textContent='Rascunho salvo no servidor — disponível na aba Rascunhos';}}
  catch{status.textContent=localOk?'Cópia local salva — ainda NÃO aparece na aba Rascunhos; tentando enviar':'Rascunho não salvo — tente novamente';}
  finally{busy=false;if(queued&&!submitting&&!readingArt){queued=false;setTimeout(()=>persist(true),0);}}
 }
 document.getElementById('save-draft').addEventListener('click',()=>persist(true));
 function changed(){if(submitting)return;dirty=true;const {payload}=collect();try{localStorage.setItem(storageKey,JSON.stringify(payload));}catch{try{localStorage.removeItem(storageKey);}catch{}}backup(payload);clearTimeout(timer);timer=setTimeout(()=>persist(),700);}
 form.addEventListener('input',changed);form.addEventListener('change',changed);
 const observer=new MutationObserver(changed);observer.observe(piecesList,{childList:true});observer.observe(artPreviews,{childList:true});
 window.addEventListener('online',()=>persist(true));
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&dirty&&!submitting){changed();persist(true);}});
 setInterval(()=>persist(),5000);
 form.addEventListener('invalid',event=>{err.textContent='Confira o campo: '+(event.target.closest('label')?.textContent.trim()||event.target.name||'valor inválido')+'. '+event.target.validationMessage;err.scrollIntoView({block:'center'});},true);
 form.addEventListener('submit',async event=>{
  event.preventDefault();if(submitting)return;
  if(readingArt){err.textContent='Aguarde o carregamento das imagens.';return;}
  let data,payload;try{({data,payload}=collect());}catch(e){err.textContent='Não foi possível preparar os dados: '+e.message;return;}
  submitting=true;err.textContent='';status.textContent='Salvando pedido…';document.getElementById('save-order').disabled=true;
  try{localStorage.setItem(storageKey,JSON.stringify(payload));}catch{}
  await backup(payload);
  try{
   const res=await fetch(form.action,{method:'POST',body:new URLSearchParams(data),redirect:'follow'});
   const target=new URL(res.url,location.href);
   if(res.ok&&res.redirected&&target.origin===location.origin&&/^\/os\/\d+$/.test(target.pathname)){
    await clearBackup();location.assign(target.href);return;
   }
   const html=await res.text();const doc=new DOMParser().parseFromString(html,'text/html');const detail=doc.querySelector('main p')?.textContent||doc.querySelector('p')?.textContent||('HTTP '+res.status);err.textContent='Pedido não confirmado: '+detail+' — rascunho mantido.';err.scrollIntoView({block:'center'});
  }catch{err.textContent='Falha de conexão. O rascunho foi mantido.';}
  finally{submitting=false;document.getElementById('save-order').disabled=false;dirty=true;persist(true);}
 });
 window.addEventListener('pagehide',()=>{if(!submitting&&dirty){const {payload}=collect();try{localStorage.setItem(storageKey,JSON.stringify(payload));}catch{}backup(payload);}});
})();
</script>'''
PIECE_KINDS=('Camisa','Short','Bermuda','Painel','Jaleco','Calça','Blusa')
PRODUCTS=('Sublimação','Bordado','Serigrafia')
PADRE_COLLARS=('Padre','Padre com zíper')
COLLARS=('Careca','Polo','V',*PADRE_COLLARS)
SLEEVES=('Curta','Longa')
SIZE_OPTIONS=('2','4','6','8','10','12','14','16','P','M','G','GG','XG','XGG','EX')
PANTS_SIZES=tuple(str(size) for size in range(34,61,2))
LETTER_SIZES=('P','M','G','GG','XG','XGG','EX')
SHORT_SIZES=(*LETTER_SIZES,*PANTS_SIZES)

BABYLOOK_SIZES=tuple(f'{size} Babylook' for size in ('P','M','G','GG','XG','XGG'))
SHIRT_SIZE_OPTIONS=(*SIZE_OPTIONS[:-1],'XG','XGG',*BABYLOOK_SIZES)

PIECE_SIZE_GROUPS={
 'infantil':('Tamanhos infantis',SIZE_OPTIONS[:8]),
 'letras':('Tamanhos por letras',LETTER_SIZES),
 'babylook':('Tamanhos Babylook',BABYLOOK_SIZES),
 'numeracao':('Numeração',PANTS_SIZES),
}

def size_field(kind):
 return 'shirt_size' if kind in ('Camisa','Blusa','Jaleco') else 'size'

ORDER_FORM_FIELDS={
 'kind':('Tipos de peça',PIECE_KINDS,40),
 'product':('Tipos de confecção',PRODUCTS,40),
 'collar':('Golas',COLLARS,40),
 'sleeve':('Mangas',SLEEVES,30),
 'size':('Tamanhos das outras peças',SHORT_SIZES,40),
 'shirt_size':('Tamanhos das camisas',SHIRT_SIZE_OPTIONS,16),
 'method':('Formas de pagamento',('Pix','Dinheiro','Cartão de crédito','Cartão de débito'),30),
 'fabric':('Tecidos',(),80),
}

def piece_size_options(options=None):
 saved={record.field:record.options for record in OrderFormOptions.query.filter(OrderFormOptions.field.like('piece_size_%')).all()}
 defaults={
  'Camisa':SHIRT_SIZE_OPTIONS,'Blusa':SHIRT_SIZE_OPTIONS,'Jaleco':SHIRT_SIZE_OPTIONS,
  'Short':SHORT_SIZES,'Bermuda':SHORT_SIZES,'Calça':PANTS_SIZES,'Painel':()
 }
 kinds=(options or {}).get('kind',PIECE_KINDS)
 return {kind:list(saved.get('piece_size_'+kind,defaults.get(kind,SIZE_OPTIONS))) for kind in kinds}

def order_form_options(previous=(),method=None):
 saved={record.field:record.options for record in OrderFormOptions.query.all()}
 if 'collar_v2' in saved:saved['collar']=saved['collar_v2']
 elif 'collar' in saved:saved['collar']=list(dict.fromkeys((*saved['collar'],*PADRE_COLLARS)))
 options={field:list(dict.fromkeys((*default,*saved.get(field,())))) for field,(_,default,_) in ORDER_FORM_FIELDS.items()}
 if 'Babylook' in options['shirt_size']:
  sizes=options['shirt_size']
  index=sizes.index('Babylook')
  sizes[index:index+1]=[size for size in BABYLOOK_SIZES if size not in sizes]
 for piece in previous:
  for field in ('kind','product','collar','sleeve'):
   value=piece.get(field)
   if value and value not in options[field]:options[field].append(value)
  sizes=options[size_field(piece['kind'])]
  for size in piece['quantities']:
   if size not in sizes:sizes.append(size)
 options['method']=[m for m in options['method'] if m.strip().casefold() not in ('cartão','cartao')]
 if method and method not in options['method'] and method.strip().casefold() not in ('cartão','cartao'):options['method'].append(method)
 return options

def ordered_sizes(quantities):
 return dict.fromkeys((*SHIRT_SIZE_OPTIONS,*SIZE_OPTIONS,*quantities))

def order_pieces(o):
 if o is None:return []
 record=db.session.get(OrderPieces,o.id)
 if record:return record.pieces
 raw=o.sizes or ''
 quantities={}
 legacy=[]
 for part in filter(None,(text.strip() for text in raw.split('|'))):
  match=re.fullmatch(r'([^:]+):\s*(\d{1,6})',part)
  if match and match[1] in (*SHIRT_SIZE_OPTIONS,*SIZE_OPTIONS,'Babylook'):
   if int(match[2]):quantities[match[1]]=int(match[2])
  else:legacy.append(part)
 return [dict(kind='Camisa',product=o.product or '',collar=o.collar or '',
              sleeve=o.sleeve or '',quantities=quantities,legacy=' | '.join(legacy))]

def submitted_pieces(raw,options,previous=()):
 try:pieces=json.loads(raw)
 except (ValueError,TypeError):abort(400)
 if not isinstance(pieces,list) or not pieces or len(pieces)>100:abort(400)
 result=[]
 allowed_sizes={kind:set(sizes) for kind,sizes in piece_size_options(options).items()}
 for piece in previous:
  allowed_sizes[piece['kind']].update(piece['quantities'])
 for piece in pieces:
  if not isinstance(piece,dict) or piece.get('kind') not in options['kind']:abort(400)
  quantities=piece.get('quantities')
  if not isinstance(quantities,dict) or any(size not in allowed_sizes[piece['kind']] or type(qty) is not int or not 1<=qty<=999999 for size,qty in quantities.items()):abort(400)
  clean={'kind':piece['kind'],'quantities':quantities}
  for field in ('product','collar','sleeve'):
   value=piece.get(field,'')
   if value and value not in options[field]:abort(400)
   clean[field]=value
  fabric=piece.get('fabric','')
  if not isinstance(fabric,str) or len(fabric)>80:abort(400)
  clean['fabric']=fabric.strip()
  art_id=piece.get('art_id','')
  if not isinstance(art_id,str) or len(art_id)>80:abort(400)
  clean['art_id']=art_id
  dimensions=piece.get('dimensions','')
  if not isinstance(dimensions,str) or len(dimensions)>60:abort(400)
  clean['dimensions']=dimensions.strip() if piece['kind']=='Painel' else ''
  legacy=piece.get('legacy','')
  if not isinstance(legacy,str):abort(400)
  clean['legacy']=legacy
  result.append(clean)
 return result

def order_art_models(o):
 if not o or not o.art:return []
 if o.art.startswith('data:image/'):return [{'name':'','image':o.art}]
 return json.loads(o.art)

def submitted_art_models(raw,previous):
 try:models=json.loads(raw)
 except (ValueError,TypeError):abort(400)
 if not isinstance(models,list) or len(models)>12:abort(400)
 previous_images={model['image'] for model in previous}
 result=[]
 for model in models:
  if not isinstance(model,dict):abort(400)
  name,image=model.get('name'),model.get('image')
  if not isinstance(name,str) or len(name)>80 or not isinstance(image,str) or len(image)>6000000:abort(400)
  if image not in previous_images and not re.fullmatch(r'data:image/(?:png|jpeg|webp|gif|bmp);base64,[A-Za-z0-9+/]+={0,2}',image):abort(400)
  art_id=model.get('id') or 'legacy-'+str(len(result)+1)
  if not isinstance(art_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',art_id) or any(m['id']==art_id for m in result):abort(400)
  result.append({'id':art_id,'name':name.strip(),'image':image})
 if sum(len(model['image']) for model in result)>6000000:abort(400)
 return result

def draft_owned(key,order_id=None,lock=False):
 if not re.fullmatch(r'[a-f0-9-]{36}',key or ''):abort(400)
 q=OrderDraft.query.filter_by(id=key)
 d=(q.with_for_update() if lock else q).first()
 if d and (d.user_id!=me().id or d.store_id!=selected_store() or d.order_id!=order_id):abort(403)
 return d

def draft_store(key,order_id,payload):
 d=draft_owned(key,order_id,True)
 if not d:
  d=OrderDraft(id=key,user_id=me().id,store_id=selected_store(),order_id=order_id,payload={})
  db.session.add(d)
 if not d.saved_order_id:
  d.payload=payload;d.updated=datetime.utcnow()
 return d

@app.route('/rascunhos')
def drafts():
 if not (can('new') or can('edit')):abort(403)
 rows=OrderDraft.query.filter_by(user_id=me().id,store_id=selected_store(),saved_order_id=None).order_by(OrderDraft.updated.desc()).all()
 return page('Pedidos','''<style>.draft-tabs{display:flex;gap:8px;flex-wrap:wrap;padding:10px;border:1px solid #40543a;border-radius:10px;background:#162117}.draft-tabs a{padding:10px;color:#dcebd6;text-decoration:none;font-weight:bold}.draft-tabs a[aria-current]{background:#344a31;border-radius:7px}</style><p>Loja atual: <strong>{{store.name if store else 'Sem acesso'}}</strong></p><nav class="draft-tabs"><a href="/">Em aberto</a><a href="/?view=completed">Finalizados</a><a href="/rascunhos" aria-current="page">Rascunhos ({{rows|length}})</a><a href="/?view=deleted">Lixeira</a></nav><p>Pedidos ainda não salvos definitivamente.</p>{% for d in rows %}<div style="padding:12px;border-bottom:1px solid #648b4a"><b>{{(d.payload.get('client') or ['Cliente não informado'])[0] or 'Cliente não informado'}}</b> · {{d.updated.strftime('%d/%m %H:%M')}} UTC <a href="{{('/os/'+d.order_id|string+'/edit') if d.order_id else '/new'}}?draft={{d.id}}">Continuar</a> <a href="/rascunhos/{{d.id}}/imprimir" target="_blank" rel="noopener">Imprimir / PDF</a>{% if can('finish') and can('edit' if d.order_id else 'new') %}<form method="post" action="/rascunhos/{{d.id}}/fechar" style="display:inline"><input type="hidden" name="csrf" value="{{csrf}}"><button type="submit" style="background:#397c26;color:white">Fechar pedido</button></form>{% endif %}<form method="post" action="/rascunhos/{{d.id}}/excluir" style="display:inline" onsubmit="return confirm('Excluir este rascunho?')"><input type="hidden" name="csrf" value="{{csrf}}"><button>Excluir</button></form></div>{% else %}<p>Nenhum rascunho salvo no servidor.</p>{% endfor %}''',rows=rows,store=db.session.get(Store,selected_store()) if selected_store() else None)

@app.route('/rascunhos/<key>/fechar',methods=['POST'])
def close_draft(key):
 if not can('finish') or selected_store() is None:abort(403)
 d=OrderDraft.query.filter_by(id=key,user_id=me().id,store_id=selected_store()).first_or_404()
 if not can('edit' if d.order_id else 'new'):abort(403)
 if d.saved_order_id:return redirect('/?view=completed',code=303)
 o=Order.query.filter_by(id=d.order_id,store_id=selected_store()).first() if d.order_id else None
 if d.order_id and (not o or db.session.get(OrderDeletion,d.order_id)):
  return page('Pedido na lixeira','''<p>O pedido vinculado a este rascunho não está ativo. Restaure a OS original na lixeira antes de fechar o rascunho. Nenhum dado foi excluído.</p><a href="/?view=deleted">Abrir lixeira</a> · <a href="/rascunhos">Voltar aos rascunhos</a>'''),409
 if o and not access(o):abort(403)
 payload=[(k,v) for k,values in d.payload.items() if k not in ('csrf','draft_id','draft_order') for v in values]
 request.form=ImmutableMultiDict(payload+[('csrf',session['csrf']),('draft_id',key)])
 return commit_draft_order(o,complete=True)

@app.route('/rascunhos/<key>/excluir',methods=['POST'])
def discard_draft(key):
 d=OrderDraft.query.filter_by(id=key,user_id=me().id,store_id=selected_store(),saved_order_id=None).first_or_404()
 db.session.delete(d);db.session.commit()
 return redirect('/rascunhos')

@app.route('/rascunhos/salvar',methods=['POST'])
def autosave_draft():
 if selected_store() is None:abort(403)
 key=request.form.get('draft_id')
 order_id=request.form.get('draft_order',type=int)
 if not can('edit' if order_id else 'new'):abort(403)
 if order_id:
  o=order_query().filter_by(id=order_id).first_or_404()
  if not access(o) or o.store_id!=selected_store():abort(403)
 payload={k:v for k,v in request.form.lists() if k not in ('csrf','draft_id','draft_order')}
 d=draft_store(key,order_id,payload)
 db.session.commit()
 return jsonify(ok=True,draft_id=d.id,saved_order_id=d.saved_order_id)

def order_form(title,o=None):
 pieces=order_pieces(o)
 options=order_form_options(pieces,o.method if o else None)
 existing_payments=[]
 if o and can('pay'):
  for payment in Payment.query.filter_by(order_id=o.id).all():
   pm=db.session.get(PaymentMethod,payment.id)
   method=pm.method if pm else o.method
   if method and method not in options['method']:options['method'].append(method)
   existing_payments.append((payment,method))
 key=request.args.get('draft') or str(uuid.uuid4())
 d=draft_owned(key,o.id if o else None)
 if d and d.saved_order_id:
  if not o:return redirect('/os/'+str(d.saved_order_id))
  key=str(uuid.uuid4());d=None
 return page(title,FORM,o=o,draft_id=key,draft_payload=d.payload if d else {},draft_scope=str(me().id)+':'+str(selected_store()),stages=MATERIAL_STAGES,current_stage=material_stage(o) if o else 'Design',pieces=pieces,kinds=options['kind'],products=options['product'],
             collars=options['collar'],sleeves=options['sleeve'],size_options=tuple(dict.fromkeys((*options['shirt_size'],*options['size'],*PANTS_SIZES,*(size for sizes in piece_size_options(options).values() for size in sizes)))),
             piece_sizes=piece_size_options(options),
             pants_sizes=PANTS_SIZES,short_sizes=SHORT_SIZES,
             shirt_sizes=options['shirt_size'],other_sizes=options['size'],babylook_sizes=(*BABYLOOK_SIZES,'Babylook'),
             methods=options['method'],fabrics=options['fabric'],art_models=order_art_models(o),existing_payments=existing_payments)

def save(o):
 f=request.form
 previous=order_pieces(o) if o.id is not None else ()
 options=order_form_options(previous,o.method)
 if o.id is not None:
  for method in payment_breakdown(o):
   if method not in options['method']:options['method'].append(method)
 raw_pieces=f.get('pieces')
 if not raw_pieces or not raw_pieces.strip():
  abort(400,description='As peças não foram carregadas corretamente. Abra o rascunho novamente e confira as peças antes de salvar.')
 pieces=submitted_pieces(raw_pieces,options,previous)
 entries=payment_entries(f,options['method'])
 if entries and not can('pay'):abort(403)
 if o.id is not None and can('pay'):
  for payment in Payment.query.filter_by(order_id=o.id).all():
   key='existing_method_'+str(payment.id)
   if key in f:
    method=f[key]
    if method not in options['method']:abort(400)
    db.session.merge(PaymentMethod(payment_id=payment.id,method=method))
 if 'entry' in f and money_amount(f['entry']):abort(400)
 for k in ('attendant','client','phone','delivery','notes'):setattr(o,k,f.get(k,''))
 o.product,o.collar,o.sleeve=(pieces[0][k] for k in ('product','collar','sleeve'))
 o.sizes=' | '.join(filter(None,[*(f'{size}: {qty}' for size,qty in pieces[0]['quantities'].items()),pieces[0]['legacy']]))
 if 'art_models' in f:
  models=submitted_art_models(f['art_models'],order_art_models(o))
  o.art=json.dumps(models,ensure_ascii=False) if models else ''
  art_names={m['id']:m['name'] or 'Modelo '+str(i+1) for i,m in enumerate(models)}
  for piece in pieces:
   if piece['art_id'] and piece['art_id'] not in art_names:abort(400,description='Modelo de arte inválido.')
   piece['art_name']=art_names.get(piece['art_id'],'')
 elif f.get('art','').startswith('data:image/') and len(f['art'])<5000000:
  o.art=f['art']
 total=money_amount(f.get('total'))
 if sum(amount for amount,_ in entries)>total-paid(o):abort(400,description='O total do pedido não pode ser menor que os pagamentos já recebidos mais os novos recebimentos.')
 o.total=total;db.session.flush()
 record=db.session.get(OrderPieces,o.id)
 if record:record.pieces=pieces
 else:db.session.add(OrderPieces(order_id=o.id,pieces=pieces))
 stage=f.get('material_stage')
 if stage in MATERIAL_STAGES:db.session.merge(OrderLocation(order_id=o.id,stage=stage))
 elif stage not in (None,'Não informado'):abort(400)
 record_payments(o.id,entries)
def commit_draft_order(o,complete=False):
 key=request.form.get('draft_id') or str(uuid.uuid4())
 oid=o.id if o else None
 payload={k:v for k,v in request.form.lists() if k not in ('csrf','draft_id','draft_order')}
 d=draft_store(key,oid,payload)
 if d.saved_order_id:return redirect('/os/'+str(d.saved_order_id))
 db.session.commit()
 try:
  d=draft_owned(key,oid,True)
  if d.saved_order_id:return redirect('/os/'+str(d.saved_order_id))
  if oid:
   o=order_query().filter_by(id=oid).with_for_update().first_or_404()
   if not access(o):abort(403)
  else:
   o=Order(store_id=selected_store());db.session.add(o)
  save(o);db.session.flush()
  if complete and not db.session.get(OrderCompletion,o.id):
   db.session.add(OrderCompletion(order_id=o.id))
  d.saved_order_id=o.id;d.payload={}
  db.session.commit()
  return redirect('/?view=completed' if complete else '/os/'+str(o.id),code=303)
 except Exception as exc:
  db.session.rollback()
  app.logger.exception('Falha ao salvar OS; rascunho preservado')
  message=exc.description if isinstance(exc,HTTPException) and exc.code==400 else 'Não foi possível salvar o pedido. Revise os campos e tente novamente.'
  return page('Pedido não salvo','''<p>{{message}}</p><p>Rascunho preservado.</p><a href="{{target}}">Continuar editando</a>''',message=message,target=('/os/'+str(oid)+'/edit' if oid else '/new')+'?draft='+key),400

@app.route('/new',methods=['GET','POST'])
def new():
 if request.method=='POST':
  if selected_store() is None:abort(403)
  return commit_draft_order(None)
 return order_form('Nova OS')
@app.route('/os/<int:id>/edit',methods=['GET','POST'])
def edit(id):
 if request.method=='POST':
  o=order_query().filter_by(id=id).with_for_update().first_or_404()
  if not access(o):abort(403)
  return commit_draft_order(o)
 o=order_query().filter_by(id=id).first_or_404()
 if not access(o):abort(403)
 return order_form('Editar OS',o)
@app.route('/os/<int:id>')
def detail(id):
 o=order_query().filter_by(id=id).first_or_404()
 if not access(o):abort(403)
 return render_order_sheet(o)

@app.route('/rascunhos/<key>/imprimir')
def print_draft(key):
 d=OrderDraft.query.filter_by(id=key,user_id=me().id,store_id=selected_store(),saved_order_id=None).first_or_404()
 if not can('edit' if d.order_id else 'new'):abort(403)
 original=order_query().filter_by(id=d.order_id).first_or_404() if d.order_id else None
 if original and (not access(original) or original.store_id!=d.store_id):abort(403)
 f=ImmutableMultiDict([(k,v) for k,values in d.payload.items() for v in values])
 previous=order_pieces(original)
 options=order_form_options(previous,original.method if original else None)
 totals=payment_breakdown(original) if original else {}
 for method in totals:
  if method not in options['method']:options['method'].append(method)
 pieces=submitted_pieces(f.get('pieces'),options,previous)
 models=submitted_art_models(f['art_models'],order_art_models(original)) if 'art_models' in f else order_art_models(original)
 names={m.get('id'):m['name'] or 'Modelo '+str(i+1) for i,m in enumerate(models)}
 for piece in pieces:piece['art_name']=names.get(piece.get('art_id'),'')
 if can('pay'):
  for amount,method in payment_entries(f,options['method']):totals[method]=totals.get(method,Decimal(0))+amount
 o=Order(id=d.order_id,store_id=d.store_id,created=original.created if original else d.updated,total=money_amount(f.get('total')))
 for k in ('attendant','client','phone','delivery','notes'):setattr(o,k,f.get(k,''))
 return render_order_sheet(o,draft=d,pieces=pieces,art_models=models,draft_totals=totals)

def render_order_sheet(o,draft=None,pieces=None,art_models=None,draft_totals=None):
 id=o.id
 s=db.session.get(Store,o.store_id)
 general_logo,_=general_brand()
 if pieces is None:pieces=order_pieces(o)
 sheet_paid=paid if draft is None else lambda _:sum(draft_totals.values(),Decimal(0))
 sheet_pct=pct if draft is None else lambda _:round(100*float(sheet_paid(o)/o.total)) if o.total else 0
 category_totals={}
 for piece in pieces:
  quantity=sum(piece['quantities'].values())
  if quantity:
   category=piece['kind']
   category_totals[category]=category_totals.get(category,0)+quantity
 phone=re.sub(r'\D','',o.phone or '')
 if len(phone) in (10,11):phone='55'+phone
 whatsapp_url=None
 if draft is None and 10<=len(phone)<=15:
  whatsapp_url='https://web.whatsapp.com/send?'+urlencode({'phone':phone,'text':f'Olá, {o.client}! Segue a sua ordem de serviço nº {o.id:06d}.'})
 if art_models is None:art_models=order_art_models(o)
 palette=('#1769aa','#a12474','#287c45','#b45309','#6843b5','#007c83','#b92e38','#52631c','#4256a3','#97532b','#8a398f','#246b66')
 for i,model in enumerate(art_models):model['display_color']=palette[i%len(palette)];model['display_id']=model.get('id') or 'legacy-'+str(i+1)
 model_colors={m['display_id']:m['display_color'] for m in art_models}
 for piece in pieces:piece['display_color']=model_colors.get(piece.get('art_id'),'#64748b')
 print_expand=(len(art_models)<=2 and len(pieces)<=4 and len(o.notes or '')<=220
               and (o.notes or '').count('\n')<=3 and not any(piece.get('legacy') for piece in pieces))
 return page('Rascunho — impressão' if draft else 'OS %06d'%id,'''<style>
.os-sheet{--ink:#000;--accent:#a6ed50;--line:#d7e1d4;--soft:#f6faf3;font:12px Arial,sans-serif;color:var(--ink);background:#fff;width:100%;box-sizing:border-box;margin:auto;padding:22px;border:1px solid var(--line);border-radius:12px;print-color-adjust:exact;-webkit-print-color-adjust:exact}
@media screen{main:has(>.os-sheet){width:calc(100% - 32px);max-width:none;box-sizing:border-box}}
.os-sheet *{box-sizing:border-box}
.os-top{display:flex;justify-content:space-between;align-items:start;gap:12px;border-bottom:1px solid var(--line);padding-bottom:14px}
.os-top h1{font-size:29px;margin:0;color:var(--ink);letter-spacing:.2px}
.os-top h1::before{content:"";display:block;width:40px;border-top:4px solid var(--accent);margin-bottom:8px}
.os-sub{color:var(--ink);margin-top:4px}.os-number{border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:5px;padding:9px 12px;min-width:95px;text-align:center}
.os-number p{font-size:16px;margin:5px 0 0;font-weight:bold}
.os-fields{display:grid;grid-template-columns:1fr 1fr;border:1px solid var(--line);margin-top:9px}
.os-field{padding:8px;border-bottom:1px solid var(--line);min-width:0;overflow-wrap:anywhere}.os-field.wide{grid-column:span 2}
.os-bar{border-left:4px solid var(--accent);border-bottom:1px solid var(--line);background:var(--soft);color:var(--ink);font-weight:bold;padding:7px 9px;letter-spacing:.4px}
.os-gallery{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding-top:8px}
.os-gallery.os-single{grid-template-columns:1fr}
.os-model{margin:0;border:1px solid var(--line);border-radius:5px;overflow:hidden;break-inside:avoid}
.os-model img{width:100%;height:230px;object-fit:contain;display:block;background:#fff}
.os-single img{height:360px}
.os-model figcaption{padding:6px 9px;border-top:1px solid var(--line);overflow-wrap:anywhere}
.os-section{margin-top:12px}.os-notes{border:1px solid var(--line);padding:9px;min-height:38px;white-space:pre-wrap}
.os-piece-sizes{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:16px;margin-top:6px}
.os-size-pair{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}
.os-size-label{display:inline-grid;place-items:center;min-width:1.85em;height:1.85em;padding:0 3px;background:var(--accent);border:1px solid #598520;color:#000;font-weight:bold}
.os-share-dialog{width:min(430px,calc(100% - 24px));box-sizing:border-box;padding:20px;border:1px solid #66875a;border-radius:10px;background:#19251b;color:#f1f7ef}
.os-share-dialog::backdrop{background:#0009}
.os-print-values{display:none}
@media print{.os-with-values .os-print-values{display:block;break-inside:avoid}.os-sheet.os-with-values.os-print-expand{min-height:0}.os-with-values .os-gallery.os-single{grid-template-rows:minmax(55mm,1fr)}.os-with-values .os-single img{height:55mm}.os-with-values.os-print-expand .os-single img{height:100%}}
.os-piece-total{font-size:15px;float:right;margin-left:8px}
.os-quantity-summary{margin-top:8px;padding:9px 12px;border:1px solid var(--line);border-left:4px solid var(--accent);background:var(--soft);break-inside:avoid}
.os-quantity-summary dl{display:flex;gap:8px 20px;flex-wrap:wrap;margin:6px 0 0}
.os-quantity-summary dl div{display:flex;align-items:baseline;gap:6px}
.os-quantity-summary dd{margin:0;font-weight:bold;font-size:1.15em}
.os-brands{display:flex;align-items:center;gap:12px;flex-wrap:wrap}.os-logo{display:block;width:auto;height:auto;max-height:65px;max-width:min(200px,100%);object-fit:contain;margin-bottom:8px}
@media(max-width:560px){.os-sheet{padding:12px}.os-top h1{font-size:21px}.os-gallery{grid-template-columns:1fr}.os-model img{height:200px}}
@media print{
 @page{size:A4 portrait;margin:8mm}
 html,body{width:100%;background:#fff}
 main{width:auto!important;box-shadow:none!important;color:#000}
 main>h2:first-child{display:none}
 .os-sheet{width:100%;max-width:none;padding:0;border:0;font-size:11px;line-height:1.25}
 .os-sheet .os-field,.os-model{break-inside:avoid}
 .os-top h1{font-size:25px}
 .os-gallery{grid-template-columns:repeat(2,minmax(0,1fr))}
 .os-gallery.os-single{grid-template-columns:1fr}
 .os-model img{height:50mm}
 .os-single img{height:90mm}
 .os-section{margin-top:9px}
 .os-bar{padding:5px 8px;break-after:avoid}
 .os-fields{margin-top:6px}
 .os-field{padding:6px 8px}
 .os-piece-sizes{font-size:14px}
 .os-piece-total{font-size:13px}
 .os-notes{min-height:13mm;overflow-wrap:anywhere}
 .os-sheet.os-print-expand{display:flex;flex-direction:column;min-height:279mm;font-size:12px}
 .os-print-expand .os-art-section{display:flex;flex-direction:column;flex:1 0 auto}
 .os-print-expand .os-gallery{flex:1 0 auto;grid-template-rows:minmax(58mm,1fr)}
 .os-print-expand .os-gallery.os-single{grid-template-rows:minmax(82mm,1fr)}
 .os-print-expand .os-model{display:flex;flex-direction:column}
 .os-print-expand .os-model-image{position:relative;flex:1}
 .os-print-expand .os-model img{position:absolute;inset:0;width:100%;height:100%}
 .os-print-expand .os-art-section:has(.os-no-art){flex:0 0 auto}
 .os-print-expand .os-notes-section{display:flex;flex-direction:column;flex:1 0 auto}
 .os-print-expand:has(.os-gallery) .os-notes-section{flex:0 0 auto}
 .os-print-expand .os-notes{flex:1}
 .no-print{display:none!important}
 html,body{margin:0!important;padding:0!important;height:auto!important;min-height:0!important}
 main{display:block!important;margin:0!important;padding:0!important;border:0!important;border-radius:0!important;min-height:0!important;height:auto!important;max-width:none!important}
 .os-sheet,.os-sheet.os-print-expand,.os-sheet.os-with-values.os-print-expand{display:flex;flex-direction:column;width:194mm;min-height:0;max-width:none;margin:0;box-sizing:border-box;break-inside:avoid}
 .os-sheet,.os-sheet.os-print-expand{font-size:14px;line-height:1.25}
 .os-sheet .os-top h1{font-size:29px}
 .os-sheet .os-number p{font-size:20px}
 .os-sheet .os-field{font-size:14px;padding:6px 8px}
 .os-sheet .os-bar{font-size:13px}
 .os-sheet .os-piece-sizes{font-size:19px}
 .os-sheet .os-piece-total{font-size:17px}
 .os-sheet .os-quantity-summary{font-size:15px}
 .os-sheet .os-model figcaption{font-size:17px!important}
 .os-sheet .os-notes-section{flex:0 0 auto;display:block}
 .os-sheet .os-notes{flex:none;min-height:9mm;font-size:13px}
 .os-sheet .os-art-section{display:flex;flex-direction:column;flex:1 0 auto}
 .os-sheet .os-gallery,.os-sheet.os-print-expand .os-gallery{flex:1 0 auto;grid-auto-rows:1fr;grid-template-rows:none}
 .os-sheet .os-model{display:flex;flex-direction:column}
 .os-sheet .os-model-image{position:relative;flex:1 0 auto;min-height:42mm}
 .os-sheet .os-model img{position:absolute;inset:0;width:100%;height:100%}
 .os-sheet .os-gallery.os-single .os-model-image{min-height:65mm}
 .os-sheet .os-art-section:has(.os-no-art){flex:0 0 auto}
 .os-sheet .os-section:last-child{margin-top:auto;padding-top:8px}
}
</style>
<div class="os-sheet{% if print_expand %} os-print-expand{% endif %}">
<div class="os-top"><div><div class="os-brands">
{% if show_store_logo %}<img class="os-logo" src="{{url_for('store_brand_image',store_id=s.id)}}" alt="Logomarca de {{s.name}}">{% endif %}</div><h1>ORDEM DE SERVIÇO</h1><div class="os-sub">Confecção e personalização</div></div><div class="os-number"><b>Nº DA OS</b><p>{{'%06d'|format(o.id) if o.id else 'RASCUNHO'}}{% if draft and o.id %} — RASCUNHO{% endif %}</p></div></div>
<div class="os-fields"><div class="os-field wide"><b>Nome do cliente:</b> {{o.client}}</div><div class="os-field"><b>Telefone / WhatsApp:</b> {{o.phone}}</div><div class="os-field"><b>Atendente:</b> {{o.attendant}}</div><div class="os-field"><b>Data do pedido:</b> {{local_order_date(o.created)}}</div><div class="os-field"><b>Data de entrega:</b> {{delivery.strftime("%d/%m/%Y") if delivery else "—"}}</div></div>
<div class="os-section os-art-section"><div class="os-bar">ARTES E MODELOS</div>
{% if art_models %}<div class="os-gallery{% if art_models|length == 1 %} os-single{% endif %}">
{% for model in art_models %}<figure class="os-model"><div class="os-model-image"><img src="{{model.image}}" alt="{{model.name or ('Modelo ' ~ loop.index)}}"></div><figcaption style="background:{{model.display_color}};color:white;font-size:14px;font-weight:800;padding:7px 10px;print-color-adjust:exact;-webkit-print-color-adjust:exact">{{model.name or ('Modelo ' ~ loop.index)}}</figcaption></figure>{% endfor %}
</div>{% else %}<div class="os-field os-no-art">Nenhuma arte anexada.</div>{% endif %}</div>
<div class="os-section"><div class="os-bar">PEÇAS E QUANTIDADES</div>
{% for piece in pieces %}
<div class="os-field" style="break-inside:avoid;border-left:7px solid {{piece.display_color}};print-color-adjust:exact;-webkit-print-color-adjust:exact">{% if piece.art_name %}<div style="background:{{piece.display_color}};color:white;font-size:14px;font-weight:800;padding:5px 8px;margin-bottom:5px">{{piece.art_name}}</div>{% endif %}<b>{{piece.kind}}{% if piece.collar %} · Gola {{piece.collar|lower}}{% endif %}{% if piece.sleeve %} · Manga {{piece.sleeve|lower}}{% endif %}</b>
{% if piece.product %} · {{piece.product}}{% endif %}
{% if piece.kind=='Painel' and piece.dimensions %}<div><b>Medidas (cm):</b> {{piece.dimensions}}</div>{% endif %}{% if piece.fabric %}<div><b>Tecido:</b> {{piece.fabric}}</div>{% endif %}
{% if piece.quantities %}<span class="os-piece-total"><b>{{piece.quantities.values()|sum}} un.</b></span><div class="os-piece-sizes">{% for size in ordered_sizes(piece.quantities) if size in piece.quantities %}<span class="os-size-pair"><span class="os-size-label">{{size}}</span><strong>{{piece.quantities[size]}}</strong></span>{% endfor %}</div>{% endif %}
{% if piece.legacy %}<div>{{piece.legacy}}</div>{% endif %}</div>
{% endfor %}
{% if category_totals %}
<div class="os-quantity-summary">
<b>Totais por categoria</b>
<dl>{% for category,total in category_totals.items() %}<div><dt>{{category}}</dt><dd>{{total}} un.</dd></div>{% endfor %}
<div><dt><b>Total geral</b></dt><dd>{{category_totals.values()|sum}} un.</dd></div></dl>
{% if pieces|selectattr('legacy')|list %}<small>Totais calculados com as quantidades preenchidas por tamanho.</small>{% endif %}
</div>
{% endif %}
</div>
<div class="os-section os-notes-section"><div class="os-bar">OBSERVAÇÕES</div><div class="os-notes">{{o.notes}}</div></div>
<div class="os-section"><div class="os-bar">APROVAÇÃO E PAGAMENTO</div><div class="os-fields"><div class="os-field"><b>Aprovação da arte:</b> ( ) Sim ( ) Não</div><div class="os-field"><b>Pagamento:</b> {{pct(o)}}% recebido</div></div></div>
<div class="os-section os-print-values"><div class="os-bar">VALORES DO PEDIDO</div><div class="os-fields"><div class="os-field"><b>Total:</b> R$ {{'%.2f'|format(o.total)|replace('.',',')}}</div><div class="os-field"><b>Valor recebido:</b> R$ {{'%.2f'|format(paid(o))|replace('.',',')}}</div><div class="os-field wide"><b>Restante:</b> R$ {{'%.2f'|format(o.total-paid(o))|replace('.',',')}}</div>{% if payment_methods %}<div class="os-field wide"><b>Formas de pagamento:</b> {% for method,amount in payment_methods.items() %}{{method}}: R$ {{'%.2f'|format(amount)|replace('.',',')}}{% if not loop.last %} · {% endif %}{% endfor %}</div>{% endif %}</div></div>
</div>

<div class="no-print" style="margin-top:20px"><button type="button" onclick="printOS(false)">Imprimir sem valores / PDF</button> <button type="button" onclick="printOS(true)">Imprimir com valores</button>
<script>
function fitOSPrint(){
 const sheet=document.querySelector('.os-sheet');
 const mm=document.createElement('div');
 mm.style.cssText='position:absolute;visibility:hidden;width:194mm;height:280mm;pointer-events:none';
 document.body.appendChild(mm);
 const w=mm.offsetWidth,h=mm.offsetHeight;
 mm.remove();
 sheet.style.zoom='1';
 sheet.style.minHeight='0';
 sheet.style.width=w+'px';
 const natural=Math.max(sheet.scrollHeight,sheet.getBoundingClientRect().height);
 const scale=Math.min(1,(h-4)/Math.max(1,natural));
 sheet.style.zoom=String(scale);
 sheet.style.width=(w/scale)+'px';
 sheet.style.minHeight=((h-4)/scale)+'px';
 const actual=sheet.getBoundingClientRect().height;
 if(actual>h-2){
  const adjusted=scale*(h-4)/actual;
  sheet.style.zoom=String(adjusted);
  sheet.style.width=(w/adjusted)+'px';
  sheet.style.minHeight=((h-4)/adjusted)+'px';
 }
}
async function printOS(withValues){
 const sheet=document.querySelector('.os-sheet');
 sheet.classList.toggle('os-with-values',withValues);
 await Promise.all(Array.from(sheet.querySelectorAll('img'),img=>img.decode?img.decode().catch(()=>{}):Promise.resolve()));
 if(document.fonts) await document.fonts.ready;
 window.print();
}
window.addEventListener('beforeprint',fitOSPrint);
window.addEventListener('afterprint',()=>{
 const sheet=document.querySelector('.os-sheet');
 sheet.classList.remove('os-with-values');
 sheet.style.removeProperty('zoom');
 sheet.style.removeProperty('min-height');
 sheet.style.removeProperty('width');
});
</script> {% if draft %}<a href="/rascunhos">Voltar aos rascunhos</a>{% else %}{% if can("edit") %}<a href="/os/{{o.id}}/edit">Editar</a>{% endif %}
{% if can_delete and can("delete") %}<form method="post" action="/os/{{o.id}}/excluir" style="display:inline-block;margin-left:10px" onsubmit="return window.confirm('Mover este pedido para a lixeira?')">
<input type="hidden" name="csrf" value="{{csrf}}">
<button type="submit" style="background:#702a2a;color:white">Excluir pedido</button>
</form>{% endif %}<p><b>Interno:</b> R$ {{o.total}} total | R$ {{paid(o)}} recebido | R$ {{o.total-paid(o)}} restante</p>{% if payment_methods %}<b>Recebido por forma de pagamento</b><ul>{% for method,amount in payment_methods.items() %}<li>{{method}} — R$ {{amount}}</li>{% endfor %}</ul>{% endif %}<form method="post" action="/os/{{o.id}}/pay"><input type="hidden" name="csrf" value="{{csrf}}"><fieldset data-payments style="margin:12px 0;padding:12px;border:1px solid #648b4a;border-radius:8px">
<legend>Pagamentos recebidos</legend>
<div data-payment-rows></div>
<template data-payment-template><div class="grid" style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:end;margin:12px 0;padding:12px;border:1px solid #c9d5c4;border-radius:10px">
<label>Forma de pagamento<select name="pay_method"><option value="">Selecione</option>{% for method in methods %}<option>{{method}}</option>{% endfor %}</select></label>
<label>Valor recebido<input name="pay_amount" type="number" min=".01" step=".01" placeholder="0,00"></label>
<button type="button" data-remove-payment style="grid-column:1/-1;justify-self:start;display:inline-block!important;width:fit-content!important;min-width:0!important;max-width:100%!important;padding:10px 16px!important;margin:0!important">Remover forma</button>
</div></template>
<button type="button" data-add-payment style="display:inline-block;width:auto;max-width:100%;padding:10px 16px;margin:8px 0">+ Adicionar forma de pagamento</button>
</fieldset><button>Registrar pagamentos</button></form><script>
for (const group of document.querySelectorAll('[data-payments]')) {
 const rows = group.querySelector('[data-payment-rows]');
 const template = group.querySelector('[data-payment-template]');
 function addPaymentRow() {
  const row = template.content.firstElementChild.cloneNode(true);
  const method = row.querySelector('select');
  const amount = row.querySelector('input');
  method.addEventListener('change', () => { amount.required = false; });
  amount.addEventListener('input', () => { method.required = Boolean(amount.value); });
  row.querySelector('[data-remove-payment]').addEventListener('click', () => { row.remove(); });
  rows.append(row);
 }
 group.querySelector('[data-add-payment]').addEventListener('click', addPaymentRow);
 addPaymentRow();
}
</script>{% endif %}</div>''',o=o,s=s,draft=draft,pct=sheet_pct,paid=sheet_paid,methods=order_form_options()['method'],payment_methods=payment_breakdown(o) if draft is None else draft_totals,pieces=pieces,category_totals=category_totals,whatsapp_url=whatsapp_url,can_delete=o.store_id==selected_store(),show_store_logo=bool(s and s.logo),ordered_sizes=ordered_sizes,art_models=art_models,print_expand=print_expand,local_order_date=local_order_date,delivery=delivery_date(o.delivery))

@app.route('/os/<int:id>/arquivo/<audience>/<format_name>')
def download_order_file(id,audience,format_name):
 if audience not in ('cliente','producao') or format_name not in ('pdf','jpeg'):abort(404)
 order=order_query().filter_by(id=id).first_or_404()
 if not access(order):abort(403)
 store=db.session.get(Store,order.store_id)
 general_logo,_=general_brand()
 logos=[store.logo] if store.logo else []
 delivery=delivery_date(order.delivery)
 pieces=[]
 totals={}
 for piece in order_pieces(order):
  label=' · '.join(filter(None,(piece['kind'],piece.get('collar'),piece.get('sleeve'),piece.get('product'))))
  quantities=piece['quantities']
  sizes='  |  '.join(f'{size}: {quantities[size]}' for size in ordered_sizes(quantities) if size in quantities)
  if piece.get('art_name'):label+=' · Modelo: '+piece['art_name']
  if piece.get('dimensions') and piece['kind']=='Painel':label+=' · Medidas (cm): '+piece['dimensions']
  if piece.get('fabric'):label+=' · Tecido: '+piece['fabric']
  pieces.append((label,'  |  '.join(filter(None,(sizes,piece.get('legacy'))))))
  if quantities:totals[piece['kind']]=totals.get(piece['kind'],0)+sum(quantities.values())
 payment=[]
 if audience=='cliente':
  received=paid(order)
  payment=[('Total',order.total or Decimal(0)),('Recebido',received),('Saldo',(order.total or Decimal(0))-received)]
 data=dict(title=f'Ordem de serviço {id:06d}',logos=logos,
           fields=[('Loja',store.name),('Cliente',order.client),('WhatsApp',order.phone),
                   ('Atendente',order.attendant),('Data do pedido',local_order_date(order.created)),
                   ('Entrega',delivery.strftime('%d/%m/%Y') if delivery else None)],
           art=order_art_models(order),pieces=pieces,totals=totals,notes=order.notes,payment=payment)
 pdf=make_order_pdf(data)
 output=pdf if format_name=='pdf' else make_order_jpeg(pdf)
 response=send_file(output,download_name=f'OS-{id:06d}-{audience}.{format_name}',
                    mimetype='application/pdf' if format_name=='pdf' else 'image/jpeg',as_attachment=True)
 response.headers['Cache-Control']='private, no-store'
 return response

@app.route('/os/<int:id>/pay',methods=['POST'])
def pay(id):
 o=order_query().filter_by(id=id).with_for_update().first_or_404()
 if not access(o):abort(403)
 entries=payment_entries(request.form,order_form_options()['method'])
 if not entries or sum(amount for amount,_ in entries)>o.total-paid(o):abort(400)
 record_payments(id,entries)
 db.session.commit();return redirect('/os/'+str(id))
@app.route('/search')
def search():
 q=request.args.get('q','').strip();orders=[]
 if q:
  orders=[o for o in visible_orders().order_by(Order.id.desc()).all() if (q.lower() in (o.client or '').lower() or q in str(o.id).zfill(6) or (any(c.isdigit() for c in q) and re.sub(r'\D','',q) in re.sub(r'\D','',o.phone or '')))][:100]
 return page('Pesquisar OS','''<form><input name="q" value="{{q}}" placeholder="Cliente, WhatsApp ou OS"><button>Pesquisar</button></form>{% for o in orders %}<p><a href="/os/{{o.id}}">OS {{'%06d'|format(o.id)}} — {{o.client}} — {{o.phone}}</a> · <b>{{material_stage(o)}}</b></p>{% endfor %}''',q=q,orders=orders,material_stage=material_stage)
@app.route('/finance')
def finance():
 stores=[db.session.get(Store,selected_store())] if selected_store() else []
 rows=[]
 for s in stores:
  oo=order_query().filter_by(store_id=s.id).all();rows.append((s.name,sum((o.total for o in oo),Decimal(0)),sum((paid(o) for o in oo),Decimal(0))))
 return page('Balanço','''<table><tr><th>Loja</th><th>Total</th><th>Recebido</th><th>Restante</th></tr>{% for n,t,p in rows %}<tr><td>{{n}}</td><td>R$ {{t}}</td><td>R$ {{p}}</td><td>R$ {{t-p}}</td></tr>{% endfor %}</table>''',rows=rows)
@app.route('/admin/formulario',methods=['GET','POST'])
def manage_order_form():
 if me().role!='admin':abort(403)
 options=order_form_options()
 if request.method=='POST':
  field=request.form.get('field')
  kind=request.form.get('piece_kind','')
  is_piece_size=field=='piece_size' and kind in options['kind']
  if not is_piece_size and field not in ORDER_FORM_FIELDS:abort(400)
  if is_piece_size:
   label,max_length='Tamanhos de '+kind,24
   values=piece_size_options(options)[kind]
  else:
   label,_,max_length=ORDER_FORM_FIELDS[field]
   values=options[field]
  name=request.form.get('value','').strip()
  action=request.form.get('action')
  if is_piece_size and action=='save_groups':
   selected=set(request.form.getlist('size_group'))
   if selected.difference(PIECE_SIZE_GROUPS):abort(400)
   grouped_sizes={size for _,sizes in PIECE_SIZE_GROUPS.values() for size in sizes}
   values=[size for key,(_,sizes) in PIECE_SIZE_GROUPS.items() if key in selected for size in sizes]+[size for size in values if size not in grouped_sizes]
  elif action=='add' and name and len(name)<=max_length and all(name.casefold()!=v.casefold() for v in values):
   values.append(name)
  elif action=='remove' and name in values and (field!='kind' or len(values)>1):
   values.remove(name)
  else:
   flash('Confira o nome da opção. O formulário precisa ter pelo menos um tipo de peça.','error')
   return redirect('/admin/formulario?piece='+__import__('urllib.parse',fromlist=['quote']).quote(kind)+'#piece-size-editor' if is_piece_size else '/admin/formulario#'+field,code=303)
  db.session.merge(OrderFormOptions(field='piece_size_'+kind if is_piece_size else ('collar_v2' if field=='collar' else field),options=values))
  db.session.commit()
  flash(f'{label}: opções atualizadas.','success')
  return redirect('/admin/formulario?piece='+__import__('urllib.parse',fromlist=['quote']).quote(kind)+'#piece-size-editor' if is_piece_size else '/admin/formulario#'+field,code=303)
 return page('Opções do formulário de pedidos','''{% for category,message in messages %}<p role="{{'alert' if category=='error' else 'status'}}">{{message}}</p>{% endfor %}
 <p>As alterações valem para novos pedidos. Os pedidos já salvos mantêm seus dados. O campo de tecido também aceita digitação livre.</p>
 <style>
.size-group-list{display:grid;gap:8px;margin:12px 0}
.size-group-list label{display:flex;align-items:flex-start;gap:10px;padding:10px;border:1px solid #506a49;border-radius:8px}
.size-group-list input[type=checkbox]{width:auto;margin:3px 0}
.size-group-list small{display:block;margin-top:3px}
.form-options-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}
.form-options-grid section{padding:14px;border:1px solid #506a49;border-radius:10px;min-width:0}
</style>
<h2>Tamanhos por tipo de peça</h2>
<p>Escolha a peça e marque os grupos que devem aparecer na OS. Ao salvar, cada grupo marcado inclui todos os tamanhos da lista.</p>
<label for="size-piece-picker"><b>Selecione o tipo de peça</b>
<select id="size-piece-picker">{% for kind in options['kind'] %}<option value="{{loop.index0}}">{{kind}}</option>{% endfor %}</select></label>
<div id="piece-size-editor">
{% for kind,sizes in piece_sizes.items() %}
<section data-piece-size-editor="{{loop.index0}}" {% if not loop.first %}hidden{% endif %} style="border:1px solid #506a49;border-radius:12px;padding:16px;margin:12px 0">
<h3>Tamanhos de {{kind}}</h3>
<form method="post">
<input type="hidden" name="csrf" value="{{csrf}}">
<input type="hidden" name="field" value="piece_size">
<input type="hidden" name="piece_kind" value="{{kind}}">
<div class="size-group-list">
{% for key,(label,group_sizes) in size_groups.items() %}
{% set active = group_sizes|select('in',sizes)|list %}
<label><input type="checkbox" name="size_group" value="{{key}}" {% if active %}checked{% endif %}>
<span><b>{{label}}</b><small>{{group_sizes|join(', ')}}</small>{% if active and active|length != group_sizes|length %}<small>Ativos atualmente: {{active|join(', ')}}</small>{% endif %}</span></label>
{% endfor %}
</div>
<button name="action" value="save_groups">Salvar grupos</button>
</form>
<p><b>Cadastrados:</b> {% if sizes %}{{sizes|join(', ')}}{% else %}Nenhum tamanho cadastrado{% endif %}</p>
<div class="form-options-grid">
<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="field" value="piece_size"><input type="hidden" name="piece_kind" value="{{kind}}">
<label>Adicionar tamanho<input name="value" maxlength="24" required placeholder="Ex.: 62 ou XGG"></label><button name="action" value="add">Adicionar</button></form>
{% if sizes %}<form method="post" onsubmit="return confirm('Retirar este tamanho somente de {{kind}}?')"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="field" value="piece_size"><input type="hidden" name="piece_kind" value="{{kind}}">
<label>Escolha o tamanho para retirar<select name="value">{% for size in sizes %}<option>{{size}}</option>{% endfor %}</select></label><button name="action" value="remove">Retirar tamanho</button></form>{% endif %}
</div></section>{% endfor %}
</div>
<script>
(()=>{const picker=document.getElementById('size-piece-picker');const sections=[...document.querySelectorAll('[data-piece-size-editor]')];const chosen=new URLSearchParams(location.search).get('piece');if(chosen){const found=[...picker.options].find(o=>o.textContent===chosen);if(found)picker.value=found.value;}
function show(){sections.forEach((section,i)=>{section.hidden=String(i)!==picker.value;});}
picker.addEventListener('change',show);show();})();
</script>
<h2>Cadastro de opções do pedido</h2>
<div class="form-options-grid">{% for field,(label,default,max_length) in fields.items() %}
 <section id="{{field}}" {% if field in ('size','shirt_size') %}hidden{% endif %}><h3>{{label}}</h3>
 <form method="post">
 <input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="field" value="{{field}}">
 <label>Nova opção<input name="value" required maxlength="{{max_length}}"></label>
 <button name="action" value="add">Adicionar</button></form>
 {% if options[field] %}<form method="post" onsubmit="return confirm('Retirar esta opção dos novos pedidos?')">
 <input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="field" value="{{field}}">
 <label>Opção cadastrada<select name="value">{% for option in options[field] %}<option>{{option}}</option>{% endfor %}</select></label>
 <button name="action" value="remove">Retirar opção</button></form>{% endif %}
 </section>{% endfor %}</div>''',fields=ORDER_FORM_FIELDS,options=options,piece_sizes=piece_size_options(options),size_groups=PIECE_SIZE_GROUPS,messages=get_flashed_messages(with_categories=True))

@app.route('/admin',methods=['GET','POST'])
def admin():
 if me().role!='admin':abort(403)
 if request.method=='POST':
  f=request.form
  if f.get('kind') in ('account','profile','password','active'):
   u=db.get_or_404(User,f.get('user',type=int))
   p=settings_for(u)
   if not p:p=UserSettings(user_id=u.id);db.session.add(p);db.session.flush()
   kind=f['kind']
   if kind=='account':
    name=f.get('name','').strip();sid=f.get('store',type=int)
    if not name or len(name)>80 or not db.session.get(Store,sid) or User.query.filter(db.func.lower(User.name)==name.lower(),User.id!=u.id).first():
     flash('Login inválido ou já utilizado.','error');return redirect('/admin')
    u.name=name;u.store_id=sid
   elif kind=='profile':
    if u.role=='admin':abort(400)
    profile=f.get('profile')
    permissions=f.getlist('permissions')
    if profile not in PROFILES or not set(permissions).issubset(PERMISSIONS) or 'orders' not in permissions:abort(400)
    p.profile=profile;p.permissions=permissions
   elif kind=='password':
    if len(f.get('password',''))<3:abort(400)
    u.password=generate_password_hash(f['password']);p.session_version+=1
    RecoveryToken.query.filter_by(user_id=u.id).delete()
    if u.id==me().id:session['version']=p.session_version
   elif kind=='active':
    if u.role=='admin':abort(400)
    p.active=not p.active;p.session_version+=1
   activity('Alterou '+kind+' de '+u.name);db.session.commit()
   flash('Alteração salva.','success');return redirect('/admin')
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
  if f.get('kind')=='store':
   st=Store(name=f['name']);db.session.add(st);db.session.flush()
   for u in User.query.filter(User.role!='admin').all():db.session.add(UserStoreBlock(user_id=u.id,store_id=st.id))
   activity('Cadastrou loja '+st.name)
  elif f.get('kind')=='permissions':
   u=db.get_or_404(User,int(f['user']))
   if u.role=='admin':abort(400)
   stores=Store.query.all()
   allowed={int(x) for x in f.getlist('allowed')}
   if not allowed or not allowed.issubset({x.id for x in stores}):abort(400)
   for store in stores:
    block=UserStoreBlock.query.filter_by(user_id=u.id,store_id=store.id).first()
    if store.id in allowed and block:db.session.delete(block)
    elif store.id not in allowed and not block:db.session.add(UserStoreBlock(user_id=u.id,store_id=store.id))
  elif f.get('kind')=='permission':
   uid=int(f['user']);sid=int(f['store'])
   u=db.get_or_404(User,uid);db.get_or_404(Store,sid)
   if u.role=='admin':abort(400)
   block=UserStoreBlock.query.filter_by(user_id=uid,store_id=sid).first()
   if f.get('allow')=='yes' and block:db.session.delete(block)
   elif f.get('allow')=='no' and not block:db.session.add(UserStoreBlock(user_id=uid,store_id=sid))
  elif f.get('kind')=='user':
   if len(f.get('password',''))<3:abort(400)
   name=f.get('name','').strip();sid=f.get('store',type=int)
   if not name or len(name)>80 or not db.session.get(Store,sid) or User.query.filter(db.func.lower(User.name)==name.lower()).first():
    flash('Login inválido ou já utilizado.','error');return redirect('/admin')
   u=User(name=name,password=generate_password_hash(f['password']),store_id=sid)
   db.session.add(u);db.session.flush()
   db.session.add(UserSettings(user_id=u.id,profile='Atendente',permissions=PROFILES['Atendente']))
   for st in Store.query.all():
    if st.id!=sid:db.session.add(UserStoreBlock(user_id=u.id,store_id=st.id))
   activity('Cadastrou '+name)
  db.session.commit();return redirect('/admin')
 stores=Store.query.order_by(Store.name).all()
 users=User.query.order_by(User.name).all()
 access={u.id:[st.id for st in stores if user_can_access_store(u,st.id)] for u in users}
 emails={e.user_id:e.email for e in RecoveryEmail.query.all()}
 return page('Gerenciamento de lojas e funcionários','''<style>
 .access-card{border:1px solid #78916e;border-radius:12px;padding:18px;margin:14px 0}
 .access-card h3{margin:0 0 8px}.access-options{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:10px;margin:12px 0}
 .access-options label{display:flex;align-items:center;gap:8px;padding:10px;border:1px solid #78916e;border-radius:8px;margin:0}
 .access-options input{width:auto!important;margin:0}.access-card details{margin-top:12px}.access-card summary{cursor:pointer}
 </style><p>Consulte e altere os acessos de cada funcionário em um único lugar.</p>
 <div class="grid"><a href="/admin/formulario">Configurar formulários</a><a href="/logomarca">Logomarcas</a><a href="#lojas" onclick="document.getElementById('lojas').open=true">Cadastrar loja</a><a href="/reports?period=day&store=all">Relatórios gerais</a></div>
 <details class="access-card"><summary><b>+ Cadastrar usuário</b></summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="user"><label>Login<input name="name" required></label><label>Senha<input name="password" type="password" minlength="3" required></label><label>Loja principal<select name="store">{% for st in stores %}<option value="{{st.id}}">{{st.name}}</option>{% endfor %}</select></label><p>Novos funcionários recebem acesso somente à loja principal e perfil Atendente.</p><button>Criar usuário</button></form></details>
 <div class="grid"><section class="access-card"><h3>{{users|length}} usuários</h3>{{stores|length}} lojas cadastradas</section><section class="access-card"><h3>{{users|selectattr('role','equalto','admin')|list|length}} Master</h3>Controle administrativo</section></div>
 {% for category,message in messages %}<p role="status">{{message}}</p>{% endfor %}
 <h3>Lojas cadastradas</h3><div class="grid">{% for st in stores %}<section class="access-card"><h3>{{st.name}}</h3><p>{{users|selectattr('store_id','equalto',st.id)|list|length}} funcionários vinculados</p><a href="/logomarca?target={{st.id}}">Alterar logomarca</a> · <button type="button" onclick="document.getElementById('store-filter').value='{{st.id}}';filterUsers()">Ver funcionários</button></section>{% endfor %}</div><h3>Funcionários cadastrados ({{users|length}})</h3><div class="grid"><label>Pesquisar funcionário<input id="user-search" placeholder="Nome ou login"></label><label>Filtrar por loja<select id="store-filter"><option value="">Todas as lojas</option>{% for st in stores %}<option value="{{st.id}}">{{st.name}}</option>{% endfor %}</select></label></div>
 <script>function filterUsers(){const q=document.getElementById('user-search').value.toLowerCase(),s=document.getElementById('store-filter').value;document.querySelectorAll('[data-user]').forEach(c=>c.hidden=!c.dataset.user.toLowerCase().includes(q)||(s!==''&&!c.dataset.stores.split(',').includes(s)))}document.getElementById('user-search').addEventListener('input',filterUsers);document.getElementById('store-filter').addEventListener('change',filterUsers)</script>
 {% for u in users %}<section class="access-card" data-user="{{u.name}}" data-stores="{{access[u.id]|join(',')}}">{% set p=settings_for(u) %}<h3>{{u.name}} — {{'Master' if u.role=='admin' else 'Funcionário'}}</h3><p>Loja principal: {% for st in stores if st.id==u.store_id %}{{st.name}}{% endfor %} · {{access[u.id]|length}} de {{stores|length}} lojas liberadas</p>
 <details><summary>Gerenciar acesso às lojas</summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="permissions"><input type="hidden" name="user" value="{{u.id}}">
 <b>Lojas autorizadas</b><div class="access-options">{% for st in stores %}<label><input type="checkbox" name="allowed" value="{{st.id}}" {% if st.id in access[u.id] %}checked{% endif %} {% if u.role=='admin' %}disabled{% endif %}>{{st.name}} — {{'Liberada' if st.id in access[u.id] else 'Bloqueada'}}</label>{% endfor %}</div>
 {% if u.role=='admin' %}<p>Master: acesso geral e administração.</p>{% else %}<p>Funcionário: pedidos e recursos operacionais conforme as regras atuais do sistema. Administração geral bloqueada. Mantenha pelo menos uma loja selecionada.</p><button>Salvar acessos de {{u.name}}</button>{% endif %}</form></details>
 <p>{{'Desativado' if p and not p.active else 'Ativo'}} · Último acesso: {{p.last_login.strftime('%d/%m/%Y %H:%M UTC') if p and p.last_login else 'Não registrado'}}</p>
 <details><summary>Editar cadastro</summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="account"><input type="hidden" name="user" value="{{u.id}}"><label>Login<input name="name" value="{{u.name}}" required></label><label>Loja principal<select name="store">{% for st in stores %}<option value="{{st.id}}" {% if st.id==u.store_id %}selected{% endif %}>{{st.name}}</option>{% endfor %}</select></label><button>Salvar cadastro</button></form></details>
 {% if u.role!='admin' %}<details><summary>Perfil e permissões</summary><form method="post" onsubmit="return confirm('Salvar permissões deste funcionário?')"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="profile"><input type="hidden" name="user" value="{{u.id}}"><label>Perfil<select name="profile" onchange="const values=JSON.parse(this.selectedOptions[0].dataset.permissions);this.form.querySelectorAll('[name=permissions]').forEach(c=>c.checked=values.includes(c.value))">{% for name,keys in profiles.items() %}<option data-permissions='{{keys|tojson}}' {% if p and p.profile==name %}selected{% endif %}>{{name}}</option>{% endfor %}</select></label><div class="access-options">{% for key,label in permissions.items() %}<label><input type="checkbox" name="permissions" value="{{key}}" {% if not p or p.permissions is none or key in p.permissions %}checked{% endif %}>{{label}}</label>{% endfor %}</div><p>Visualizar pedidos é obrigatório. Valores dentro da OS ainda são visíveis.</p><button>Salvar permissões</button></form></details>
 <form method="post" onsubmit="return confirm('Alterar situação do usuário?')"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="active"><input type="hidden" name="user" value="{{u.id}}"><button>{{'Ativar usuário' if p and not p.active else 'Desativar usuário'}}</button></form>{% endif %}
 <details><summary>Redefinir senha</summary><form method="post" onsubmit="return confirm('Redefinir senha e encerrar sessões anteriores?')"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="password"><input type="hidden" name="user" value="{{u.id}}"><label>Nova senha<input type="password" name="password" minlength="3" required autocomplete="new-password"></label><button>Redefinir senha</button></form></details>
 <details><summary>E-mail de recuperação</summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="recovery_email"><input type="hidden" name="user_id" value="{{u.id}}"><label>E-mail<input type="email" name="email" value="{{emails.get(u.id,'')}}"></label><button>Salvar e-mail</button></form></details></section>{% endfor %}
 <details class="access-card"><summary>Histórico administrativo e acessos</summary><table><tr><th>Data (UTC)</th><th>Usuário</th><th>Ação</th></tr>{% for event in events %}<tr><td>{{event.created.strftime('%d/%m/%Y %H:%M')}}</td><td>{{event.actor}}</td><td>{{event.action}}</td></tr>{% endfor %}</table></details><details class="access-card" id="lojas"><summary>+ Cadastrar loja</summary><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="store"><label>Nome da loja<input name="name" required></label><button>Cadastrar</button></form></details>''',stores=stores,users=users,access=access,emails=emails,settings_for=settings_for,profiles=PROFILES,permissions=PERMISSIONS,events=AdminActivity.query.order_by(AdminActivity.id.desc()).limit(100).all(),messages=get_flashed_messages(with_categories=True))

@app.route('/logomarca',methods=['GET','POST'])
def manage_logos():
 user=me()
 is_admin=user.role=='admin'
 stores=Store.query.order_by(Store.name,Store.id).all() if is_admin else Store.query.filter_by(id=selected_store()).all()
 selected=(request.form.get('target') if request.method=='POST' else request.args.get('target')) or ('geral' if is_admin else str(selected_store()))
 store=next((store for store in stores if str(store.id)==selected),None)
 is_general=selected=='geral' and is_admin
 if not is_general and store is None:abort(403)
 if request.method=='POST':
  upload=request.files.get('logo_file')
  image=upload.read(5000001) if upload else b''
  if image.startswith(bytes.fromhex('89504e470d0a1a0a')):mime='png'
  elif image.startswith(bytes.fromhex('ffd8ff')):mime='jpeg'
  elif image.startswith(b'RIFF') and image[8:12]==b'WEBP':mime='webp'
  else:mime=None
  if not mime or len(image)>5000000:
   flash('Escolha uma imagem PNG, JPG ou WebP de até 5 MB.','error')
  else:
   logo=f'data:image/{mime};base64,'+base64.b64encode(image).decode('ascii')
   if is_general:db.session.merge(GeneralBrand(id=1,logo=logo))
   else:store.logo=logo
   db.session.commit()
   flash('Logomarca salva.','success')
  return redirect('/logomarca?target='+selected,code=303)
 return page('Logomarcas','''{% for category,message in messages %}<p role="{{'alert' if category=='error' else 'status'}}">{{message}}</p>{% endfor %}
 <p>Cada imagem é salva separadamente. Escolha o arquivo e salve apenas no cartão correspondente.</p>
 {% if is_admin %}<section style="border:1px solid #78916e;border-radius:12px;padding:18px;margin:16px 0"><h3>LOGO PÁGINA LOGIN</h3><p>Exclusiva da tela de entrada.</p>{% if login_logo %}<img src="{{login_logo}}" alt="Logo do login" style="max-width:100%;max-height:100px;object-fit:contain">{% else %}<p>Sem logo cadastrada.</p>{% endif %}
 <form method="post" action="/logomarca" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="target" value="geral"><label>Arquivo<input type="file" name="logo_file" accept="image/png,image/jpeg,image/webp" required></label><button>Salvar somente logo do login</button></form></section>{% endif %}
 {% for st in stores %}<section style="border:1px solid #78916e;border-radius:12px;padding:18px;margin:16px 0"><h3>LOGO — {{st.name}}</h3><p>Exclusiva desta loja.</p>{% if st.logo %}<img src="{{st.logo}}" alt="Logo de {{st.name}}" style="max-width:100%;max-height:100px;object-fit:contain">{% else %}<p>Sem logo cadastrada.</p>{% endif %}
 <form method="post" action="/logomarca" enctype="multipart/form-data"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="target" value="{{st.id}}"><label>Arquivo<input type="file" name="logo_file" accept="image/png,image/jpeg,image/webp" required></label><button>Salvar somente logo de {{st.name}}</button></form></section>{% endfor %}''',is_admin=is_admin,stores=stores,login_logo=general_brand()[0],messages=get_flashed_messages(with_categories=True))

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
 today=datetime.now(BUSINESS_TIMEZONE).date()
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
 orders=(order_query().filter(Order.store_id.in_(ids),Order.created>=utc_midnight(start),Order.created<utc_midnight(end)).all() if ids else [])
 def totals(items):
  total=sum((o.total or Decimal(0) for o in items),Decimal(0))
  received=sum((paid(o) for o in items),Decimal(0))
  return {'count':len(items),'total':total,'received':received,'remaining':total-received}
 by_store=[(s.name,totals([o for o in orders if o.store_id==s.id])) for s in chosen]
 by_seller={}
 for o in orders:by_seller.setdefault((o.store_id,o.attendant or 'Não informado'),[]).append(o)
 sellers=[(next((s.name for s in chosen if s.id==sid),'Loja'),name,totals(items)) for (sid,name),items in sorted(by_seller.items())]
 return page('Relatórios por loja','''<div class="no-print"><form method="get" class="grid" style="align-items:end"><label>Período<select name="period"><option value="day" {% if period=='day' %}selected{% endif %}>Hoje</option><option value="week" {% if period=='week' %}selected{% endif %}>Semana</option><option value="month" {% if period=='month' %}selected{% endif %}>Mês</option></select></label><label>Loja<select name="store"><option value="current" {% if selected=='current' %}selected{% endif %}>Loja atual</option>{% if me.role=='admin' %}<option value="all" {% if selected=='all' %}selected{% endif %}>Todas as lojas</option>{% endif %}{% for s in stores %}<option value="{{s.id}}" {% if selected==s.id|string %}selected{% endif %}>{{s.name}}</option>{% endfor %}</select></label><button type="submit">Aplicar filtros</button></form><p><button type="button" onclick="window.print()">Imprimir / Salvar PDF</button></p></div><p><b>{{start.strftime('%d/%m/%Y')}} a {{today.strftime('%d/%m/%Y')}}</b></p><h3>Resumo geral</h3><table><tr><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr><tr><td>{{summary.count}}</td><td>R$ {{summary.total}}</td><td>R$ {{summary.received}}</td><td>R$ {{summary.remaining}}</td></tr></table><h3>Resultado por loja</h3><table><tr><th>Loja</th><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr>{% for name,t in by_store %}<tr><td>{{name}}</td><td>{{t.count}}</td><td>R$ {{t.total}}</td><td>R$ {{t.received}}</td><td>R$ {{t.remaining}}</td></tr>{% endfor %}</table><h3>Por atendente</h3><table><tr><th>Loja</th><th>Atendente</th><th>Pedidos</th><th>Vendido</th><th>Recebido</th><th>Pendente</th></tr>{% for store,name,t in sellers %}<tr><td>{{store}}</td><td>{{name}}</td><td>{{t.count}}</td><td>R$ {{t.total}}</td><td>R$ {{t.received}}</td><td>R$ {{t.remaining}}</td></tr>{% endfor %}</table>''',period=period,selected=selected,stores=available,start=start,today=today,summary=totals(orders),by_store=by_store,sellers=sellers)
