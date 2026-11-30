"""Autenticação: cadastro, login (senha, Google, Microsoft, telefone), 2FA e logout."""
import secrets
import sqlite3
import time
from datetime import datetime, timedelta

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import oauth, sms, totp
from .db import agora, get_db, registrar_log
from .security import csrf_token, login_required, url_segura
from .validators import celular_valido, normalizar_celular, validar_identidade, validar_usuario_dados

bp = Blueprint("auth", __name__, url_prefix="/auth")

# Hash usado quando o usuário não existe, para que o tempo de resposta
# seja semelhante e não revele quais usuários estão cadastrados.
_HASH_FALSO = generate_password_hash("senha-inexistente")
VALIDADE_2FA_SEGUNDOS = 300

METODOS = {"senha": "senha", "google": "Google", "microsoft": "Microsoft", "telefone": "telefone (SMS)"}


# ------------------------------------------------------------ utilidades

def _iniciar_sessao(usuario):
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario["id"]
    csrf_token()


def _bloqueado(usuario):
    """Retorna mensagem se a conta estiver temporariamente bloqueada."""
    if usuario["bloqueado_ate"] and usuario["bloqueado_ate"] > agora():
        restante = datetime.fromisoformat(usuario["bloqueado_ate"]) - datetime.now()
        minutos = max(1, int(restante.total_seconds() // 60) + 1)
        return f"Conta temporariamente bloqueada por excesso de tentativas. Tente novamente em {minutos} min."
    return None


def _registrar_falha(usuario, motivo):
    """Conta tentativa inválida e bloqueia a conta ao atingir o limite."""
    db = get_db()
    tentativas = usuario["tentativas_falhas"] + 1
    if tentativas >= current_app.config["MAX_TENTATIVAS_LOGIN"]:
        bloqueio = datetime.now() + timedelta(minutes=current_app.config["MINUTOS_BLOQUEIO"])
        db.execute("UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = ? WHERE id = ?",
                   (bloqueio.replace(microsecond=0).isoformat(sep=" "), usuario["id"]))
        db.commit()
        registrar_log("login_bloqueado", f"Conta bloqueada após {tentativas} tentativas ({motivo})", usuario["id"])
        return (f"Muitas tentativas inválidas. Conta bloqueada por "
                f"{current_app.config['MINUTOS_BLOQUEIO']} minutos.")
    db.execute("UPDATE usuarios SET tentativas_falhas = ? WHERE id = ?", (tentativas, usuario["id"]))
    db.commit()
    registrar_log("login_falhou", motivo, usuario["id"])
    return None


def concluir_login(usuario, metodo, destino=None):
    """Etapa final comum a todos os métodos de login (aplica 2FA quando ativo)."""
    if not usuario["ativo"]:
        flash("Sua conta está desativada. Entre em contato com o administrador.", "danger")
        return redirect(url_for("auth.login"))
    mensagem = _bloqueado(usuario)
    if mensagem:
        flash(mensagem, "danger")
        return redirect(url_for("auth.login"))

    destino = destino if url_segura(destino) else None
    if usuario["totp_ativo"]:
        session.clear()
        session["2fa"] = {"uid": usuario["id"], "metodo": metodo, "destino": destino, "inicio": int(time.time())}
        return redirect(url_for("auth.dois_fatores"))

    db = get_db()
    db.execute("UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = NULL, ultimo_login = ? WHERE id = ?",
               (agora(), usuario["id"]))
    db.commit()
    _iniciar_sessao(usuario)
    registrar_log("login", f"Login via {METODOS.get(metodo, metodo)}", usuario["id"])
    flash(f"Bem-vindo(a), {usuario['nome'].split()[0]}!", "success")
    return redirect(destino or url_for("index"))


def _documento_em_uso(dados, ignorar_id=None):
    db = get_db()
    erros = []
    for campo, rotulo in (("cpf", "CPF"), ("cnpj", "CNPJ")):
        if dados.get(campo) and db.execute(
            f"SELECT 1 FROM usuarios WHERE {campo} = ? AND id <> ?", (dados[campo], ignorar_id or 0)
        ).fetchone():
            erros.append(f"Este {rotulo} já está vinculado a outra conta.")
    return erros


# ----------------------------------------------------------------- login

@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.usuario:
        return redirect(url_for("index"))

    destino = request.values.get("next", "")
    if request.method == "POST":
        identificador = request.form.get("usuario", "").strip()
        senha = request.form.get("senha", "")
        usuario = get_db().execute(
            "SELECT * FROM usuarios WHERE usuario = ? OR email = ?", (identificador, identificador.lower())
        ).fetchone()

        erro = "Usuário ou senha inválidos."
        if usuario is None:
            check_password_hash(_HASH_FALSO, senha)
        elif _bloqueado(usuario):
            erro = _bloqueado(usuario)
        elif not usuario["senha_definida"] or not check_password_hash(usuario["senha_hash"], senha):
            erro = _registrar_falha(usuario, "Senha incorreta") or erro
        else:
            return concluir_login(usuario, "senha", destino)
        flash(erro, "danger")

    return render_template("auth/login.html", next=destino, provedores=oauth.provedores_disponiveis())


@bp.route("/2fa", methods=["GET", "POST"])
def dois_fatores():
    pendente = session.get("2fa")
    if not pendente or time.time() - pendente["inicio"] > VALIDADE_2FA_SEGUNDOS:
        session.pop("2fa", None)
        flash("Sua verificação expirou. Faça login novamente.", "warning")
        return redirect(url_for("auth.login"))
    db = get_db()
    usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (pendente["uid"],)).fetchone()
    if usuario is None:
        session.clear()
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip()
        mensagem = _bloqueado(usuario)
        if mensagem:
            session.clear()
            flash(mensagem, "danger")
            return redirect(url_for("auth.login"))

        passo = totp.verificar(usuario["totp_segredo"], codigo, usuario["totp_ultimo_passo"])
        usou_recuperacao = False
        if passo is not None:
            db.execute("UPDATE usuarios SET totp_ultimo_passo = ? WHERE id = ?", (passo, usuario["id"]))
            db.commit()
        else:
            linha = db.execute(
                "SELECT id FROM codigos_recuperacao WHERE usuario_id = ? AND codigo_hash = ? AND usado_em IS NULL",
                (usuario["id"], totp.hash_codigo_recuperacao(codigo)),
            ).fetchone()
            if linha:
                db.execute("UPDATE codigos_recuperacao SET usado_em = ? WHERE id = ?", (agora(), linha["id"]))
                db.commit()
                usou_recuperacao = True

        if passo is not None or usou_recuperacao:
            usuario = dict(usuario, totp_ativo=0)  # 2FA já validado nesta etapa
            resposta = concluir_login(usuario, pendente["metodo"], pendente.get("destino"))
            if usou_recuperacao:
                restantes = db.execute(
                    "SELECT COUNT(*) FROM codigos_recuperacao WHERE usuario_id = ? AND usado_em IS NULL",
                    (usuario["id"],),
                ).fetchone()[0]
                registrar_log("2fa_recuperacao", f"Código de recuperação usado ({restantes} restantes)",
                              usuario["id"])
                flash(f"Você entrou com um código de recuperação. Restam {restantes}. "
                      "Gere novos códigos em Segurança se necessário.", "warning")
            return resposta

        erro = _registrar_falha(usuario, "Código 2FA inválido")
        if erro:
            session.clear()
            flash(erro, "danger")
            return redirect(url_for("auth.login"))
        flash("Código inválido. Tente novamente.", "danger")

    return render_template("auth/dois_fatores.html")


# -------------------------------------------------------- login por SMS

@bp.route("/telefone", methods=["GET", "POST"])
def login_telefone():
    if g.usuario:
        return redirect(url_for("index"))
    if request.method == "POST":
        telefone = normalizar_celular(request.form.get("telefone"))
        if not celular_valido(telefone):
            flash("Informe um celular válido com DDD.", "danger")
        else:
            usuario = get_db().execute(
                "SELECT * FROM usuarios WHERE telefone = ? AND telefone_verificado = 1 AND ativo = 1", (telefone,)
            ).fetchone()
            try:
                if usuario:
                    sms.enviar_codigo(telefone, "login", usuario["id"])
            except sms.ErroSMS as exc:
                flash(str(exc), "warning")
            else:
                session["login_telefone"] = {"telefone": telefone, "inicio": int(time.time())}
                # Mensagem genérica: não revela se o número está cadastrado.
                flash("Se o número estiver vinculado a uma conta, você receberá um código por SMS.", "info")
                return redirect(url_for("auth.login_telefone_codigo"))
    return render_template("auth/telefone.html", etapa="numero")


@bp.route("/telefone/codigo", methods=["GET", "POST"])
def login_telefone_codigo():
    pendente = session.get("login_telefone")
    if not pendente or time.time() - pendente["inicio"] > sms.VALIDADE_MINUTOS * 60:
        session.pop("login_telefone", None)
        return redirect(url_for("auth.login_telefone"))
    telefone = pendente["telefone"]
    if request.method == "POST":
        usuario = get_db().execute(
            "SELECT * FROM usuarios WHERE telefone = ? AND telefone_verificado = 1", (telefone,)
        ).fetchone()
        if usuario and sms.verificar_codigo(telefone, "login", request.form.get("codigo"), usuario["id"]):
            session.pop("login_telefone", None)
            return concluir_login(usuario, "telefone")
        if usuario:
            erro = _registrar_falha(usuario, "Código SMS inválido")
            if erro:
                session.pop("login_telefone", None)
                flash(erro, "danger")
                return redirect(url_for("auth.login"))
        flash("Código inválido ou expirado.", "danger")
    return render_template("auth/telefone.html", etapa="codigo", telefone=telefone)


# ------------------------------------------------- Google / Microsoft

@bp.route("/oauth/<provedor>")
def oauth_iniciar(provedor):
    acao = "vincular" if request.args.get("acao") == "vincular" and g.usuario else "login"
    if not oauth.configurado(provedor):
        flash("Este método de login ainda não foi configurado pelo administrador do sistema.", "warning")
        return redirect(url_for("conta.conexoes") if acao == "vincular" else url_for("auth.login"))
    return redirect(oauth.url_autorizacao(provedor, acao))


@bp.route("/oauth/<provedor>/retorno")
def oauth_retorno(provedor):
    try:
        acao, perfil = oauth.concluir(provedor, request.args)
        nome_provedor = oauth.provedor_info(provedor)["nome"]
    except oauth.ErroOAuth as exc:
        flash(str(exc), "danger")
        return redirect(url_for("conta.conexoes") if g.usuario else url_for("auth.login"))

    db = get_db()
    vinculo = db.execute("SELECT * FROM contas_vinculadas WHERE provedor = ? AND sub = ?",
                         (provedor, perfil["sub"])).fetchone()

    if acao == "vincular":
        if not g.usuario:
            return redirect(url_for("auth.login"))
        if vinculo and vinculo["usuario_id"] != g.usuario["id"]:
            flash(f"Esta conta {nome_provedor} já está vinculada a outro usuário.", "danger")
        elif vinculo:
            flash(f"Sua conta {nome_provedor} já estava vinculada.", "info")
        else:
            try:
                db.execute("INSERT INTO contas_vinculadas (usuario_id, provedor, sub, email, criado_em) "
                           "VALUES (?, ?, ?, ?, ?)", (g.usuario["id"], provedor, perfil["sub"], perfil["email"], agora()))
                db.commit()
            except sqlite3.IntegrityError:
                flash(f"Você já possui uma conta {nome_provedor} vinculada. Remova-a antes de vincular outra.", "warning")
            else:
                registrar_log("conta_vinculada", f"{nome_provedor} ({perfil['email']})")
                flash(f"Conta {nome_provedor} vinculada! Agora você pode entrar com ela.", "success")
        return redirect(url_for("conta.conexoes"))

    if g.usuario:
        return redirect(url_for("index"))
    if vinculo:
        usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (vinculo["usuario_id"],)).fetchone()
        return concluir_login(usuario, provedor)

    if perfil["email"] and db.execute("SELECT 1 FROM usuarios WHERE email = ?", (perfil["email"],)).fetchone():
        flash(f"Já existe uma conta com o e-mail {perfil['email']}. Entre com usuário e senha e vincule "
              f"sua conta {nome_provedor} em Meu perfil → Conexões.", "warning")
        return redirect(url_for("auth.login"))

    # Primeira vez com este provedor: segue para o cadastro com os dados pré-preenchidos.
    session["oauth_pendente"] = {"provedor": provedor, "sub": perfil["sub"], "email": perfil["email"],
                                 "nome": perfil["nome"], "inicio": int(time.time())}
    flash(f"Conta {nome_provedor} conectada! Complete seu cadastro para continuar.", "info")
    return redirect(url_for("auth.registrar"))


