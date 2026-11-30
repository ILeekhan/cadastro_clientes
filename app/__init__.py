"""Sistema de Cadastro de Clientes — aplicação web (Flask)."""
import os
import secrets
from datetime import datetime, timedelta

from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for

from . import db
from .security import aplicar_cabecalhos, csrf_token, verificar_csrf
from .validators import formatar_cnpj, formatar_cpf, formatar_telefone, mascarar_documento

__version__ = "3.0.0"

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))


def _carregar_secret_key(instance_path):
    """Usa SECRET_KEY do ambiente ou gera/persiste uma chave em instance/."""
    chave = os.environ.get("SECRET_KEY")
    if chave:
        return chave
    os.makedirs(instance_path, exist_ok=True)
    arquivo = os.path.join(instance_path, "secret_key")
    if not os.path.exists(arquivo):
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(arquivo, encoding="utf-8") as f:
        return f.read().strip()


def create_app(config=None):
    app = Flask(__name__, instance_path=os.path.join(BASE_DIR, "instance"))
    app.config.update(
        DATABASE=os.environ.get("DATABASE", os.path.join(BASE_DIR, "database", "cadastro.db")),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        PERMITIR_REGISTRO=os.environ.get("PERMITIR_REGISTRO", "1") == "1",
        ITENS_POR_PAGINA=10,
        MAX_TENTATIVAS_LOGIN=5,
        MINUTOS_BLOQUEIO=15,
        CSRF_ENABLED=True,
        # Login social (deixe em branco para ocultar o botão)
        GOOGLE_CLIENT_ID=os.environ.get("GOOGLE_CLIENT_ID"),
        GOOGLE_CLIENT_SECRET=os.environ.get("GOOGLE_CLIENT_SECRET"),
        MICROSOFT_CLIENT_ID=os.environ.get("MICROSOFT_CLIENT_ID"),
        MICROSOFT_CLIENT_SECRET=os.environ.get("MICROSOFT_CLIENT_SECRET"),
        MICROSOFT_TENANT=os.environ.get("MICROSOFT_TENANT", "consumers"),
        OAUTH_REDIRECT_BASE=os.environ.get("OAUTH_REDIRECT_BASE"),
        # SMS: "console" (mostra o código no terminal) ou "twilio"
        SMS_PROVEDOR=os.environ.get("SMS_PROVEDOR", "console"),
        TWILIO_ACCOUNT_SID=os.environ.get("TWILIO_ACCOUNT_SID"),
        TWILIO_AUTH_TOKEN=os.environ.get("TWILIO_AUTH_TOKEN"),
        TWILIO_FROM=os.environ.get("TWILIO_FROM"),
    )
    if config:
        app.config.update(config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _carregar_secret_key(app.instance_path)

    db.init_app(app)
    with app.app_context():
        db.init_db()

    from . import admin, api, auth, clientes, conta

    app.register_blueprint(auth.bp)
    app.register_blueprint(conta.bp)
    app.register_blueprint(clientes.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(api.bp)
    app.add_url_rule("/", endpoint="index", view_func=clientes.index)

    # Endpoints liberados para quem ainda não completou o cadastro (documentos / 18+)
    liberados_sem_cadastro = {"auth.completar_cadastro", "auth.logout", "static"}

    @app.before_request
    def carregar_usuario():
        g.usuario = None
        if request.path.startswith("/api/"):
            return None  # a API autentica por token (ver app/api.py), sem cookie nem CSRF
        verificar_csrf()
        uid = session.get("usuario_id")
        if uid is not None:
            usuario = db.get_db().execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone()
            if usuario is None or not usuario["ativo"]:
                session.clear()
            else:
                g.usuario = usuario
        if g.usuario and not g.usuario["cadastro_completo"] and request.endpoint not in liberados_sem_cadastro:
            return redirect(url_for("auth.completar_cadastro"))
        return None

    app.after_request(aplicar_cabecalhos)

    app.jinja_env.globals.update(csrf_token=csrf_token, versao=__version__)

    @app.context_processor
    def injetar_globais():
        hoje = datetime.now().date()
        try:
            limite = hoje.replace(year=hoje.year - 18)
        except ValueError:  # 29/02
            limite = hoje.replace(year=hoje.year - 18, day=28)
        return {"ano_atual": hoje.year, "data_maxima_nascimento": limite.isoformat()}

    @app.template_filter("cpf")
    def _filtro_cpf(valor):
        return formatar_cpf(valor) if valor else "—"

    @app.template_filter("telefone")
    def _filtro_tel(valor):
        return formatar_telefone(valor) if valor else "—"

    @app.template_filter("cnpj")
    def _filtro_cnpj(valor):
        return formatar_cnpj(valor) if valor else "—"

    @app.template_filter("mascara")
    def _filtro_mascara(valor, tipo):
        return mascarar_documento(valor, tipo)

    @app.template_filter("data")
    def _filtro_data(valor, com_hora=True):
        if not valor:
            return "—"
        try:
            dt = datetime.fromisoformat(str(valor))
        except ValueError:
            return valor
        return dt.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")

    def _erro(codigo, titulo, mensagem):
        def handler(e):
            if request.path.startswith("/api/"):
                return jsonify({"erro": titulo}), codigo
            descricao = getattr(e, "description", None) if codigo == 400 else None
            return render_template("erro.html", codigo=codigo, titulo=titulo,
                                   mensagem=descricao or mensagem), codigo
        return handler

    app.register_error_handler(400, _erro(400, "Requisição inválida", "Não foi possível processar a requisição."))
    app.register_error_handler(403, _erro(403, "Acesso negado", "Você não tem permissão para acessar esta página."))
    app.register_error_handler(404, _erro(404, "Página não encontrada", "O endereço acessado não existe."))
    app.register_error_handler(500, _erro(500, "Erro interno", "Ocorreu um erro inesperado. Tente novamente."))

    return app


def paginar(total, pagina, por_pagina):
    """Calcula metadados de paginação."""
    paginas = max(1, -(-total // por_pagina))
    pagina = min(max(1, pagina), paginas)
    return {
        "pagina": pagina,
        "paginas": paginas,
        "total": total,
        "offset": (pagina - 1) * por_pagina,
        "limite": por_pagina,
        "tem_anterior": pagina > 1,
        "tem_proxima": pagina < paginas,
    }
