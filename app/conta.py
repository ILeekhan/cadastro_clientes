"""Área "Minha conta": perfil, segurança (senha e 2FA), conexões e tokens de acesso."""
import hashlib
import secrets
import sqlite3
from datetime import datetime, timedelta

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import oauth, sms, totp
from .db import agora, get_db, registrar_log
from .security import login_required
from .validators import (celular_valido, email_valido, nome_completo_valido, normalizar_celular,
                         normalizar_nome, validar_senha)

bp = Blueprint("conta", __name__, url_prefix="/conta")

VALIDADES_TOKEN = {"30": "30 dias", "90": "90 dias", "365": "1 ano", "0": "Sem expiração"}
PREFIXO_TOKEN = "cc_"


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _metodos_login(usuario_id=None):
    """Quantos métodos de entrada a conta possui (senha, provedores, telefone)."""
    db = get_db()
    u = db.execute("SELECT senha_definida, telefone_verificado FROM usuarios WHERE id = ?",
                   (usuario_id or g.usuario["id"],)).fetchone()
    vinculos = db.execute("SELECT COUNT(*) FROM contas_vinculadas WHERE usuario_id = ?",
                          (usuario_id or g.usuario["id"],)).fetchone()[0]
    return int(u["senha_definida"]) + int(u["telefone_verificado"]) + vinculos


# ----------------------------------------------------------------- perfil

@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    db = get_db()
    if request.method == "POST":
        nome = normalizar_nome(request.form.get("nome"))
        email = request.form.get("email", "").strip().lower()
        if not nome_completo_valido(nome):
            flash("Informe o nome completo (nome e sobrenome).", "danger")
        elif not email_valido(email):
            flash("Informe um e-mail válido.", "danger")
        else:
            try:
                db.execute("UPDATE usuarios SET nome = ?, email = ? WHERE id = ?", (nome, email, g.usuario["id"]))
                db.commit()
            except sqlite3.IntegrityError:
                flash("Este e-mail já está em uso por outra conta.", "danger")
            else:
                registrar_log("perfil_atualizado", "Dados do perfil alterados")
                flash("Perfil atualizado.", "success")
                return redirect(url_for("conta.perfil"))

    total_clientes = db.execute("SELECT COUNT(*) FROM clientes WHERE criado_por = ?",
                                (g.usuario["id"],)).fetchone()[0]
    return render_template("conta/perfil.html", total_clientes=total_clientes)


# --------------------------------------------------------------- segurança

@bp.route("/seguranca", methods=["GET", "POST"])
@login_required
def seguranca():
    db = get_db()
    if request.method == "POST":
        atual = request.form.get("senha_atual", "")
        nova = request.form.get("nova_senha", "")
        erros = []
        if g.usuario["senha_definida"] and not check_password_hash(g.usuario["senha_hash"], atual):
            erros.append("Senha atual incorreta.")
        erros += validar_senha(nova)
        if nova != request.form.get("confirmar_senha", ""):
            erros.append("As senhas não conferem.")
        if not erros:
            db.execute("UPDATE usuarios SET senha_hash = ?, senha_definida = 1 WHERE id = ?",
                       (generate_password_hash(nova), g.usuario["id"]))
            db.commit()
            registrar_log("senha_alterada", "Senha definida/alterada pelo próprio usuário")
            flash("Senha salva com sucesso.", "success")
            return redirect(url_for("conta.seguranca"))
        for erro in erros:
            flash(erro, "danger")

    restantes = db.execute("SELECT COUNT(*) FROM codigos_recuperacao WHERE usuario_id = ? AND usado_em IS NULL",
                           (g.usuario["id"],)).fetchone()[0]
    sessoes = db.execute(
        "SELECT acao, detalhes, ip, criado_em FROM logs WHERE usuario_id = ? AND acao IN "
        "('login', 'login_falhou', 'login_bloqueado', '2fa_recuperacao') ORDER BY id DESC LIMIT 8",
        (g.usuario["id"],),
    ).fetchall()
    return render_template("conta/seguranca.html", codigos_restantes=restantes, sessoes=sessoes)


def _confirmar_identidade():
    """Exige senha (ou código 2FA, para contas sem senha) antes de ações sensíveis."""
    senha = request.form.get("senha", "")
    codigo = request.form.get("codigo", "")
    if g.usuario["senha_definida"] and senha and check_password_hash(g.usuario["senha_hash"], senha):
        return True
    if g.usuario["totp_ativo"] and codigo:
        passo = totp.verificar(g.usuario["totp_segredo"], codigo, g.usuario["totp_ultimo_passo"])
        if passo is not None:
            db = get_db()
            db.execute("UPDATE usuarios SET totp_ultimo_passo = ? WHERE id = ?", (passo, g.usuario["id"]))
            db.commit()
            return True
    return False


