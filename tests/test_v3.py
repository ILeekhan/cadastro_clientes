"""Testes da versão 3.0: identidade/maioridade, login social, SMS, 2FA e tokens de API."""
import sqlite3

import pytest

from app import oauth, totp
from app.validators import cnpj_valido, nome_completo_valido, rg_valido, validar_nascimento
from conftest import (SENHA, anos_atras, dados_cadastro, gerar_cnpj, login, logout, registrar,
                      ultimo_sms)

CLIENTE = {"nome": "Maria Souza", "email": "maria@exemplo.com", "telefone": "11987654321",
           "cpf": "", "cidade": "São Paulo", "estado": "SP", "observacoes": ""}


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


# --------------------------------------------------- validação de identidade

def test_validadores_identidade():
    assert cnpj_valido("11.222.333/0001-81") and not cnpj_valido("11.222.333/0001-82")
    assert nome_completo_valido("Maria da Silva") and nome_completo_valido("José D'Ávila")
    assert not nome_completo_valido("Maria") and not nome_completo_valido("Maria 123")
    assert not nome_completo_valido("Maria da")
    assert rg_valido("12.345.678-X") and not rg_valido("123") and not rg_valido("0000000")
    assert validar_nascimento(anos_atras(18))[1] is None
    assert "18 anos" in validar_nascimento(anos_atras(18, dias=1))[1]
    assert validar_nascimento("2999-01-01")[1] and validar_nascimento("abc")[1]


def test_cadastro_menor_de_idade_bloqueado(app, client):
    html = registrar(client, data_nascimento=anos_atras(17)).get_data(as_text=True)
    assert "18 anos ou mais" in html
    assert db(app).execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0


def test_cadastro_exige_documentos_validos(app, client):
    html = registrar(client, nome="Ana", cpf="111.111.111-11", rg="1").get_data(as_text=True)
    assert "nome completo" in html and "CPF válido" in html and "RG válido" in html
    assert db(app).execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0


def test_cadastro_pessoa_juridica(app, client):
    html = registrar(client, tipo_pessoa="PJ", cnpj="11.222.333/0001-82", razao_social="").get_data(as_text=True)
    assert "CNPJ válido" in html and "razão social" in html
    registrar(client, tipo_pessoa="PJ", cnpj=gerar_cnpj(11222333), razao_social="Empresa Exemplo LTDA", rg="")
    row = db(app).execute("SELECT tipo_pessoa, cnpj, razao_social, cadastro_completo FROM usuarios").fetchone()
    assert row["tipo_pessoa"] == "PJ" and row["cnpj"] == gerar_cnpj(11222333) and row["cadastro_completo"] == 1


def test_cpf_unico_entre_contas(client):
    dados = dados_cadastro()
    client.post("/auth/registrar", data=dados)
    dados2 = dict(dados, usuario="outro", email="outro@exemplo.com")
    html = client.post("/auth/registrar", data=dados2).get_data(as_text=True)
    assert "CPF já está vinculado" in html


def test_conta_antiga_precisa_completar_cadastro(app, client):
    registrar(client)
    conn = db(app)
    conn.execute("UPDATE usuarios SET cadastro_completo = 0, cpf = NULL, rg = NULL")
    conn.commit()
    login(client)
    resp = client.get("/clientes/")
    assert resp.status_code == 302 and "completar-cadastro" in resp.headers["Location"]
    dados = dados_cadastro()
    resp = client.post("/auth/completar-cadastro", data=dados, follow_redirects=True)
    assert "Cadastro concluído" in resp.get_data(as_text=True)
    assert client.get("/clientes/").status_code == 200


# -------------------------------------------------------------- login social

