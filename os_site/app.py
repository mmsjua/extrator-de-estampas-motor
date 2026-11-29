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
class Order(db.Model):
 id=db.Column(db.Integer,primary_key=True);store_id=db.Column(db.Integer);attendant=db.Column(db.String(100));client=db.Column(db.String(100));phone=db.Column(db.String(30));created=db.Column(db.DateTime,default=datetime.utcnow);delivery=db.Column(db.String(20));product=db.Column(db.String(40));collar=db.Column(db.String(40));sleeve=db.Column(db.String(30));sizes=db.Column(db.Text);notes=db.Column(db.Text);art=db.Column(db.Text);total=db.Column(db.Numeric(12,2));method=db.Column(db.String(30))
class Payment(db.Model):
 id=db.Column(db.Integer,primary_key=True);order_id=db.Column(db.Integer);amount=db.Column(db.Numeric(12,2));created=db.Column(db.DateTime,default=datetime.utcnow)
with app.app_context():db.create_all()
def me():return db.session.get(User,session.get('uid')) if session.get('uid') else None
def access(o):return me() and (me().role=='admin' or o.store_id==me().store_id)
def paid(o):return sum((x.amount for x in Payment.query.filter_by(order_id=o.id)),Decimal(0))
def pct(o):return round(100*float(paid(o)/o.total)) if o.total else 0
@app.before_request
def protect():
 import secrets
 if 'csrf' not in session:session['csrf']=secrets.token_hex(20)
 if request.method=='POST' and request.form.get('csrf')!=session['csrf']:abort(403)
 if request.endpoint not in ('setup','login','health') and not me():return redirect('/login')
def page(title,body,**ctx):
 html='''<!doctype html><html lang="pt-br"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{{title}}</title><style>body{font:15px Arial;margin:0;background:#f2f5fa;color:#20314b}header{background:#203e68;color:white;padding:18px}nav a{color:white;margin-right:18px}main{max-width:900px;margin:20px auto;background:white;padding:22px;border-radius:10px}input,textarea,select{padding:10px;border:1px solid #aab9c9;border-radius:5px;max-width:100%;box-sizing:border-box}label{display:block;margin:10px 0}button{padding:10px 20px;background:#145bb2;color:white;border:0;border-radius:5px;cursor:pointer}.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px} .art{height:340px;border:2px dashed #9caac0;display:flex;justify-content:center;align-items:center;overflow:hidden}.art img{max-width:100%;max-height:100%;object-fit:contain}table{width:100%;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}@media(max-width:650px){.grid{grid-template-columns:1fr}}@media print{header,.no-print{display:none}main{margin:0;padding:0;max-width:none;border:0}h2{margin:2mm 0;font-size:16px}p{margin:2mm 0;font-size:11px}.art{height:105mm;break-inside:avoid} .art img{max-width:100%;max-height:100%;object-fit:contain}@page{size:A4 portrait;margin:9mm}}</style><header><b>Sistema OS — Lojas e Fábrica</b>{% if me %}<nav><a href="/">Pedidos</a><a href="/new">Nova OS</a><a href="/search">Pesquisar</a><a href="/finance">Balanço</a>{% if me.role=='admin' %}<a href="/admin">Administração</a>{% endif %}<a href="/logout">Sair</a></nav>{% endif %}</header><main><h2>{{title}}</h2>'''+body+'</main></html>'
 return render_template_string(html,title=title,me=me(),csrf=session['csrf'],**ctx)
@app.route('/health')
def health():return {'ok':True}
@app.route('/setup',methods=['GET','POST'])
def setup():
 if User.query.first():abort(404)
 if request.method=='POST':
  if len(request.form.get('password',''))<10:return 'Senha mínima de 10 caracteres',400
  s=Store(name=request.form['store']);db.session.add(s);db.session.flush();db.session.add(User(name=request.form['name'],password=generate_password_hash(request.form['password']),store_id=s.id,role='admin'));db.session.commit();return redirect('/login')
 return page('Configurar primeira loja','''<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Loja<input name="store" required></label><label>Usuário administrador<input name="name" required></label><label>Senha (mínimo 10 caracteres)<input name="password" type="password" minlength="10" required></label><button>Criar</button></form>''')
@app.route('/login',methods=['GET','POST'])
def login():
 if not User.query.first():return redirect('/setup')
 if request.method=='POST':
  u=User.query.filter_by(name=request.form.get('name')).first()
  if u and check_password_hash(u.password,request.form.get('password','')):session.clear();session['uid']=u.id;return redirect('/')
 return page('Entrar','''<form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><label>Usuário<input name="name"></label><label>Senha<input type="password" name="password"></label><button>Entrar</button></form>''')
