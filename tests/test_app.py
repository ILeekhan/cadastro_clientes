import sqlite3

from app.validators import cpf_valido, formatar_telefone, validar_senha
from conftest import SENHA, login, logout, registrar

CLIENTE = {"nome": "Maria Souza", "email": "maria@exemplo.com", "telefone": "11987654321",
           "cpf": "529.982.247-25", "cidade": "São Paulo", "estado": "SP", "observacoes": ""}


def db(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    return conn


# ------------------------------------------------------------ Validadores

def test_validadores():
    assert cpf_valido("529.982.247-25")
    assert not cpf_valido("111.111.111-11")
    assert not cpf_valido("123")
    assert formatar_telefone("11987654321") == "(11) 98765-4321"
    assert validar_senha("abc") and validar_senha("abcdefgh") and not validar_senha("abcdefg1")


# ------------------------------------------------------- Autenticação

def test_rotas_exigem_login(client):
    for rota in ("/", "/clientes/", "/clientes/novo", "/admin/", "/auth/perfil"):
        resp = client.get(rota)
        assert resp.status_code == 302 and "/auth/login" in resp.headers["Location"]


def test_primeiro_usuario_vira_admin(app, client):
    registrar(client)
    registrar(client, usuario="joao")
    papeis = {r["usuario"]: r["papel"] for r in db(app).execute("SELECT usuario, papel FROM usuarios")}
    assert papeis == {"admin": "admin", "joao": "usuario"}


def test_senha_armazenada_com_hash(app, client):
    registrar(client)
    hash_ = db(app).execute("SELECT senha_hash FROM usuarios").fetchone()[0]
    assert SENHA not in hash_ and hash_.startswith(("scrypt:", "pbkdf2:"))


def test_registro_valida_dados(client):
    resp = registrar(client, usuario="a", email="invalido", senha="123")
    html = resp.get_data(as_text=True)
    assert "Usuário deve ter" in html and "e-mail válido" in html and "8 caracteres" in html


def test_registro_duplicado(client):
    registrar(client)
    resp = registrar(client, usuario="ADMIN")
    assert "já está cadastrado" in resp.get_data(as_text=True)


def test_login_logout(client):
    registrar(client)
    resp = login(client)
    assert "Bem-vindo(a), Ana!" in resp.get_data(as_text=True)
    assert client.get("/").status_code == 200
    logout(client)
    assert client.get("/").status_code == 302


def test_login_por_email(client):
    registrar(client)
    assert "Bem-vindo" in login(client, "ADMIN@exemplo.com").get_data(as_text=True)


def test_login_senha_errada(client):
    registrar(client)
    assert "Usuário ou senha inválidos" in login(client, senha="errada123").get_data(as_text=True)


def test_bloqueio_apos_tentativas(app, client):
    registrar(client)
    for _ in range(app.config["MAX_TENTATIVAS_LOGIN"]):
        login(client, senha="errada123")
    resp = login(client)  # senha correta, mas conta bloqueada
    assert "bloqueada" in resp.get_data(as_text=True)
    assert client.get("/").status_code == 302


def test_redirect_next_seguro(client):
    registrar(client)
    resp = client.post("/auth/login", data={"usuario": "admin", "senha": SENHA, "next": "https://malicioso.com"})
    assert resp.headers["Location"] == "/"
    logout(client)
    resp = client.post("/auth/login", data={"usuario": "admin", "senha": SENHA, "next": "/clientes/"})
    assert resp.headers["Location"] == "/clientes/"


def test_alterar_senha(client):
    registrar(client)
    login(client)
    resp = client.post("/auth/perfil", data={"acao": "senha", "senha_atual": SENHA,
                                             "nova_senha": "NovaSenha9", "confirmar_senha": "NovaSenha9"},
                       follow_redirects=True)
    assert "Senha alterada" in resp.get_data(as_text=True)
    logout(client)
    assert "Bem-vindo" in login(client, senha="NovaSenha9").get_data(as_text=True)


# ------------------------------------------------------------ Clientes

def test_crud_cliente(app, admin_logado):
    c = admin_logado
    resp = c.post("/clientes/novo", data=CLIENTE, follow_redirects=True)
    assert "cadastrado com sucesso" in resp.get_data(as_text=True)
    row = db(app).execute("SELECT * FROM clientes").fetchone()
    assert row["cpf"] == "52998224725" and row["telefone"] == "(11) 98765-4321" and row["criado_por"] == 1

    assert "Maria Souza" in c.get("/clientes/?q=maria").get_data(as_text=True)
    assert "Maria Souza" not in c.get("/clientes/?estado=RJ").get_data(as_text=True)

    resp = c.post(f"/clientes/{row['id']}/editar", data={**CLIENTE, "cidade": "Campinas"}, follow_redirects=True)
    assert "atualizado com sucesso" in resp.get_data(as_text=True)
    assert db(app).execute("SELECT cidade FROM clientes").fetchone()[0] == "Campinas"

    c.post(f"/clientes/{row['id']}/excluir", follow_redirects=True)
    assert db(app).execute("SELECT COUNT(*) FROM clientes").fetchone()[0] == 0


def test_cliente_duplicado_e_invalido(admin_logado):
    admin_logado.post("/clientes/novo", data=CLIENTE)
    html = admin_logado.post("/clientes/novo", data={**CLIENTE, "email": "MARIA@exemplo.com"}).get_data(as_text=True)
    assert "Já existe um cliente com este e-mail" in html
    html = admin_logado.post("/clientes/novo", data={**CLIENTE, "email": "x@y.com", "cpf": "123"}).get_data(as_text=True)
    assert "CPF inválido" in html


def test_exportar_csv(admin_logado):
    admin_logado.post("/clientes/novo", data={**CLIENTE, "nome": "=CMD()"})
    resp = admin_logado.get("/clientes/exportar.csv")
    texto = resp.get_data(as_text=True)
    assert resp.mimetype == "text/csv" and "'=CMD()" in texto


def test_usuario_comum_nao_exclui_cliente_de_outro(app, client):
    registrar(client)
    registrar(client, usuario="joao")
    login(client)
    client.post("/clientes/novo", data=CLIENTE)
    logout(client)
    login(client, "joao")
    assert client.post("/clientes/1/excluir").status_code == 403
    # mas pode editar e excluir o que ele mesmo cadastrou
    client.post("/clientes/novo", data={**CLIENTE, "email": "outro@exemplo.com", "cpf": ""})
    assert client.post("/clientes/2/excluir").status_code == 302


# --------------------------------------------------------------- Admin

def test_usuario_comum_sem_acesso_admin(dois_usuarios):
    for rota in ("/admin/", "/admin/usuarios", "/admin/logs"):
        assert dois_usuarios.get(rota).status_code == 403


def test_painel_admin(admin_logado):
    for rota in ("/admin/", "/admin/usuarios", "/admin/logs", "/admin/usuarios/novo"):
        assert admin_logado.get(rota).status_code == 200


def test_admin_cria_e_desativa_usuario(app, admin_logado):
    resp = admin_logado.post("/admin/usuarios/novo", data={
        "nome": "Carlos Lima", "usuario": "carlos", "email": "carlos@exemplo.com",
        "papel": "usuario", "ativo": "1", "senha": SENHA, "confirmar_senha": SENHA,
    }, follow_redirects=True)
    assert "criado com sucesso" in resp.get_data(as_text=True)
    admin_logado.post("/admin/usuarios/2/status")
    assert db(app).execute("SELECT ativo FROM usuarios WHERE id = 2").fetchone()[0] == 0
    logout(admin_logado)
    assert "desativada" in login(admin_logado, "carlos").get_data(as_text=True)


def test_admin_nao_remove_proprio_acesso(app, admin_logado):
    admin_logado.post("/admin/usuarios/1/status")
    admin_logado.post("/admin/usuarios/1/excluir")
    row = db(app).execute("SELECT ativo, papel FROM usuarios WHERE id = 1").fetchone()
    assert row["ativo"] == 1 and row["papel"] == "admin"


def test_admin_redefine_senha_e_desbloqueia(app, client):
    registrar(client)
    registrar(client, usuario="joao")
    for _ in range(5):
        login(client, "joao", "errada123")
    login(client)
    client.post("/admin/usuarios/2/desbloquear")
    client.post("/admin/usuarios/2/editar", data={
        "nome": "João Silva", "usuario": "joao", "email": "joao@exemplo.com", "papel": "usuario",
        "ativo": "1", "senha": "Trocada123", "confirmar_senha": "Trocada123",
    })
    logout(client)
    assert "Bem-vindo" in login(client, "joao", "Trocada123").get_data(as_text=True)


def test_usuario_desativado_perde_sessao(app, client):
    registrar(client)
    registrar(client, usuario="joao")
    login(client, "joao")
    conn = db(app)
    conn.execute("UPDATE usuarios SET ativo = 0 WHERE usuario = 'joao'")
    conn.commit()
    assert client.get("/").status_code == 302


def test_auditoria_registra_acoes(app, admin_logado):
    admin_logado.post("/clientes/novo", data=CLIENTE)
    acoes = {r[0] for r in db(app).execute("SELECT acao FROM logs")}
    assert {"usuario_registrado", "login", "cliente_criado"} <= acoes


# ---------------------------------------------------------- Segurança

def test_csrf_bloqueia_post_sem_token(tmp_path):
    from app import create_app

    app = create_app({"TESTING": True, "SECRET_KEY": "x", "DATABASE": str(tmp_path / "c.db")})
    resp = app.test_client().post("/auth/login", data={"usuario": "a", "senha": "b"})
    assert resp.status_code == 400


def test_migracao_banco_antigo(tmp_path):
    """Banco criado pela versão de terminal deve ser migrado sem perder dados."""
    from app import create_app

    caminho = tmp_path / "antigo.db"
    conn = sqlite3.connect(caminho)
    conn.execute("CREATE TABLE clientes (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL, "
                 "email TEXT UNIQUE, telefone TEXT, cidade TEXT)")
    conn.execute("INSERT INTO clientes (nome, email, telefone, cidade) VALUES ('Antigo', 'a@a.com', '1', 'X')")
    conn.commit()
    conn.close()
    create_app({"TESTING": True, "SECRET_KEY": "x", "DATABASE": str(caminho)})
    row = sqlite3.connect(caminho).execute("SELECT nome, criado_em FROM clientes").fetchone()
    assert row[0] == "Antigo" and row[1] is not None
