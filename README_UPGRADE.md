# VM Salon — Upgrade Pack (Mentoria)
Gerado em 2025-10-29 15:07:29

## O que está aqui
1. `index.html` — Tela principal moderna (dashboard leve), simulador de preço, e **Assistente IA local** (regras).
2. `static/js/ia_local.js` — Regras do assistente local (sem internet).

## Como integrar com seu Flask atual
- Coloque este `index.html` na pasta `templates/` do seu app Flask e sirva com `render_template`.
- Ou use como **landing** estática enquanto evolui o backend.

### Exemplo de rota Flask
```python
from flask import Flask, render_template
app = Flask(__name__)

@app.route('/')
def home():
    return render_template('index.html')  # copie este index.html para templates/

if __name__ == '__main__':
    app.run(debug=True)
```

## Auditoria rápida (baseada no pacote enviado)
- Você já possui versões do app (`vm_salon_v2.py`, `v3.py`, `v4.py`, `v5app.py`) com **Flask + SQLite** e **builds** PyInstaller.
- Pontos de melhoria imediata:
  1) **Estrutura do projeto**: separar `app.py`, `models.py`, `routes/`, `templates/`, `static/`.
  2) **Templates Jinja**: migrar HTML inline (`render_template_string`) para arquivos `.html` em `templates/`.
  3) **Autenticação**: criar login (admin/recepção) com `Flask-Login` e níveis de permissão.
  4) **Validação e erros**: validar inputs (valor, datas), tratar exceções de DB, e mensagens `flash` amigáveis.
  5) **Migrations**: usar `Flask-Migrate`/SQLAlchemy para versionar o DB.
  6) **.gitignore**: não subir `*.db`, `dist/`, `build/`, `__pycache__/`.
  7) **Backup/Export**: você já tem endpoint para CSV/ZIP (ótimo!). Melhorar nomes, logs e checagem de integridade.
  8) **Estoque**: implementar ponto de pedido (reposição) por item (qtd_min, lead time). Emitir alerta automático.
  9) **Taxas & Comissão**: centralizar em uma tabela `config` (taxas por bandeira e parcelas).
  10) **Testes**: adicionar testes básicos (pytest) para rotas e regras financeiras.

## IA — duas camadas
1) **Local (já incluso)**: regras rápidas (CFO & Estoque) no front-end. Bom para começar sem custo.
2) **LLM (nuvem)**: criar endpoint `/ai` que chama um provedor (OpenAI/Groq/etc.).
   - Use variáveis de ambiente (`LLM_API_KEY`, `LLM_MODEL`) e **nunca** comite a chave.
   - Faça *rate-limit* e sanitize do prompt.

### Exemplo (esqueleto) de rota Flask para IA
```python
import os
from flask import request, jsonify

@app.route('/ai', methods=['POST'])
def ai():
    q = request.json.get('q','')
    ctx = request.json.get('ctx','')
    # TODO: enviar para um provedor de LLM (ex.: OpenAI) usando a chave em os.environ['LLM_API_KEY']
    # return jsonify(answer='resposta do modelo com base em q+ctx')
    return jsonify(answer='(placeholder) Integração com LLM aqui.')
```

## Próximos passos recomendados
- [ ] Mover HTML inline para templates.
- [ ] Adicionar login/roles.
- [ ] Criar tabela `config` (taxas, comissão padrão, metas).
- [ ] Estoque: implementar **alertas A/B/C** e **ponto de pedido**.
- [ ] Página **Relatórios** (entradas/saídas por período, com CSV).
- [ ] Endpoint `/ai` (LLM) e painel de conversa no admin.
- [ ] Deploy local + backup automático diário.