def _gerar_codigos(usuario_id):
    db = get_db()
    codigos = totp.gerar_codigos_recuperacao()
    db.execute("DELETE FROM codigos_recuperacao WHERE usuario_id = ?", (usuario_id,))
    db.executemany("INSERT INTO codigos_recuperacao (usuario_id, codigo_hash) VALUES (?, ?)",
                   [(usuario_id, totp.hash_codigo_recuperacao(c)) for c in codigos])
    db.commit()
    return codigos


@bp.route("/2fa/ativar", methods=["GET", "POST"])
@login_required
def ativar_2fa():
    if g.usuario["totp_ativo"]:
        flash("A verificação em duas etapas já está ativa.", "info")
        return redirect(url_for("conta.seguranca"))
    db = get_db()
    segredo = g.usuario["totp_segredo"]
    if not segredo or request.args.get("novo"):
        segredo = totp.gerar_segredo()
        db.execute("UPDATE usuarios SET totp_segredo = ? WHERE id = ?", (segredo, g.usuario["id"]))
        db.commit()

    if request.method == "POST":
        passo = totp.verificar(segredo, request.form.get("codigo"))
        if passo is None:
            flash("Código inválido. Confira o horário do seu celular e tente novamente.", "danger")
        else:
            db.execute("UPDATE usuarios SET totp_ativo = 1, totp_ultimo_passo = ? WHERE id = ?",
                       (passo, g.usuario["id"]))
            db.commit()
            codigos = _gerar_codigos(g.usuario["id"])
            registrar_log("2fa_ativado", "Verificação em duas etapas ativada")
            flash("Verificação em duas etapas ativada! Guarde seus códigos de recuperação.", "success")
            return render_template("conta/codigos_recuperacao.html", codigos=codigos)

    uri = totp.uri_provisionamento(segredo, g.usuario["email"])
    segredo_formatado = " ".join(segredo[i:i + 4] for i in range(0, len(segredo), 4))
    return render_template("conta/ativar_2fa.html", qr=totp.qr_code_svg(uri), segredo=segredo_formatado)


@bp.route("/2fa/desativar", methods=["POST"])
@login_required
def desativar_2fa():
    if not _confirmar_identidade():
        flash("Confirmação inválida: informe sua senha ou um código do autenticador.", "danger")
        return redirect(url_for("conta.seguranca"))
    db = get_db()
    db.execute("UPDATE usuarios SET totp_ativo = 0, totp_segredo = NULL, totp_ultimo_passo = NULL WHERE id = ?",
               (g.usuario["id"],))
    db.execute("DELETE FROM codigos_recuperacao WHERE usuario_id = ?", (g.usuario["id"],))
    db.commit()
    registrar_log("2fa_desativado", "Verificação em duas etapas desativada pelo usuário")
    flash("Verificação em duas etapas desativada.", "warning")
    return redirect(url_for("conta.seguranca"))


@bp.route("/2fa/codigos", methods=["POST"])
@login_required
def novos_codigos():
    if not g.usuario["totp_ativo"]:
        abort(400)
    if not _confirmar_identidade():
        flash("Confirmação inválida: informe sua senha ou um código do autenticador.", "danger")
        return redirect(url_for("conta.seguranca"))
    codigos = _gerar_codigos(g.usuario["id"])
    registrar_log("2fa_codigos", "Novos códigos de recuperação gerados")
    return render_template("conta/codigos_recuperacao.html", codigos=codigos)


# ---------------------------------------------------------------- conexões

@bp.route("/conexoes")
@login_required
def conexoes():
    vinculos = {v["provedor"]: v for v in get_db().execute(
        "SELECT * FROM contas_vinculadas WHERE usuario_id = ?", (g.usuario["id"],))}
    return render_template("conta/conexoes.html", provedores=oauth.provedores_disponiveis(), vinculos=vinculos,
                           aguardando=session.get("verificar_telefone"))


@bp.route("/conexoes/<provedor>/remover", methods=["POST"])
@login_required
def remover_conexao(provedor):
    db = get_db()
    if _metodos_login() <= 1:
        flash("Este é o único jeito de entrar na sua conta. Defina uma senha ou conecte outro método antes.",
              "warning")
        return redirect(url_for("conta.conexoes"))
    cur = db.execute("DELETE FROM contas_vinculadas WHERE usuario_id = ? AND provedor = ?",
                     (g.usuario["id"], provedor))
    db.commit()
    if cur.rowcount:
        registrar_log("conta_desvinculada", oauth.provedor_info(provedor)["nome"])
        flash("Conta desvinculada.", "success")
    return redirect(url_for("conta.conexoes"))