@pytest.fixture
def oauth_falso(app, monkeypatch):
    """Simula Google/Microsoft sem acessar a internet."""
    app.config.update(GOOGLE_CLIENT_ID="id", GOOGLE_CLIENT_SECRET="segredo",
                      MICROSOFT_CLIENT_ID="id", MICROSOFT_CLIENT_SECRET="segredo")
    perfil = {"sub": "google-123", "email": "carla@gmail.com", "name": "Carla Mendes", "email_verified": True}
    chamadas = {}

    def post_form(url, dados):
        chamadas["token"] = dados
        return {"access_token": "tok"}

    monkeypatch.setattr(oauth, "_post_form", post_form)
    monkeypatch.setattr(oauth, "_get_json", lambda url, token: dict(perfil))
    return perfil, chamadas


def _fluxo_oauth(client, provedor="google", acao=None):
    url = f"/auth/oauth/{provedor}" + (f"?acao={acao}" if acao else "")
    resp = client.get(url)
    assert resp.status_code == 302
    from urllib.parse import parse_qs, urlparse
    params = parse_qs(urlparse(resp.headers["Location"]).query)
    assert params["code_challenge_method"] == ["S256"]
    return client.get(f"/auth/oauth/{provedor}/retorno?code=abc&state={params['state'][0]}", follow_redirects=True)


def test_oauth_rejeita_state_invalido(client, oauth_falso):
    client.get("/auth/oauth/google")
    html = client.get("/auth/oauth/google/retorno?code=abc&state=forjado", follow_redirects=True).get_data(as_text=True)
    assert "expirada ou inválida" in html


def test_cadastro_com_google(app, client, oauth_falso):
    registrar(client)  # admin
    html = _fluxo_oauth(client).get_data(as_text=True)
    assert "Complete seu cadastro" in html and "carla@gmail.com" in html
    dados = dados_cadastro(usuario="carla", email="ignorado@x.com", nome="Carla Mendes", senha="", confirmar_senha="")
    html = client.post("/auth/registrar", data=dados, follow_redirects=True).get_data(as_text=True)
    assert "Bem-vindo(a), Carla!" in html
    u = db(app).execute("SELECT email, senha_definida FROM usuarios WHERE usuario = 'carla'").fetchone()
    assert u["email"] == "carla@gmail.com" and u["senha_definida"] == 0
    logout(client)
    # Próximo login com Google entra direto
    assert "Bem-vindo(a), Carla!" in _fluxo_oauth(client).get_data(as_text=True)
    # Sem senha definida, o login por senha não funciona
    logout(client)
    assert "inválidos" in login(client, "carla", "").get_data(as_text=True)


def test_vincular_microsoft_a_conta_existente(app, admin_logado, oauth_falso):
    perfil, _ = oauth_falso
    perfil.update(sub="ms-999", email="ana@hotmail.com")
    html = _fluxo_oauth(admin_logado, "microsoft", acao="vincular").get_data(as_text=True)
    assert "Conta Microsoft vinculada" in html
    logout(admin_logado)
    assert "Bem-vindo" in _fluxo_oauth(admin_logado, "microsoft").get_data(as_text=True)


def test_oauth_nao_vincula_email_existente_automaticamente(app, client, oauth_falso):
    perfil, _ = oauth_falso
    registrar(client, email="carla@gmail.com")
    html = _fluxo_oauth(client).get_data(as_text=True)
    assert "Já existe uma conta com o e-mail" in html


def test_provedor_nao_configurado(client):
    registrar(client)
    html = client.get("/auth/oauth/google", follow_redirects=True).get_data(as_text=True)
    assert "ainda não foi configurado" in html


# ---------------------------------------------------------------- telefone

def _verificar_telefone(app, client, numero="11987654321"):
    client.post("/conta/telefone", data={"telefone": numero})
    _, codigo = ultimo_sms(app)
    return client.post("/conta/telefone/confirmar", data={"codigo": codigo}, follow_redirects=True)


def test_verificar_telefone_e_login_por_sms(app, admin_logado):
    assert "Celular verificado" in _verificar_telefone(app, admin_logado).get_data(as_text=True)
    logout(admin_logado)
    admin_logado.post("/auth/telefone", data={"telefone": "(11) 98765-4321"})
    _, codigo = ultimo_sms(app)
    html = admin_logado.post("/auth/telefone/codigo", data={"codigo": codigo}, follow_redirects=True).get_data(as_text=True)
    assert "Bem-vindo" in html


