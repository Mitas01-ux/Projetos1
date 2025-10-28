import sqlite3
import pandas as pd
from flask import Flask, render_template_string, request, redirect
import webbrowser
import plotly.graph_objects as go
from io import BytesIO
import base64
from sklearn.linear_model import LinearRegression
import numpy as np

app = Flask(__name__)

# --- Banco de Dados ---
conn = sqlite3.connect("vm_salon_v4.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute('''CREATE TABLE IF NOT EXISTS entradas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    descricao TEXT,
                    valor REAL,
                    forma_pagamento TEXT,
                    data TEXT DEFAULT (DATE('now')))''')

cursor.execute('''CREATE TABLE IF NOT EXISTS saidas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    descricao TEXT,
                    valor REAL,
                    categoria TEXT,
                    data TEXT DEFAULT (DATE('now')))''')
conn.commit()

# --- Layout Escuro ---
BASE_TEMPLATE = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <title>VM Salon Manager v4 CFO</title>
    <style>
        body { margin:0; font-family: Arial, sans-serif; background-color:#1e1e1e; color:white;}
        .sidebar { width: 220px; background-color: #111; position: fixed; height: 100%; padding-top:20px;}
        .sidebar a { display:block; padding:12px; color:white; text-decoration:none; }
        .sidebar a:hover { background-color: #575757; }
        .content { margin-left:220px; padding:20px;}
        .card { background-color:#2e2e2e; padding:20px; margin-bottom:20px; border-radius:5px;}
        input, select {padding:5px; margin:5px;}
        button {padding:6px 12px; background-color:#f39c12; color:white; border:none; border-radius:3px; cursor:pointer;}
        button:hover {background-color:#e67e22;}
        h1,h2,h3 { color: #f39c12; }
    </style>
</head>
<body>
    <div class="sidebar">
        <h2 style="text-align:center;">VM Salon</h2>
        <a href="/">🏠 Dashboard</a>
        <a href="/entradas">💰 Entradas</a>
        <a href="/saidas">📤 Saídas</a>
        <a href="/graficos">📊 Gráficos</a>
        <a href="/previsao">🤖 Previsão IA</a>
        <a href="/exportar">📄 Exportar Excel</a>
    </div>
    <div class="content">
        {{ conteudo|safe }}
    </div>
</body>
</html>
"""

# --- Funções Auxiliares ---
def get_totais():
    cursor.execute("SELECT SUM(valor) FROM entradas")
    total_entradas = cursor.fetchone()[0] or 0
    cursor.execute("SELECT SUM(valor) FROM saidas")
    total_saidas = cursor.fetchone()[0] or 0
    lucro = total_entradas - total_saidas
    return total_entradas, total_saidas, lucro

def alerta_financeiro(entradas, saidas):
    if entradas == 0 and saidas == 0:
        return "Nenhum movimento registrado ainda."
    if saidas > entradas:
        return f"⚠ Atenção! Gastos maiores que receitas. Prejuízo de R$ {saidas-entradas:.2f}"
    if entradas > 0 and (saidas/entradas) > 0.7:
        return "⚠ Cuidado: Gastos já consomem mais de 70% do faturamento."
    return "✅ Saúde financeira estável."

# --- Rotas ---
@app.route("/")
def dashboard():
    total_entradas, total_saidas, lucro = get_totais()
    alerta = alerta_financeiro(total_entradas, total_saidas)

    conteudo = f"""
    <h1>Dashboard CFO Inteligente</h1>
    <div class='card'>💰 Total Entradas: R$ {total_entradas:.2f}</div>
    <div class='card'>📤 Total Saídas: R$ {total_saidas:.2f}</div>
    <div class='card'>📊 Lucro Líquido: R$ {lucro:.2f}</div>
    <div class='card'>{alerta}</div>
    """
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/entradas", methods=["GET", "POST"])
def entradas():
    if request.method == "POST":
        descricao = request.form["descricao"]
        valor = float(request.form["valor"])
        forma = request.form["forma"]
        cursor.execute("INSERT INTO entradas (descricao, valor, forma_pagamento) VALUES (?, ?, ?)",
                       (descricao, valor, forma))
        conn.commit()
        return redirect("/entradas")

    cursor.execute("SELECT * FROM entradas ORDER BY id DESC")
    registros = cursor.fetchall()
    conteudo = """
    <h1>Entradas</h1>
    <form method='post'>
        <input name='descricao' placeholder='Descrição'>
        <input name='valor' placeholder='Valor' type='number' step='0.01'>
        <select name='forma'>
            <option>Pix</option><option>Dinheiro</option>
            <option>Cartão Débito</option><option>Cartão Crédito</option>
        </select>
        <button>Registrar</button>
    </form>
    <div class='card'><h3>Histórico</h3><ul>
    """
    for r in registros:
        conteudo += f"<li>{r[1]} - R$ {r[2]:.2f} ({r[3]})</li>"
    conteudo += "</ul></div>"
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/saidas", methods=["GET", "POST"])
def saidas():
    if request.method == "POST":
        descricao = request.form["descricao"]
        valor = float(request.form["valor"])
        categoria = request.form["categoria"]
        cursor.execute("INSERT INTO saidas (descricao, valor, categoria) VALUES (?, ?, ?)",
                       (descricao, valor, categoria))
        conn.commit()
        return redirect("/saidas")

    cursor.execute("SELECT * FROM saidas ORDER BY id DESC")
    registros = cursor.fetchall()
    conteudo = """
    <h1>Saídas</h1>
    <form method='post'>
        <input name='descricao' placeholder='Descrição'>
        <input name='valor' placeholder='Valor' type='number' step='0.01'>
        <input name='categoria' placeholder='Categoria'>
        <button>Registrar</button>
    </form>
    <div class='card'><h3>Histórico</h3><ul>
    """
    for r in registros:
        conteudo += f"<li>{r[1]} - R$ {r[2]:.2f} ({r[3]})</li>"
    conteudo += "</ul></div>"
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/graficos")
def graficos():
    df_entradas = pd.read_sql_query("SELECT valor, forma_pagamento FROM entradas", conn)
    df_saidas = pd.read_sql_query("SELECT valor, categoria FROM saidas", conn)

    img_html = ""
    if not df_entradas.empty:
        fig = go.Figure(data=[go.Pie(labels=df_entradas['forma_pagamento'], values=df_entradas['valor'])])
        fig.update_layout(title="Entradas por Forma de Pagamento", template="plotly_dark")
        buf = BytesIO()
        fig.write_image(buf, format="png")
        img_html += f"<img src='data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}'/>"

    if not df_saidas.empty:
        fig = go.Figure(data=[go.Pie(labels=df_saidas['categoria'], values=df_saidas['valor'])])
        fig.update_layout(title="Despesas por Categoria", template="plotly_dark")
        buf = BytesIO()
        fig.write_image(buf, format="png")
        img_html += f"<img src='data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}'/>"

    conteudo = f"<h1>Gráficos CFO</h1><div class='card'>{img_html or 'Sem dados para gráficos'}</div>"
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/previsao")
def previsao():
    df = pd.read_sql_query("SELECT valor, data FROM entradas", conn)
    if df.empty:
        return render_template_string(BASE_TEMPLATE, conteudo="<h1>Sem dados suficientes para previsão</h1>")

    # Transformando datas em números para regressão simples
    df['data'] = pd.to_datetime(df['data'])
    df = df.groupby('data').sum().reset_index()
    df['dia'] = range(len(df))

    X = df[['dia']].values
    y = df['valor'].values
    modelo = LinearRegression()
    modelo.fit(X, y)

    proximo_dia = np.array([[len(df)]])
    previsao_valor = modelo.predict(proximo_dia)[0]

    conteudo = f"""
    <h1>Previsão de Faturamento</h1>
    <div class='card'>Estimativa para o próximo período: R$ {previsao_valor:.2f}</div>
    """
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/exportar")
def exportar():
    df_entradas = pd.read_sql_query("SELECT * FROM entradas", conn)
    df_saidas = pd.read_sql_query("SELECT * FROM saidas", conn)
    with pd.ExcelWriter("relatorio_cfo.xlsx") as writer:
        df_entradas.to_excel(writer, sheet_name="Entradas", index=False)
        df_saidas.to_excel(writer, sheet_name="Saídas", index=False)
    return render_template_string(BASE_TEMPLATE, conteudo="<h1>Relatório gerado como relatorio_cfo.xlsx!</h1>")

if __name__ == "__main__":
    webbrowser.open("http://127.0.0.1:5000")
    app.run(debug=True)
