import os
import sqlite3
import hashlib
import hmac
import json
import base64
import time
import urllib.request
from flask import Flask, request, session, redirect, url_for, jsonify, render_template_string, make_response

app = Flask(__name__)
app.secret_key = "vertice-lab-secret"
DB = os.path.join(os.path.dirname(__file__), "instance", "shop.db")
JWT_SECRET = "vertice-jwt-lab-secret"

PAGE = """
<!doctype html><html lang="pt-br"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} | Vértice Shop</title>
<style>
body{font:16px Arial;background:#f4f5f8;color:#182033;margin:0}header{background:#151d35;color:white;padding:18px 5%;display:flex;gap:22px;align-items:center}a{color:#4257d5}header a{color:white}.wrap{max-width:1000px;margin:35px auto;padding:0 18px}.card{background:white;padding:18px;border-radius:12px;margin:12px 0;box-shadow:0 2px 8px #0001}input,button{padding:10px;margin:5px 0}button{background:#4257d5;color:white;border:0;border-radius:6px}code{overflow-wrap:anywhere}
</style><header><b>VÉRTICE SHOP</b><a href="/">Início</a><a href="/search?q=fone">Buscar</a><a href="/login">Entrar</a><a href="/register">Cadastro</a><a href="/admin">Admin</a></header>
<main class="wrap"><h1>{{ title }}</h1>{{ body|safe }}</main></html>
"""

