"""DSTAK Financeiro. Este aplicativo se conecta apenas ao banco de teste."""
import hmac
import os
import secrets
import sqlite3
from flask import Flask, abort, jsonify, redirect, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash
from finance import bp, account, db_open, failure, identity, Problem, throttle

app=Flask(__name__)
app.secret_key=os.environ.get('DSTAK_SESSION_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_NAME='dstak_fin_test',SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=os.environ.get('DSTAK_INSECURE_LOCAL')!='1',
                  SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=7_000_000)
STORES={'1':'DSTAK Magazine','2':'Exclusive','3':'Loja 3'}
USERS={}
for name,role,stores in [('teste','Master',('1','2','3')),('caixa1','Atendente',('1',)),('caixa2','Atendente',('2',)),('caixa3','Atendente',('3',))]:
    password=os.environ.get(f'DSTAK_BOOTSTRAP_{name.upper()}')
    if password: USERS[name]={'hash':generate_password_hash(password),'role':role,'stores':stores}

app.register_blueprint(bp)

def cashdb():
    db=sqlite3.connect(os.environ.get('CASH_DB','/tmp/dstak-financeiro-test.sqlite'),timeout=10)
    db.row_factory=sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cash (id INTEGER PRIMARY KEY, store TEXT NOT NULL, operator TEXT NOT NULL, started TEXT NOT NULL, ended TEXT, initial INTEGER NOT NULL, counted INTEGER, acknowledged INTEGER DEFAULT 0);
    CREATE UNIQUE INDEX IF NOT EXISTS one_open ON cash(store,operator) WHERE ended IS NULL;
    CREATE TABLE IF NOT EXISTS movements (id INTEGER PRIMARY KEY, cash_id INTEGER NOT NULL, kind TEXT NOT NULL, method TEXT NOT NULL, amount INTEGER NOT NULL, note TEXT NOT NULL, customer TEXT, order_ref TEXT, created TEXT NOT NULL,destination INTEGER);
    CREATE TABLE IF NOT EXISTS products (id INTEGER PRIMARY KEY, store TEXT, name TEXT, minimum INTEGER, price INTEGER);
    CREATE TABLE IF NOT EXISTS quotes (id INTEGER PRIMARY KEY, store TEXT, operator TEXT, customer TEXT, product TEXT, quantity INTEGER, unit INTEGER, discount INTEGER, total INTEGER, created TEXT, validity INTEGER);
    CREATE TABLE IF NOT EXISTS accounts (id INTEGER PRIMARY KEY, store TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL, linked INTEGER, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS customer_credit (id INTEGER PRIMARY KEY, customer TEXT NOT NULL, store TEXT NOT NULL, operator TEXT NOT NULL, amount INTEGER NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL);
    """)
    if 'destination' not in [r[1] for r in db.execute('PRAGMA table_info(movements)')]:
        try: db.execute('ALTER TABLE movements ADD COLUMN destination INTEGER')
        except sqlite3.OperationalError:
            if 'destination' not in [r[1] for r in db.execute('PRAGMA table_info(movements)')]: raise
    return db

@app.before_request
def verify_request():
    if request.method=='POST':
        token=request.headers.get('X-CSRF-Token') or (request.form.get('csrf','') if not request.is_json else '')
        expected=session.get('csrf','')
        if not token or not expected or not hmac.compare_digest(token,expected):
            if request.path.startswith('/api/'): return jsonify(error='Sessão inválida. Atualize a página e entre novamente.'),403
            abort(403)

@app.after_request
def headers(res):
    res.headers['Cache-Control']='no-store'
    res.headers['X-Content-Type-Options']='nosniff'
    res.headers['Referrer-Policy']='no-referrer'
    res.headers['X-Frame-Options']='DENY'
    res.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    res.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
    if app.config['SESSION_COOKIE_SECURE']: res.headers['Strict-Transport-Security']='max-age=31536000'
    return res

@app.context_processor
def globals_for_templates():
    return {'stores':STORES,'csrf':session.get('csrf','')}

@app.template_filter('brl')
def brl(cents):
    if cents is None: return '—'
    whole=f'{abs(cents)//100:,}'.replace(',','.')
    return ('−' if cents<0 else '')+f'R$ {whole},{abs(cents)%100:02}'

@app.template_filter('when')
def when(v):
    from datetime import datetime
    from finance import BR
    if not v: return '—'
    try:
        if len(v)==10: return datetime.fromisoformat(v).strftime('%d/%m/%Y')
        return datetime.fromisoformat(v).astimezone(BR).strftime('%d/%m/%Y %H:%M')
    except ValueError: return v

@app.get('/')
def home():
    if 'csrf' not in session: session['csrf']=secrets.token_urlsafe(32)
    if not session.get('user'): return render_template('login.html')
    db=db_open()
    try:
        store,name,u=identity(db)
        return render_template('workspace.html',store=store,name=name,role=u['role'],allowed=u['stores'])
    except Problem:
        session.clear()
        return redirect('/')
    finally: db.close()

@app.post('/entrar')
def entrar():
    name=request.form.get('user','')[:64].strip().lower()
    password=request.form.get('password','')[:128]
    store=request.form.get('store','')
    db=db_open()
    try:
        key='login:'+request.remote_addr if request.remote_addr else 'login:unknown'
        user_key='login-user:'+name
        db.execute('BEGIN IMMEDIATE')
        throttle(db,key,20)
        throttle(db,user_key,8)
        u=account(db,name)
        fallback=next(iter(USERS.values()),{}).get('hash') or generate_password_hash('invalid-account-fallback')
        matches=check_password_hash(u['password'] if u else fallback,password)
        if not u or store not in u['stores'] or not matches:
            failure(db,user_key)
            failure(db,key)
            return render_template('login.html',error='Confira a loja, o usuário e a senha.'),401
        db.execute('DELETE FROM f_limits WHERE key IN (?,?)',(user_key,key))
        db.commit()
        session.clear()
        session.update(user=name,store=store,csrf=secrets.token_urlsafe(32))
        return redirect('/')
    except Problem as e: return render_template('login.html',error=e.message),e.status
    finally: db.close()

@app.post('/trocar-loja')
def switch():
    db=db_open()
    try:
        _,_,u=identity(db)
        store=request.form.get('store')
        if store not in u['stores']: abort(403)
        session.update(store=store,csrf=secrets.token_urlsafe(32))
        return redirect('/')
    except Problem: return redirect('/')
    finally: db.close()

@app.post('/sair')
def sair():
    session.clear()
    return redirect('/')

@app.get('/saude')
def health():
    db=db_open()
    try: db.execute('SELECT 1').fetchone()
    finally: db.close()
    return {'status':'ok','ambiente':'financeiro-dstak-teste','version':'2.1.0','operacional':False,'persistencia':'disco-configurado' if os.environ.get('CASH_DB') else 'temporaria'}