def test_sms_codigo_errado_e_reenvio_limitado(app, admin_logado):
    _verificar_telefone(app, admin_logado)
    logout(admin_logado)
    admin_logado.post("/auth/telefone", data={"telefone": "11987654321"})
    html = admin_logado.post("/auth/telefone/codigo", data={"codigo": "000000"}, follow_redirects=True).get_data(as_text=True)
    assert "inválido" in html
    html = admin_logado.post("/auth/telefone", data={"telefone": "11987654321"}, follow_redirects=True).get_data(as_text=True)
    assert "Aguarde" in html


def test_telefone_desconhecido_nao_revela(app, client):
    registrar(client)
    html = client.post("/auth/telefone", data={"telefone": "21999998888"}, follow_redirects=True).get_data(as_text=True)
    assert "Se o número estiver vinculado" in html
    assert not app.extensions.get("sms_console")


# --------------------------------------------------------------------- 2FA

def _ativar_2fa(app, client):
    client.get("/conta/2fa/ativar")
    segredo = db(app).execute("SELECT totp_segredo FROM usuarios WHERE usuario = 'admin'").fetchone()[0]
    resp = client.post("/conta/2fa/ativar", data={"codigo": totp.gerar_codigo(segredo)})
    codigos = [c for c in resp.get_data(as_text=True).split("<code>")[1:]]
    return segredo, [c.split("</code>")[0] for c in codigos]


def test_2fa_fluxo_completo(app, admin_logado):
    segredo, codigos = _ativar_2fa(app, admin_logado)
    assert len(codigos) == 10
    logout(admin_logado)

    resp = admin_logado.post("/auth/login", data={"usuario": "admin", "senha": SENHA})
    assert resp.headers["Location"].endswith("/auth/2fa")
    assert admin_logado.get("/").status_code == 302  # ainda não logado

    html = admin_logado.post("/auth/2fa", data={"codigo": "000000"}, follow_redirects=True).get_data(as_text=True)
    assert "Código inválido" in html
    # Código do autenticador já usado na ativação não pode ser reaproveitado; usa recuperação
    html = admin_logado.post("/auth/2fa", data={"codigo": codigos[0]}, follow_redirects=True).get_data(as_text=True)
    assert "código de recuperação" in html and "Restam 9" in html
    logout(admin_logado)

    # Código de recuperação não funciona duas vezes
    admin_logado.post("/auth/login", data={"usuario": "admin", "senha": SENHA})
    html = admin_logado.post("/auth/2fa", data={"codigo": codigos[0]}, follow_redirects=True).get_data(as_text=True)
    assert "Código inválido" in html


def test_2fa_com_totp_valido(app, admin_logado, monkeypatch):
    segredo, _ = _ativar_2fa(app, admin_logado)
    logout(admin_logado)
    admin_logado.post("/auth/login", data={"usuario": "admin", "senha": SENHA})
    proximo = totp.gerar_codigo(segredo, instante=__import__("time").time() + 30)
    html = admin_logado.post("/auth/2fa", data={"codigo": proximo}, follow_redirects=True).get_data(as_text=True)
    assert "Bem-vindo" in html


def test_admin_redefine_2fa(app, client):
    registrar(client)
    registrar(client, usuario="joao", nome="João Silva")
    conn = db(app)
    conn.execute("UPDATE usuarios SET totp_ativo = 1, totp_segredo = 'JBSWY3DPEHPK3PXP' WHERE usuario = 'joao'")
    conn.commit()
    login(client)
    client.post("/admin/usuarios/2/redefinir-2fa")
    assert db(app).execute("SELECT totp_ativo FROM usuarios WHERE id = 2").fetchone()[0] == 0


