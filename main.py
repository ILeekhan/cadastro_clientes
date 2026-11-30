"""Ponto de entrada do Sistema de Cadastro de Clientes.

Uso:
    python main.py                      -> inicia o servidor em http://127.0.0.1:5000
    flask --app main criar-admin        -> cria um administrador pelo terminal
    flask --app main init-db            -> cria/atualiza as tabelas do banco
"""
import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
