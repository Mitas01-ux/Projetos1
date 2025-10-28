import sqlite3
from flask import Flask, render_template_string, request, redirect
import webbrowser

app = Flask(__name__)

# --- Banco de Dados ---
conn = sqlite3.connect("vm_salon_v2.db", check_same_thread=False)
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
    <title>VM Salon Manager v2</title>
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
    </div>
    <div class="content">
        {{ conteudo }}
    </div>
</body>
</html>
"""

# --- Rotas ---
@app.route("/")
def dashboard():
    cursor.execute("SELECT SUM(valor) FROM entradas")
    total_entradas = cursor.fetchone()[0] or 0
    cursor.execute("SELECT SUM(valor) FROM saidas")
    total_saidas = cursor.fetchone()[0] or 0
    lucro = total_entradas - total_saidas

    conteudo = f"""
    <h1>Dashboard CFO</h1>
    <div class='card'>💰 Total Entradas: R$ {total_entradas:.2f}</div>
    <div class='card'>📤 Total Saídas: R$ {total_saidas:.2f}</div>
    <div class='card'>📊 Lucro Líquido: R$ {lucro:.2f}</div>
    """
    return render_template_string(BASE_TEMPLATE, conteudo=conteudo)

@app.route("/entradas", methods=["GET", "POST"])
def entradas():
    if request.method == "POST":
        descricao = request.form["descricao"]
        valor = float(request.form["valor"])