@bp.route("/telefone", methods=["POST"])
@login_required
def telefone_enviar():
    telefone = normalizar_celular(request.form.get("telefone"))
    if not celular_valido(telefone):
        flash("Informe um celular válido com DDD (ex.: 11 98765-4321).", "danger")
        return redirect(url_for("conta.conexoes"))
    em_uso = get_db().execute("SELECT 1 FROM usuarios WHERE telefone = ? AND telefone_verificado = 1 AND id <> ?",
                              (telefone, g.usuario["id"])).fetchone()
    if em_uso:
        flash("Este número já está vinculado a outra conta.", "danger")
        return redirect(url_for("conta.conexoes"))
    try:
        sms.enviar_codigo(telefone, "vincular", g.usuario["id"])
    except sms.ErroSMS as exc:
        flash(str(exc), "warning")
    else:
        session["verificar_telefone"] = telefone
        flash("Enviamos um código por SMS. Digite-o abaixo para confirmar o número.", "info")
    return redirect(url_for("conta.conexoes"))


@bp.route("/telefone/confirmar", methods=["POST"])
@login_required
def telefone_confirmar():
    telefone = session.get("verificar_telefone")
    if not telefone:
        return redirect(url_for("conta.conexoes"))
    if sms.verificar_codigo(telefone, "vincular", request.form.get("codigo"), g.usuario["id"]):
        db = get_db()
        try:
            db.execute("UPDATE usuarios SET telefone = ?, telefone_verificado = 1 WHERE id = ?",
                       (telefone, g.usuario["id"]))
            db.commit()
        except sqlite3.IntegrityError:
            flash("Este número já está vinculado a outra conta.", "danger")
        else:
            session.pop("verificar_telefone", None)
            registrar_log("telefone_verificado", f"Celular final {telefone[-4:]} verificado")
            flash("Celular verificado! Agora você pode entrar com ele por SMS.", "success")
    else:
        flash("Código inválido ou expirado.", "danger")
    return redirect(url_for("conta.conexoes"))


@bp.route("/telefone/remover", methods=["POST"])
@login_required
def telefone_remover():
    session.pop("verificar_telefone", None)
    if g.usuario["telefone_verificado"] and _metodos_login() <= 1:
        flash("Este é o único jeito de entrar na sua conta. Defina uma senha ou conecte outro método antes.",
              "warning")
        return redirect(url_for("conta.conexoes"))
    db = get_db()
    db.execute("UPDATE usuarios SET telefone_verificado = 0 WHERE id = ?", (g.usuario["id"],))
    db.commit()
    registrar_log("telefone_removido", "Login por celular desativado")
    flash("Login por celular removido.", "success")
    return redirect(url_for("conta.conexoes"))


# ---------------------------------------------------------- tokens de API

@bp.route("/tokens", methods=["GET", "POST"])
@login_required
def tokens():
    db = get_db()
    novo_token = None
    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        escopo = request.form.get("escopo") if request.form.get("escopo") in ("leitura", "escrita") else "leitura"
        validade = request.form.get("validade", "90")
        ativos = db.execute("SELECT COUNT(*) FROM tokens_api WHERE usuario_id = ? AND revogado = 0",
                            (g.usuario["id"],)).fetchone()[0]
        if not 3 <= len(nome) <= 60:
            flash("Dê um nome ao token (3 a 60 caracteres), ex.: “Integração ERP”.", "danger")
        elif validade not in VALIDADES_TOKEN:
            flash("Validade inválida.", "danger")
        elif ativos >= 10:
            flash("Limite de 10 tokens ativos atingido. Revogue algum antes de criar outro.", "warning")
        else:
            novo_token = PREFIXO_TOKEN + secrets.token_urlsafe(32)
            expira = None
            if validade != "0":
                expira = (datetime.now() + timedelta(days=int(validade))).replace(microsecond=0).isoformat(sep=" ")
            db.execute(
                "INSERT INTO tokens_api (usuario_id, nome, token_hash, prefixo, escopo, criado_em, expira_em) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (g.usuario["id"], nome, hash_token(novo_token), novo_token[:10], escopo, agora(), expira),
            )
            db.commit()
            registrar_log("token_criado", f"Token '{nome}' ({escopo})")
            flash("Token criado! Copie agora: por segurança ele não será exibido novamente.", "success")

    lista = db.execute("SELECT * FROM tokens_api WHERE usuario_id = ? ORDER BY revogado, id DESC",
                       (g.usuario["id"],)).fetchall()
    return render_template("conta/tokens.html", tokens=lista, novo_token=novo_token,
                           validades=VALIDADES_TOKEN, agora=agora())


@bp.route("/tokens/<int:token_id>/revogar", methods=["POST"])
@login_required
def revogar_token(token_id):
    db = get_db()
    cur = db.execute("UPDATE tokens_api SET revogado = 1 WHERE id = ? AND usuario_id = ?",
                     (token_id, g.usuario["id"]))
    db.commit()
    if not cur.rowcount:
        abort(404)
    registrar_log("token_revogado", f"Token #{token_id}")
    flash("Token revogado. Aplicações que o usavam perderão o acesso imediatamente.", "success")
    return redirect(url_for("conta.tokens"))