# -------------------------------------------------------------- cadastro

@bp.route("/registrar", methods=["GET", "POST"])
def registrar():
    if g.usuario:
        return redirect(url_for("index"))

    db = get_db()
    primeiro_usuario = db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
    if not current_app.config["PERMITIR_REGISTRO"] and not primeiro_usuario:
        flash("O cadastro público está desativado. Solicite acesso a um administrador.", "warning")
        return redirect(url_for("auth.login"))

    social = session.get("oauth_pendente")
    if social and time.time() - social["inicio"] > 1800:
        session.pop("oauth_pendente", None)
        social = None
    if request.args.get("cancelar_social"):
        session.pop("oauth_pendente", None)
        return redirect(url_for("auth.registrar"))

    form = {"tipo_pessoa": "PF", "nome": social["nome"] if social else "", "email": social["email"] if social else ""}
    if request.method == "POST":
        form = request.form.to_dict()
        if social and social["email"]:
            form["email"] = social["email"]
        identidade, erros = validar_identidade(form)
        usuario = form.get("usuario", "").strip()
        email = form.get("email", "").strip().lower()
        senha = form.get("senha", "")
        erros += validar_usuario_dados(identidade["nome"], usuario, email, senha,
                                       form.get("confirmar_senha", ""), exigir_senha=not social)
        if not form.get("termos"):
            erros.append("Você precisa aceitar os termos de uso e declarar ser maior de 18 anos.")
        if not erros:
            erros += _documento_em_uso(identidade)

        if not erros:
            papel = "admin" if primeiro_usuario else "usuario"
            senha_hash = generate_password_hash(senha if senha else secrets.token_urlsafe(32))
            try:
                cur = db.execute(
                    "INSERT INTO usuarios (nome, usuario, email, senha_hash, senha_definida, papel, criado_em, "
                    "tipo_pessoa, data_nascimento, cpf, rg, cnpj, razao_social, telefone, cadastro_completo) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
                    (identidade["nome"], usuario, email, senha_hash, 1 if senha else 0, papel, agora(),
                     identidade["tipo_pessoa"], identidade["data_nascimento"], identidade["cpf"], identidade["rg"],
                     identidade["cnpj"], identidade["razao_social"], identidade["telefone"]),
                )
                if social:
                    db.execute("INSERT INTO contas_vinculadas (usuario_id, provedor, sub, email, criado_em) "
                               "VALUES (?, ?, ?, ?, ?)",
                               (cur.lastrowid, social["provedor"], social["sub"], social["email"], agora()))
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                erros.append("Este usuário, e-mail ou documento já está cadastrado.")
            else:
                uid = cur.lastrowid
                origem = f" via {oauth.provedor_info(social['provedor'])['nome']}" if social else ""
                registrar_log("usuario_registrado", f"Novo usuário '{usuario}' ({papel}, "
                                                    f"{identidade['tipo_pessoa']}){origem}", uid)
                if papel == "admin":
                    flash("Conta criada! Como primeiro usuário, você é o administrador do sistema.", "success")
                if social:
                    session.pop("oauth_pendente", None)
                    novo = db.execute("SELECT * FROM usuarios WHERE id = ?", (uid,)).fetchone()
                    return concluir_login(novo, social["provedor"])
                if papel != "admin":
                    flash("Conta criada com sucesso! Faça login para continuar.", "success")
                return redirect(url_for("auth.login"))

        for erro in erros:
            flash(erro, "danger")

    social_info = oauth.provedor_info(social["provedor"]) if social else None
    return render_template("auth/registrar.html", form=form, primeiro_usuario=primeiro_usuario,
                           social=social, social_info=social_info, provedores=oauth.provedores_disponiveis())


