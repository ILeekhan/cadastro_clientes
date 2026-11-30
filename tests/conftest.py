import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from app import create_app  # noqa: E402

SENHA = "Senha123"


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "teste",
        "DATABASE": str(tmp_path / "teste.db"),
        "CSRF_ENABLED": False,
    })
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


def registrar(client, usuario="admin", email=None, senha=SENHA, nome="Ana Admin"):
    return client.post("/auth/registrar", data={
        "nome": nome, "usuario": usuario, "email": email or f"{usuario}@exemplo.com",
        "senha": senha, "confirmar_senha": senha, "termos": "1",
    }, follow_redirects=True)


def login(client, usuario="admin", senha=SENHA):
    return client.post("/auth/login", data={"usuario": usuario, "senha": senha}, follow_redirects=True)


def logout(client):
    return client.post("/auth/logout", follow_redirects=True)


@pytest.fixture
def admin_logado(client):
    registrar(client)
    login(client)
    return client


@pytest.fixture
def dois_usuarios(client):
    """Cria admin + usuário comum e deixa o usuário comum logado."""
    registrar(client)
    registrar(client, usuario="joao", nome="João Silva")
    login(client, "joao")
    return client