def db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT,password_hash TEXT,email TEXT,role TEXT);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,name TEXT,description TEXT,price REAL,category TEXT);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,user_id INTEGER,total REAL,details TEXT);
    """)
    if c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        c.execute("INSERT INTO users VALUES(1,'admin',?,'admin@verticeshop.test','admin')",(hashlib.sha256(b'LabAdmin2026').hexdigest(),))
        c.execute("INSERT INTO users VALUES(2,'cliente',?,'cliente@verticeshop.test','customer')",(hashlib.sha256(b'cliente123').hexdigest(),))
    if c.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        c.executemany("INSERT INTO products(name,description,price,category) VALUES(?,?,?,?)",[
        ("Fone Aura","Fone bluetooth sem fio",189.90,"eletronicos"),
        ("Mochila Nimbus","Mochila urbana",139.50,"acessorios"),
        ("Teclado Forge","Teclado mecânico RGB",349.00,"eletronicos"),
        ("Garrafa Glacial","Garrafa térmica",59.90,"casa")])
    c.commit()
    return c

def page(title, body):
    return render_template_string(PAGE,title=title,body=body)

def token_for(username, role):
    h=base64.urlsafe_b64encode(json.dumps({"alg":"HS256","typ":"JWT"}).encode()).decode().rstrip("=")
    p=base64.urlsafe_b64encode(json.dumps({"sub":username,"role":role,"iat":int(time.time())}).encode()).decode().rstrip("=")
    sig=base64.urlsafe_b64encode(hmac.new(JWT_SECRET.encode(),f"{h}.{p}".encode(),hashlib.sha256).digest()).decode().rstrip("=")
    return f"{h}.{p}.{sig}"

@app.route("/")
def index():
    c=db(); rows=c.execute("SELECT * FROM products").fetchall(); c.close()
    body="<p>Loja fictícia para testes autorizados de segurança.</p>"
    body+="".join(f'<section class="card"><h3><a href="/product/{r["id"]}">{r["name"]}</a></h3><p>{r["description"]}</p><b>R$ {r["price"]:.2f}</b></section>' for r in rows)
    body+='<p><a href="/api/products">API de produtos</a> · <a href="/docs">Rotas de teste</a></p>'
    return page("Produtos em destaque",body)

@app.route("/docs")
def docs():
    return page("Rotas de teste","<div class='card'><ul><li>/search?q=texto</li><li>/api/products?category=eletronicos</li><li>/profile/1</li><li>/admin</li><li>/api/internal/users</li><li>/admin/preview-image?url=...</li><li>/api/token (POST JSON)</li><li>/api/me (Authorization: Bearer ...)</li></ul></div>")

@app.route("/search")
def search():
    q=request.args.get("q","")
    c=db(); rows=c.execute("SELECT * FROM products WHERE name LIKE ?",(f"%{q}%",)).fetchall(); c.close()
    body=f"<p>Você buscou por: {q}</p>" + "".join(f'<section class="card">{r["name"]} · R$ {r["price"]:.2f}</section>' for r in rows)
    return page("Busca",body)

@app.route("/product/<int:pid>")
def product(pid):
    c=db(); r=c.execute("SELECT * FROM products WHERE id=?",(pid,)).fetchone(); c.close()
    if not r:return page("Não encontrado","Produto inexistente"),404
    return page(r["name"],f'<section class="card"><p>{r["description"]}</p><b>R$ {r["price"]:.2f}</b></section>')

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        u=request.form.get("username",""); p=request.form.get("password",""); email=request.form.get("email","")
        c=db()
        try:c.execute("INSERT INTO users(username,password_hash,email,role) VALUES(?,?,?,'customer')",(u,hashlib.sha256(p.encode()).hexdigest(),email));c.commit()
        except sqlite3.Error:pass
        c.close();return redirect("/login")
    return page("Criar conta",'<form method="post"><input name="username" placeholder="Usuário"><br><input name="email" placeholder="E-mail"><br><input name="password" type="password" placeholder="Senha"><br><button>Cadastrar</button></form>')

@app.route("/login",methods=["GET","POST"])
def login():
    msg=""
    if request.method=="POST":
        u=request.form.get("username",""); p=hashlib.sha256(request.form.get("password","").encode()).hexdigest()
        c=db(); r=c.execute("SELECT * FROM users WHERE username=? AND password_hash=?",(u,p)).fetchone();c.close()
        if r:
            session["uid"]=r["id"];resp=make_response(redirect("/"));resp.set_cookie("ui_role",r["role"]);return resp
        msg="<p>Credenciais inválidas</p>"
    return page("Entrar",msg+'<form method="post"><input name="username" placeholder="Usuário"><br><input name="password" type="password" placeholder="Senha"><br><button>Entrar</button></form>')

@app.route("/profile/<int:uid>")
def profile(uid):
    c=db();r=c.execute("SELECT id,username,email,role FROM users WHERE id=?",(uid,)).fetchone();c.close()
    if not r:return page("Não encontrado","Usuário inexistente"),404
    return page("Perfil",f'<section class="card">ID: {r["id"]}<br>Usuário: {r["username"]}<br>E-mail: {r["email"]}<br>Papel: {r["role"]}</section>')

@app.route("/account/update",methods=["POST"])
def account_update():
    data=request.get_json(silent=True) or request.form.to_dict()
    uid=session.get("uid")
    if not uid:return jsonify({"error":"login required"}),401
    fields=[k for k in data if k in ("email","role")]
    if fields:
        c=db();c.execute("UPDATE users SET "+",".join(k+"=?" for k in fields)+" WHERE id=?",[*[data[k] for k in fields],uid]);c.commit();c.close()
    return jsonify({"status":"ok"})

@app.route("/api/products")
def api_products():
    category=request.args.get("category","")
    c=db()
    query="SELECT id,name,price,category FROM products WHERE 1=1"
    if category:query+=" AND category = '%s'" % category
    try: rows=c.execute(query).fetchall(); result=[dict(x) for x in rows]
    except sqlite3.Error:result=[]
    c.close();return jsonify(result)

@app.route("/api/token",methods=["POST"])
def api_token():
    d=request.get_json(silent=True) or {};u=d.get("username","");p=hashlib.sha256(d.get("password","").encode()).hexdigest()
    c=db();r=c.execute("SELECT * FROM users WHERE username=? AND password_hash=?",(u,p)).fetchone();c.close()
    if not r:return jsonify({"error":"invalid credentials"}),401
    return jsonify({"token":token_for(r["username"],r["role"])})

@app.route("/api/me")
def api_me():
    t=request.headers.get("Authorization","").replace("Bearer ","")
    try:
        h,p,s=t.split("."); payload=json.loads(base64.urlsafe_b64decode(p+"="*(-len(p)%4)))
        if payload.get("role")=="admin" or hmac.compare_digest(base64.urlsafe_b64decode(s+"="*(-len(s)%4)),hmac.new(JWT_SECRET.encode(),f"{h}.{p}".encode(),hashlib.sha256).digest()):
            return jsonify({"username":payload.get("sub"),"role":payload.get("role")})
    except Exception:pass
    return jsonify({"error":"invalid token"}),401

@app.route("/admin")
def admin():
    if request.cookies.get("ui_role")!="admin":return page("Acesso negado","Apenas administradores."),403
    c=db();rows=c.execute("SELECT id,username,email,role FROM users").fetchall();c.close()
    return page("Painel administrativo","<pre>"+jsonify([dict(r) for r in rows]).get_data(as_text=True)+"</pre>")

@app.route("/admin/search")
def admin_search():
    if request.cookies.get("ui_role")!="admin":return page("Acesso negado","Apenas administradores."),403
    term=request.args.get("q","");c=db()
    try:rows=c.execute("SELECT username,email FROM users WHERE username LIKE '%%%s%%'"%term).fetchall();out=[dict(r) for r in rows]
    except sqlite3.Error:out=[]
    c.close();return jsonify(out)

@app.route("/api/internal/users")
def internal_users():
    ip=request.headers.get("X-Forwarded-For",request.remote_addr);flag=request.headers.get("X-Internal-Request","")
    if ip not in ("127.0.0.1","localhost") or flag!="true":return jsonify({"error":"forbidden"}),403
    c=db();rows=c.execute("SELECT id,username,email,password_hash,role FROM users").fetchall();c.close()
    return jsonify([dict(r) for r in rows])

@app.route("/admin/preview-image")
def preview_image():
    if request.cookies.get("ui_role")!="admin":return jsonify({"error":"forbidden"}),403
    target=request.args.get("url","")
    try:
        with urllib.request.urlopen(target,timeout=3) as r:return r.read(100000),200,{"Content-Type":r.headers.get("Content-Type","application/octet-stream")}
    except Exception as e:return jsonify({"error":str(e)}),502

@app.route("/checkout",methods=["GET","POST"])
def checkout():
    if request.method=="POST":
        uid=session.get("uid")
        if not uid:return jsonify({"error":"login required"}),401
        total=request.form.get("total","0");details=request.form.get("items","")
        c=db();c.execute("INSERT INTO orders(user_id,total,details) VALUES(?,?,?)",(uid,total,details));c.commit();c.close()
        return page("Pedido recebido",f"<p>Total informado: R$ {total}</p>")
    return page("Finalizar compra",'<form method="post"><input name="items" placeholder="Itens"><input name="total" placeholder="Total"><button>Enviar pedido</button></form>')

@app.route("/health")
def health():return jsonify({"status":"ok","app":"vertice-shop"})

if __name__=="__main__":
    db().close()
    app.run(host="0.0.0.0",port=int(os.environ.get("PORT",5000)),debug=False)
