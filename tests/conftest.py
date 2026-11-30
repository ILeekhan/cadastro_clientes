import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

from app import create_app  # noqa: E402

SENHA = "Senha123"
NASCIMENTO_ADULTO = "1990-05-20"


def gerar_cpf(base):
    """Gera um CPF válido a partir de 9 dígitos (para os testes)."""
    d = [int(c) for c in f"{base:09d}"]
    for tamanho in (9, 10):
        soma = sum(d[i] * (tamanho + 1 - i) for i in range(tamanho))
        d.append((soma * 10 % 11) % 10)
    return "".join(map(str, d))


def gerar_cnpj(base):
    d = [int(c) for c in f"{base:08d}0001"]
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        resto = sum(d[i] * pesos[i] for i in range(tamanho)) % 11
        d.append(0 if resto < 2 else 11 - resto)
    return "".join(map(str, d))


_contador = {"n": 100}


def dados_cadastro(usuario="admin", email=None, senha=SENHA, nome="Ana Admin Souza", **extra):
    _contador["n"] += 1
    dados = {
        "tipo_pessoa": "PF", "nome": nome, "data_nascimento": NASCIMENTO_ADULTO,
        "cpf": gerar_cpf(123450000 + _contador["n"]), "rg": f"12345{_contador['n']:04d}",
        "usuario": usuario, "email": email or f"{usuario}@exemplo.com",
        "senha": senha, "confirmar_senha": senha, "termos": "1",
    }
    dados.update(extra)
    return dados


@pytest.fixture
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "teste",
        "DATABASE": str(tmp_path / "teste.db"),
        "CSRF_ENABLED": False,
        "SMS_PROVEDOR": "console",
    })
    yield app


@pytest.fixture
def client(app):
    return app.test_client()


def registrar(client, usuario="admin", email=None, senha=SENHA, nome="Ana Admin Souza", **extra):
    return client.post("/auth/registrar", data=dados_cadastro(usuario, email, senha, nome, **extra),
                       follow_redirects=True)


def login(client, usuario="admin", senha=SENHA):
    return client.post("/auth/login", data={"usuario": usuario, "senha": senha}, follow_redirects=True)


def logout(client):
    return client.post("/auth/logout", follow_redirects=True)


def ultimo_sms(app):
    telefone, mensagem = app.extensions["sms_console"][-1]
    return telefone, "".join(ch for ch in mensagem.split("é ")[1][:6])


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


def anos_atras(anos, dias=0):
    hoje = date.today()
    try:
        d = hoje.replace(year=hoje.year - anos)
    except ValueError:
        d = hoje.replace(year=hoje.year - anos, day=28)
    return date.fromordinal(d.toordinal() + dias).isoformat()