@bp.route("/completar-cadastro", methods=["GET", "POST"])
@login_required
def completar_cadastro():
    """Contas antigas ou criadas pelo administrador precisam informar os documentos."""
    if g.usuario["cadastro_completo"]:
        return redirect(url_for("index"))
    form = dict(g.usuario)
    if request.method == "POST":
        form = request.form.to_dict()
        identidade, erros = validar_identidade(form)
        if not form.get("termos"):
            erros.append("Você precisa aceitar os termos de uso e declarar ser maior de 18 anos.")
        if not erros:
            erros += _documento_em_uso(identidade, ignorar_id=g.usuario["id"])
        if not erros:
            db = get_db()
            telefone_mudou = identidade["telefone"] != g.usuario["telefone"]
            db.execute(
                "UPDATE usuarios SET nome=?, tipo_pessoa=?, data_nascimento=?, cpf=?, rg=?, cnpj=?, razao_social=?, "
                "telefone=?, telefone_verificado=?, cadastro_completo=1 WHERE id=?",
                (identidade["nome"], identidade["tipo_pessoa"], identidade["data_nascimento"], identidade["cpf"],
                 identidade["rg"], identidade["cnpj"], identidade["razao_social"], identidade["telefone"],
                 0 if telefone_mudou else g.usuario["telefone_verificado"], g.usuario["id"]),
            )
            db.commit()
            registrar_log("cadastro_completado", f"Documentos informados ({identidade['tipo_pessoa']})")
            flash("Cadastro concluído! Obrigado.", "success")
            return redirect(url_for("index"))
        for erro in erros:
            flash(erro, "danger")
    return render_template("auth/completar.html", form=form)


@bp.route("/logout", methods=["POST"])
def logout():
    if g.usuario:
        registrar_log("logout", "Logout realizado")
    session.clear()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("auth.login"))