def test_desativar_2fa_exige_senha(app, admin_logado):
    _ativar_2fa(app, admin_logado)
    admin_logado.post("/conta/2fa/desativar", data={"senha": "errada"})
    assert db(app).execute("SELECT totp_ativo FROM usuarios").fetchone()[0] == 1
    admin_logado.post("/conta/2fa/desativar", data={"senha": SENHA})
    assert db(app).execute("SELECT totp_ativo FROM usuarios").fetchone()[0] == 0


# ---------------------------------------------------------- tokens e API

def _criar_token(client, escopo="escrita", validade="90"):
    html = client.post("/conta/tokens", data={"nome": "Integração", "escopo": escopo, "validade": validade}
                       ).get_data(as_text=True)
    return html.split('id="novo-token" value="')[1].split('"')[0]


def test_token_armazenado_apenas_como_hash(app, admin_logado):
    token = _criar_token(admin_logado)
    assert token.startswith("cc_")
    linha = db(app).execute("SELECT token_hash, prefixo FROM tokens_api").fetchone()
    assert token not in linha["token_hash"] and token.startswith(linha["prefixo"])


def test_api_crud_com_token(app, admin_logado):
    token = _criar_token(admin_logado)
    logout(admin_logado)  # API não depende da sessão
    h = {"Authorization": f"Bearer {token}"}
    c = admin_logado

    assert c.get("/api/v1/clientes").status_code == 401
    assert c.get("/api/v1/me", headers=h).get_json()["usuario"] == "admin"

    resp = c.post("/api/v1/clientes", json=CLIENTE, headers=h)
    assert resp.status_code == 201
    cid = resp.get_json()["id"]
    assert c.post("/api/v1/clientes", json=CLIENTE, headers=h).status_code == 422  # e-mail duplicado

    dados = c.get("/api/v1/clientes?q=maria", headers=h).get_json()
    assert dados["paginacao"]["total"] == 1 and dados["dados"][0]["nome"] == "Maria Souza"

    resp = c.patch(f"/api/v1/clientes/{cid}", json={"cidade": "Santos"}, headers=h)
    assert resp.status_code == 200 and resp.get_json()["cidade"] == "Santos"
    assert c.delete(f"/api/v1/clientes/{cid}", headers=h).status_code == 204
    assert c.get(f"/api/v1/clientes/{cid}", headers=h).status_code == 404
    assert "via API" in db(app).execute("SELECT detalhes FROM logs WHERE acao='cliente_criado'").fetchone()[0]


def test_api_escopo_leitura_e_revogacao(app, admin_logado):
    token = _criar_token(admin_logado, escopo="leitura")
    h = {"Authorization": f"Bearer {token}"}
    assert admin_logado.get("/api/v1/clientes", headers=h).status_code == 200
    assert admin_logado.post("/api/v1/clientes", json=CLIENTE, headers=h).status_code == 403
    admin_logado.post("/conta/tokens/1/revogar")
    assert admin_logado.get("/api/v1/clientes", headers=h).status_code == 401


def test_api_token_expirado(app, admin_logado):
    token = _criar_token(admin_logado)
    conn = db(app)
    conn.execute("UPDATE tokens_api SET expira_em = '2000-01-01 00:00:00'")
    conn.commit()
    resp = admin_logado.get("/api/v1/clientes", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401 and resp.get_json()["erro"] == "Token expirado."


def test_api_sem_csrf_e_rota_inexistente_json(tmp_path):
    from app import create_app

    app = create_app({"TESTING": True, "SECRET_KEY": "x", "DATABASE": str(tmp_path / "c.db")})
    c = app.test_client()
    assert c.post("/api/v1/clientes", json={}).status_code == 401  # não é bloqueado por CSRF
    assert c.get("/api/v1/nao-existe").get_json() == {"erro": "Página não encontrada"}


def test_paginas_da_conta_renderizam(app, admin_logado):
    for rota in ("/conta/perfil", "/conta/seguranca", "/conta/conexoes", "/conta/tokens", "/conta/2fa/ativar",
                 "/admin/usuarios/1/editar"):
        assert admin_logado.get(rota).status_code == 200, rota