@app.route('/logout')
def logout():session.clear();return redirect('/login')
@app.route('/')
def home():
 orders=[o for o in Order.query.order_by(Order.id.desc()).limit(100).all() if access(o)]
 return page('Pedidos','''<p><a href="/new">+ Abrir pedido</a></p><table><tr><th>OS</th><th>Cliente</th><th>Pagamento</th></tr>{% for o in orders %}<tr><td><a href="/os/{{o.id}}">{{'%06d'|format(o.id)}}</a></td><td>{{o.client}}</td><td>{{pct(o)}}% pago</td></tr>{% endfor %}</table>''',orders=orders,pct=pct)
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
  o=Order(store_id=me().store_id);db.session.add(o);save(o);db.session.commit();return redirect('/os/'+str(o.id))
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
 return page('OS %06d'%id,'''{% if s.logo %}<img src="{{s.logo}}" style="max-height:55px">{% endif %}<p><b>Loja:</b> {{s.name}} | <b>Atendente:</b> {{o.attendant}}</p><p><b>Cliente:</b> {{o.client}} | <b>WhatsApp:</b> {{o.phone}} | <b>Entrega:</b> {{o.delivery}}</p><p><b>Produto:</b> {{o.product}} | <b>Gola:</b> {{o.collar}} | <b>Manga:</b> {{o.sleeve}}</p><p><b>Tamanhos:</b> {{o.sizes}}</p><div class="art">{% if o.art %}<img src="{{o.art}}">{% endif %}</div><p>{{o.notes}}</p><p><b>Pagamento:</b> {{pct(o)}}% pago — {{100-pct(o)}}% restante | {{o.method}}</p><div class="no-print"><button onclick="window.print()">Imprimir / PDF</button> <a href="/os/{{o.id}}/edit">Editar</a><p><b>Interno:</b> R$ {{o.total}} total | R$ {{paid(o)}} recebido | R$ {{o.total-paid(o)}} restante</p><form method="post" action="/os/{{o.id}}/pay"><input type="hidden" name="csrf" value="{{csrf}}"><input name="amount" type="number" min=".01" step=".01" placeholder="Novo pagamento"><button>Registrar</button></form></div>''',o=o,s=s,pct=pct,paid=paid)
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
  orders=[o for o in Order.query.order_by(Order.id.desc()).limit(2000).all() if access(o) and (q.lower() in (o.client or '').lower() or q in str(o.id).zfill(6) or (any(c.isdigit() for c in q) and re.sub(r'\D','',q) in re.sub(r'\D','',o.phone or '')))][:100]
 return page('Pesquisar OS','''<form><input name="q" value="{{q}}" placeholder="Cliente, WhatsApp ou OS"><button>Pesquisar</button></form>{% for o in orders %}<p><a href="/os/{{o.id}}">OS {{'%06d'|format(o.id)}} — {{o.client}} — {{o.phone}}</a></p>{% endfor %}''',q=q,orders=orders)
@app.route('/finance')
def finance():
 stores=Store.query.all() if me().role=='admin' else [db.session.get(Store,me().store_id)]
 rows=[]
 for s in stores:
  oo=Order.query.filter_by(store_id=s.id).all();rows.append((s.name,sum((o.total for o in oo),Decimal(0)),sum((paid(o) for o in oo),Decimal(0))))
 return page('Balanço','''<table><tr><th>Loja</th><th>Total</th><th>Recebido</th><th>Restante</th></tr>{% for n,t,p in rows %}<tr><td>{{n}}</td><td>R$ {{t}}</td><td>R$ {{p}}</td><td>R$ {{t-p}}</td></tr>{% endfor %}</table>''',rows=rows)
@app.route('/admin',methods=['GET','POST'])
def admin():
 if me().role!='admin':abort(403)
 if request.method=='POST':
  f=request.form
  if f.get('kind')=='store':db.session.add(Store(name=f['name']))
  elif f.get('kind')=='user':
   if len(f.get('password',''))<10:abort(400)
   db.session.add(User(name=f['name'],password=generate_password_hash(f['password']),store_id=int(f['store'])))
  elif f.get('kind')=='logo':
   s=db.get_or_404(Store,int(f['store']))
   if f.get('logo','').startswith('data:image/') and len(f['logo'])<2000000:s.logo=f['logo']
  db.session.commit();return redirect('/admin')
 return page('Administração','''<h3>Cadastrar loja</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="store"><input name="name" placeholder="Nome da loja"><button>Cadastrar</button></form><h3>Login de filial</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="user"><input name="name" placeholder="Login"><input name="password" type="password" placeholder="Senha 10+ caracteres"><select name="store">{% for s in stores %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><button>Criar</button></form><h3>Logomarca</h3><form method="post"><input type="hidden" name="csrf" value="{{csrf}}"><input type="hidden" name="kind" value="logo"><select name="store">{% for s in stores %}<option value="{{s.id}}">{{s.name}}</option>{% endfor %}</select><input type="file" id="file" accept="image/*"><input type="hidden" id="logo" name="logo"><button>Salvar</button></form><script>document.getElementById('file').onchange=e=>{let r=new FileReader;r.onload=()=>document.getElementById('logo').value=r.result;r.readAsDataURL(e.target.files[0])}</script>''',stores=Store.query.all())
