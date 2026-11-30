"""Ponto de entrada do Sistema de Cadastro de Clientes.

Uso:
    python main.py                      -> inicia o servidor em http://127.0.0.1:5000
    flask --app main criar-admin        -> cria um administrador pelo terminal
    flask --app main init-db            -> cria/atualiza as tabelas do banco

As configurações podem ficar no arquivo .env (veja .env.example).
"""
import os
import re


def carregar_env(caminho=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    """Lê variáveis do arquivo .env sem sobrescrever as já definidas no ambiente."""
    if not os.path.exists(caminho):
        return
    with open(caminho, encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = linha.split("=", 1)
            valor = re.split(r"\s+#", valor, maxsplit=1)[0].strip().strip('"').strip("'")
            if valor:
                os.environ.setdefault(chave.strip(), valor)


carregar_env()

from app import create_app  # noqa: E402

app = create_app()

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
