import os, io, base64, zipfile, datetime
import sqlite3
from flask import Flask, render_template_string, request, redirect, url_for, send_file, flash
import pandas as pd

# (Opcional OCR)
# from PIL import Image
# import pytesseract

APP_TITLE = "VM Salon – CFO Local"
DB_PATH = "vm_salon_local.db"

app = Flask(__name__)
app.secret_key = "vm-salon-secret"

# -------------------------------
# DB INIT
# -------------------------------
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS clientes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL,
  telefone TEXT,
  email TEXT
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS produtos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL,
  unidade TEXT NOT NULL,      -- g | ml | un
  estoque REAL DEFAULT 0,
  estoque_min REAL DEFAULT 0,
  preco_custo REAL DEFAULT 0,
  preco_venda REAL DEFAULT 0
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS estoque_mov (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER,
  tipo TEXT,                  -- entrada | saida
  qtd REAL,
  motivo TEXT,
  data TEXT DEFAULT (datetime('now')),
  FOREIGN KEY(produto_id) REFERENCES produtos(id)
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS servico_sessao (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cliente_id INTEGER,
  nome_servico TEXT,
  status TEXT DEFAULT 'aberto',  -- aberto | fechado
  criado_em TEXT DEFAULT (datetime('now')),
  fechado_em TEXT,
  FOREIGN KEY(cliente_id) REFERENCES clientes(id)
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS servico_uso_produto (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sessao_id INTEGER,
  produto_id INTEGER,
  qtd REAL,                      -- em g/ml/un
  anotacao TEXT,
  criado_em TEXT DEFAULT (datetime('now')),
  FOREIGN KEY(sessao_id) REFERENCES servico_sessao(id),
  FOREIGN KEY(produto_id) REFERENCES produtos(id)
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS contratos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sessao_id INTEGER,
  texto TEXT,
  assinatura_png BLOB,           -- imagem PNG da assinatura
  assinado_em TEXT,
  FOREIGN KEY(sessao_id) REFERENCES servico_sessao(id)
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS entradas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sessao_id INTEGER,
  descricao TEXT,
  valor REAL,
  forma_pagamento TEXT,          -- pix | dinheiro | debito | credito
  parcelas INTEGER DEFAULT 1,
  taxa_maquininha REAL DEFAULT 0, -- % ex: 3.5
  valor_cobrado REAL,             -- com gross-up se houver
  data TEXT DEFAULT (date('now')),
  FOREIGN KEY(sessao_id) REFERENCES servico_sessao(id)
);
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS saidas (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  descricao TEXT,
  valor REAL,
  categoria TEXT,
  data TEXT DEFAULT (date('now'))
);
""")

conn.commit()

# -------------------------------
# HELPERS
# -------------------------------
def q(sql, params=()):
  cur.execute(sql, params)
  conn.commit()

def fetchall(sql, params=()):
  cur.execute(sql, params)
  return cur.fetchall()

def fetchone(sql, params=()):
  cur.execute(sql, params)
  return cur.fetchone()

def get_totais():
  e = fetchone("SELECT COALESCE(SUM(valor),0) FROM entradas", ())[0]
  s = fetchone("SELECT COALESCE(SUM(valor),0) FROM saidas", ())[0]
  return e, s, e - s

def alerta_financeiro(e, s):
  if e == 0 and s == 0:
    return "Nenhum movimento registrado ainda."
  if s > e:
    return f"⚠ Gastos maiores que receitas. Prejuízo de R$ {s-e:.2f}"
  if e > 0 and (s/e) > 0.7:
    return "⚠ Gastos já consomem >70% do faturamento."
  return "✅ Saúde financeira estável."

def baixa_estoque(produto_id, qtd, motivo):
  q("UPDATE produtos SET estoque = estoque - ? WHERE id = ?", (qtd, produto_id))
  q("INSERT INTO estoque_mov (produto_id, tipo, qtd, motivo) VALUES (?, 'saida', ?, ?)", (produto_id, qtd, motivo))

def entrada_estoque(produto_id, qtd, motivo):
  q("UPDATE produtos SET estoque = estoque + ? WHERE id = ?", (qtd, produto_id))
  q("INSERT INTO estoque_mov (produto_id, tipo, qtd, motivo) VALUES (?, 'entrada', ?, ?)", (produto_id, qtd, motivo))

def gross_up(valor_liquido, taxa_percent):
  # se quiser "limpar" a taxa e cobrar o bruto necessário:
  # bruto = liquido / (1 - taxa)
  taxa = (taxa_percent or 0)/100.0
  if taxa <= 0: 
    return round(valor_liquido, 2)
  return round(valor_liquido / (1.0 - taxa), 2)

# -------------------------------
# LAYOUT
# -------------------------------
BASE = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
<meta charset="UTF-8">
<title>{{title}}</title>
<style>
  body { margin:0; font-family: Inter, Arial; background:#111; color:#eee;}
  .side { width:240px; background:#0c0c0c; position:fixed; top:0; bottom:0; padding:16px; overflow:auto;}
  .side a { display:block; padding:10px 12px; color:#eee; text-decoration:none; border-radius:8px; margin-bottom:8px;}
  .side a:hover { background:#1a1a1a;}
  .content { margin-left:260px; padding:16px 20px; }
  h1,h2,h3 { color:#fbbf24;}
  .card { background:#1a1a1a; padding:14px; border-radius:12px; margin-bottom:14px; }
  input, select, textarea { background:#161616; color:#eee; border:1px solid #222; padding:8px; border-radius:8px; width:100%; margin:6px 0;}
  button { background:#f59e0b; color:#111; border:none; padding:10px 14px; border-radius:10px; cursor:pointer; font-weight:700;}
  button:hover { background:#fbbf24;}
  .grid { display:grid; grid-template-columns: repeat(auto-fit,minmax(240px,1fr)); gap:12px;}
  .muted { color:#bbb; font-size:13px;}
  .danger { color:#f87171;}
  .ok { color:#34d399;}
  ul { padding-left:18px;}
  canvas { background:#fff; border-radius:8px;}
  .flash { background:#1f2937; color:#fef3c7; padding:8px 10px; border-radius:8px; margin-bottom:10px;}
</style>
</head>
<body>
  <div class="side">
    <h2>{{app_title}}</h2>
    <a href="{{url_for('dashboard')}}">🏠 Dashboard</a>
    <a href="{{url_for('clientes')}}">👩‍🦰 Clientes</a>
    <a href="{{url_for('produtos')}}">🧴 Produtos/Estoque</a>
    <a href="{{url_for('nova_sessao')}}">🪄 Nova Sessão</a>
    <a href="{{url_for('financeiro')}}">💰 Financeiro</a>
    <a href="{{url_for('exportar')}}">📄 Exportar</a>
    <a href="{{url_for('backup')}}">🗄️ Backup</a>
    <!-- <a href="{{url_for('ocr')}}">🧾 OCR (opcional)</a> -->
  </div>
  <div class="content">
    {% with msgs = get_flashed_messages() %}
      {% if msgs %}
        {% for m in msgs %}
          <div class="flash">{{m}}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}
    {{body|safe}}
  </div>
</body>
</html>
"""

def page(title, body):
  return render_template_string(BASE, title=title, app_title=APP_TITLE, body=body)

# -------------------------------
# ROUTES
# -------------------------------
@app.route("/")
def dashboard():
  entradas, saidas, saldo = get_totais()
  low = fetchall("SELECT nome, estoque, estoque_min FROM produtos WHERE estoque <= estoque_min AND estoque_min > 0")
  abertos = fetchall("""SELECT s.id, c.nome, s.nome_servico, s.criado_em
                        FROM servico_sessao s
                        LEFT JOIN clientes c ON c.id = s.cliente_id
                        WHERE s.status='aberto'
                        ORDER BY s.id DESC""")
  body = f"""
  <h1>Dashboard</h1>
  <div class="grid">
    <div class="card">💰 Entradas: <b>R$ {entradas:.2f}</b></div>
    <div class="card">📤 Saídas: <b>R$ {saidas:.2f}</b></div>
    <div class="card">📊 Saldo: <b>R$ {saldo:.2f}</b></div>
  </div>
  <div class="card">
    <h3>📦 Estoque baixo</h3>
    {"<ul>" + "".join([f"<li class='danger'>{n} – {e} / mín {m}</li>" for (n,e,m) in low]) + "</ul>" if low else "<div class='ok'>Tudo ok por aqui ✅</div>"}
  </div>
  <div class="card">
    <h3>🪄 Sessões abertas</h3>
    {"<ul>" + "".join([f"<li>#{i} – {cli or 'Sem cliente'} – {srv} – {dt} – <a href='{url_for('sessao', sessao_id=i)}'>entrar</a></li>" for (i,cli,srv,dt) in abertos]) + "</ul>" if abertos else "<div class='muted'>Nenhuma sessão aberta.</div>"}
  </div>
  """
  return page("Dashboard", body)

# --------- Clientes ---------
@app.route("/clientes", methods=["GET","POST"])
def clientes():
  if request.method == "POST":
    q("INSERT INTO clientes (nome, telefone, email) VALUES (?,?,?)",
      (request.form["nome"], request.form.get("telefone",""), request.form.get("email","")))
    flash("Cliente cadastrado.")
    return redirect(url_for("clientes"))
  rows = fetchall("SELECT id, nome, telefone, email FROM clientes ORDER BY id DESC")
  body = """
  <h1>Clientes</h1>
  <div class="card">
    <form method="post">
      <label>Nome</label><input name="nome" required>
      <label>Telefone</label><input name="telefone">
      <label>Email</label><input name="email">
      <button>Cadastrar</button>
    </form>
  </div>
  <div class="card"><h3>Lista</h3><ul>
  """ + "".join([f"<li>#{i} – {n} – {t or '-'} – {e or '-'} </li>" for (i,n,t,e) in rows]) + "</ul></div>"
  return page("Clientes", body)

# --------- Produtos / Estoque ---------
@app.route("/produtos", methods=["GET","POST"])
def produtos():
  if request.method == "POST":
    q("""INSERT INTO produtos (nome, unidade, estoque, estoque_min, preco_custo, preco_venda)
         VALUES (?,?,?,?,?,?)""",
      (request.form["nome"], request.form["unidade"], float(request.form.get("estoque",0) or 0),
       float(request.form.get("estoque_min",0) or 0), float(request.form.get("preco_custo",0) or 0),
       float(request.form.get("preco_venda",0) or 0)))
    flash("Produto cadastrado/atualizado.")
    return redirect(url_for("produtos"))

  rows = fetchall("SELECT id, nome, unidade, estoque, estoque_min, preco_custo, preco_venda FROM produtos ORDER BY id DESC")
  body = """
  <h1>Produtos & Estoque</h1>
  <div class="card">
    <form method="post">
      <label>Nome</label><input name="nome" required>
      <label>Unidade (g/ml/un)</label><input name="unidade" placeholder="g/ml/un" required>
      <label>Estoque atual</label><input name="estoque" type="number" step="0.01">
      <label>Estoque mínimo</label><input name="estoque_min" type="number" step="0.01">
      <label>Preço custo</label><input name="preco_custo" type="number" step="0.01">
      <label>Preço venda</label><input name="preco_venda" type="number" step="0.01">
      <button>Salvar</button>
    </form>
  </div>
  <div class="card"><h3>Lista</h3><ul>
  """ + "".join([f"<li>#{i} – {n} ({u}) – Estoque: {e} (mín {m}) – Custo: R$ {pc:.2f} – Venda: R$ {pv:.2f}</li>" 
                 for (i,n,u,e,m,pc,pv) in rows]) + "</ul></div>"
  return page("Produtos", body)

# --------- Nova Sessão ---------
@app.route("/servico/novo", methods=["GET","POST"])
def nova_sessao():
  if request.method == "POST":
    q("INSERT INTO servico_sessao (cliente_id, nome_servico) VALUES (?,?)",
      (request.form.get("cliente_id") or None, request.form["nome_servico"]))
    sid = fetchone("SELECT last_insert_rowid()", ())[0]
    flash(f"Sessão #{sid} aberta.")
    return redirect(url_for("sessao", sessao_id=sid))
  clientes = fetchall("SELECT id, nome FROM clientes ORDER BY nome")
  body = """
  <h1>Nova Sessão</h1>
  <div class="card">
    <form method="post">
      <label>Cliente</label>
      <select name="cliente_id">
        <option value="">(sem)</option>
        """ + "".join([f"<option value='{i}'>{n}</option>" for (i,n) in clientes]) + """
      </select>
      <label>Nome do serviço</label><input name="nome_servico" required>
      <button>Abrir Sessão</button>
    </form>
  </div>
  """
  return page("Nova Sessão", body)

@app.route("/servico/<int:sessao_id>")
def sessao(sessao_id):
  s = fetchone("""SELECT s.id, c.nome, s.nome_servico, s.status, s.criado_em
                  FROM servico_sessao s LEFT JOIN clientes c ON c.id=s.cliente_id
                  WHERE s.id=?""", (sessao_id,))
  if not s: 
    return page("Sessão", "<div class='card'>Sessão não encontrada.</div>")
  usos = fetchall("""SELECT u.id, p.nome, u.qtd, p.unidade, u.anotacao, u.criado_em
                     FROM servico_uso_produto u
                     JOIN produtos p ON p.id = u.produto_id
                     WHERE u.sessao_id=? ORDER BY u.id DESC""", (sessao_id,))
  contratos = fetchall("SELECT id, assinado_em FROM contratos WHERE sessao_id=?", (sessao_id,))
  entradas = fetchall("""SELECT id, descricao, valor, forma_pagamento, parcelas, taxa_maquininha, valor_cobrado, data
                         FROM entradas WHERE sessao_id=? ORDER BY id DESC""", (sessao_id,))
  produtos = fetchall("SELECT id, nome, unidade, estoque FROM produtos ORDER BY nome")
  body = f"""
  <h1>Sessão #{s[0]} – {s[2]} – <span class='muted'>{s[1] or '(sem cliente)'}</span></h1>
  <div class="grid">
    <div class="card">
      <h3>Adicionar uso de produto</h3>
      <form method="post" action="{url_for('adicionar_uso', sessao_id=sessao_id)}">
        <label>Produto</label>
        <select name="produto_id" required>
          { "".join([f"<option value='{i}'>#{i} – {n} (Est: {e}) [{u}]</option>" for (i,n,u,e) in produtos]) }
        </select>
        <label>Quantidade (g/ml/un)</label><input name="qtd" type="number" step="0.01" required>
        <label>Anotação</label><input name="anotacao">
        <button>Lançar</button>
      </form>
    </div>

    <div class="card">
      <h3>Contrato & Assinatura</h3>
      <a href="{url_for('contrato', sessao_id=sessao_id)}"><button>Assinar/Ver Contrato</button></a>
      {"<ul>" + "".join([f"<li>Contrato #{cid} – assinado em {dt}</li>" for (cid,dt) in contratos]) + "</ul>" if contratos else "<div class='muted'>Sem contrato.</div>"}
    </div>

    <div class="card">
      <h3>Pagamento</h3>
      <form method="post" action="{url_for('pagamento', sessao_id=sessao_id)}">
        <label>Descrição</label><input name="descricao" placeholder="Serviço X">
        <label>Valor líquido desejado (R$)</label><input name="valor" type="number" step="0.01" required>
        <label>Forma de pagamento</label>
        <select name="forma">
          <option>pix</option><option>dinheiro</option>
          <option>debito</option><option>credito</option>
        </select>
        <label>Parcelas</label><input name="parcelas" type="number" min="1" value="1">
        <label>Taxa maquininha (%)</label><input name="taxa" type="number" step="0.01" value="0">
        <button>Receber</button>
      </form>
      {"<ul>" + "".join([f"<li>#{i} – {d} – R$ {v:.2f} ({f}/{p}x) – taxa {t:.2f}% → cobrado R$ {c:.2f} em {dt}</li>" 
                         for (i,d,v,f,p,t,c,dt) in entradas]) + "</ul>" if entradas else "<div class='muted'>Sem recebimentos.</div>"}
    </div>
  </div>

  <div class="card">
    <h3>Uso de produtos</h3>
    { "<ul>" + "".join([f"<li>#{i} – {n}: {qtd} {u} – {an or ''} – {dt}</li>" for (i,n,qtd,u,an,dt) in usos]) + "</ul>" if usos else "<div class='muted'>Nada lançado ainda.</div>" }
  </div>
  """
  return page("Sessão", body)

@app.route("/servico/<int:sessao_id>/uso", methods=["POST"])
def adicionar_uso(sessao_id):
  produto_id = int(request.form["produto_id"])
  qtd = float(request.form["qtd"])
  anot = request.form.get("anotacao","")
  # Lança uso, baixa estoque
  q("INSERT INTO servico_uso_produto (sessao_id, produto_id, qtd, anotacao) VALUES (?,?,?,?)",
    (sessao_id, produto_id, qtd, anot))
  baixa_estoque(produto_id, qtd, f"Uso sessão #{sessao_id}")
  flash("Uso de produto lançado e estoque atualizado.")
  return redirect(url_for("sessao", sessao_id=sessao_id))

# --------- Contrato com assinatura ---------
@app.route("/servico/<int:sessao_id>/contrato", methods=["GET","POST"])
def contrato(sessao_id):
  if request.method == "POST":
    texto = request.form["texto"]
    data_url = request.form["assinatura_dataurl"]
    # data:image/png;base64,xxxx
    if "," in data_url:
      b64 = data_url.split(",")[1]
      assinatura = base64.b64decode(b64)
    else:
      assinatura = None
    q("INSERT INTO contratos (sessao_id, texto, assinatura_png, assinado_em) VALUES (?,?,?,datetime('now'))",
      (sessao_id, texto, assinatura))
    flash("Contrato assinado.")
    return redirect(url_for("sessao", sessao_id=sessao_id))

  default_texto = """CONTRATO DE PRESTAÇÃO DE SERVIÇOS – VM SALON
Declaro estar ciente dos procedimentos, produtos utilizados e eventuais recomendações posteriores.
Assino digitalmente para ciência e concordância.
"""
  body = f"""
  <h1>Contrato – Sessão #{sessao_id}</h1>
  <div class="card">
    <form method="post">
      <label>Texto do contrato</label>
      <textarea name="texto" rows="8">{default_texto}</textarea>
      <div class="muted">Assinatura do(a) cliente: desenhe abaixo</div>
      <canvas id="pad" width="500" height="180"></canvas>
      <input type="hidden" name="assinatura_dataurl" id="assinatura_dataurl">
      <div style="margin-top:8px;">
        <button type="button" onclick="limpar()">Limpar</button>
        <button onclick="enviar()">Salvar contrato</button>
      </div>
    </form>
  </div>
  <script>
  const canvas = document.getElementById('pad');
  const ctx = canvas.getContext('2d');
  let desenhando = false;

  canvas.addEventListener('mousedown', e => {{ desenhando=true; ctx.beginPath(); ctx.moveTo(e.offsetX, e.offsetY); }});
  canvas.addEventListener('mousemove', e => {{
    if(!desenhando) return;
    ctx.lineTo(e.offsetX, e.offsetY);
    ctx.stroke();
  }});
  window.addEventListener('mouseup', ()=> desenhando=false);

  function limpar(){{
    ctx.clearRect(0,0,canvas.width,canvas.height);
  }}
  function enviar(){{
    const dataURL = canvas.toDataURL('image/png');
    document.getElementById('assinatura_dataurl').value = dataURL;
  }}
  </script>
  """
  return page("Contrato", body)

# --------- Pagamento com gross-up ---------
@app.route("/servico/<int:sessao_id>/pagamento", methods=["POST"])
def pagamento(sessao_id):
  desc = request.form.get("descricao","")
  valor = float(request.form["valor"])
  forma = request.form["forma"]
  parcelas = int(request.form.get("parcelas",1))
  taxa = float(request.form.get("taxa",0))
  valor_cobrado = gross_up(valor, taxa) if forma in ("debito","credito") and taxa>0 else valor
  q("""INSERT INTO entradas (sessao_id, descricao, valor, forma_pagamento, parcelas, taxa_maquininha, valor_cobrado)
       VALUES (?,?,?,?,?,?,?)""",
    (sessao_id, desc, valor, forma, parcelas, taxa, valor_cobrado))
  flash(f"Pagamento registrado. Valor cobrado ao cliente: R$ {valor_cobrado:.2f}")
  return redirect(url_for("sessao", sessao_id=sessao_id))

# --------- Financeiro: entradas/saídas ---------
@app.route("/financeiro", methods=["GET","POST"])
def financeiro():
  if request.method == "POST":
    # cadastrar saída (despesa)
    q("INSERT INTO saidas (descricao, valor, categoria) VALUES (?,?,?)",
      (request.form["descricao"], float(request.form["valor"]), request.form.get("categoria","Geral")))
    flash("Saída registrada.")
    return redirect(url_for("financeiro"))

  e, s, saldo = get_totais()
  ent = fetchall("SELECT id, descricao, valor, forma_pagamento, data FROM entradas ORDER BY id DESC LIMIT 50")
  sai = fetchall("SELECT id, descricao, valor, categoria, data FROM saidas ORDER BY id DESC LIMIT 50")
  body = f"""
  <h1>Financeiro</h1>
  <div class="grid">
    <div class="card">Entradas: R$ {e:.2f}</div>
    <div class="card">Saídas: R$ {s:.2f}</div>
    <div class="card">Saldo: R$ {saldo:.2f}</div>
  </div>

  <div class="grid">
    <div class="card">
      <h3>Nova Saída</h3>
      <form method="post">
        <label>Descrição</label><input name="descricao" required>
        <label>Valor</label><input name="valor" type="number" step="0.01" required>
        <label>Categoria</label><input name="categoria" placeholder="Insumos/Aluguel/...">
        <button>Salvar</button>
      </form>
    </div>
    <div class="card">
      <h3>Últimas Entradas</h3>
      {"<ul>" + "".join([f"<li>#{i} – {d} – R$ {v:.2f} ({f}) em {dt}</li>" for (i,d,v,f,dt) in ent]) + "</ul>" if ent else "<div class='muted'>Sem entradas.</div>"}
    </div>
    <div class="card">
      <h3>Últimas Saídas</h3>
      {"<ul>" + "".join([f"<li>#{i} – {d} – R$ {v:.2f} ({c}) em {dt}</li>" for (i,d,v,c,dt) in sai]) + "</ul>" if sai else "<div class='muted'>Sem saídas.</div>"}
    </div>
  </div>
  """
  return page("Financeiro", body)

# --------- Exportar/Backup ---------
@app.route("/exportar")
def exportar():
  df1 = pd.read_sql_query("SELECT * FROM entradas", conn)
  df2 = pd.read_sql_query("SELECT * FROM saidas", conn)
  df3 = pd.read_sql_query("SELECT * FROM produtos", conn)
  out = "relatorio_vm_salon.xlsx"
  with pd.ExcelWriter(out) as w:
    df1.to_excel(w, "Entradas", index=False)
    df2.to_excel(w, "Saidas", index=False)
    df3.to_excel(w, "Produtos", index=False)
  return page("Exportar", "<div class='card'>Arquivo gerado: <b>relatorio_vm_salon.xlsx</b></div>")

@app.route("/backup")
def backup():
  # gera CSVs e zipa
  tables = ["clientes","produtos","estoque_mov","servico_sessao","servico_uso_produto","contratos","entradas","saidas"]
  mem = io.BytesIO()
  with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
    for t in tables:
      df = pd.read_sql_query(f"SELECT * FROM {t}", conn)
      csv_bytes = df.to_csv(index=False).encode("utf-8")
      z.writestr(f"{t}.csv", csv_bytes)
  mem.seek(0)
  fname = f"backup_vm_salon_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
  return send_file(mem, as_attachment=True, download_name=fname)

# --------- OCR (opcional) ----------
# @app.route("/ocr", methods=["GET","POST"])
# def ocr():
#   txt = ""
#   if request.method == "POST" and "nota" in request.files:
#     img = Image.open(request.files["nota"].stream)
#     txt = pytesseract.image_to_string(img, lang="por")
#     # você pode parsear txt e já sugerir despesa...
#   body = f"""
#   <h1>OCR Nota Fiscal (Opcional)</h1>
#   <div class="card">
#     <form method="post" enctype="multipart/form-data">
#       <input type="file" name="nota" accept="image/*" required>
#       <button>Extrair</button>
#     </form>
#   </div>
#   <div class="card"><pre>{txt or 'Faça upload para testar.'}</pre></div>
#   """
#   return page("OCR", body)

# -------------------------------
if __name__ == "__main__":
  app.run(debug=True)
