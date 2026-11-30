"""Autenticação: login, cadastro de usuário, logout e perfil."""
import sqlite3
from datetime import datetime, timedelta

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import agora, get_db, registrar_log
from .security import csrf_token, login_required, url_segura
from .validators import email_valido, validar_senha, validar_usuario_dados

bp = Blueprint("auth", __name__, url_prefix="/auth")

# Hash usado quando o usuário não existe, para que o tempo de resposta
# seja semelhante e não revele quais usuários estão cadastrados.
_HASH_FALSO = generate_password_hash("senha-inexistente")


def _iniciar_sessao(usuario):
    session.clear()
    session.permanent = True
    session["usuario_id"] = usuario["id"]
    csrf_token()


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.usuario:
        return redirect(url_for("index"))

    destino = request.values.get("next", "")
    if request.method == "POST":
        identificador = request.form.get("usuario", "").strip()
        senha = request.form.get("senha", "")
        db = get_db()
        usuario = db.execute(
            "SELECT * FROM usuarios WHERE usuario = ? OR email = ?",
            (identificador, identificador.lower()),
        ).fetchone()

        erro = "Usuário ou senha inválidos."
        if usuario is None:
            check_password_hash(_HASH_FALSO, senha)
        elif usuario["bloqueado_ate"] and usuario["bloqueado_ate"] > agora():
            restante = datetime.fromisoformat(usuario["bloqueado_ate"]) - datetime.now()
            minutos = max(1, int(restante.total_seconds() // 60) + 1)
            erro = f"Conta temporariamente bloqueada por excesso de tentativas. Tente novamente em {minutos} min."
        elif not check_password_hash(usuario["senha_hash"], senha):
            tentativas = usuario["tentativas_falhas"] + 1
            if tentativas >= current_app.config["MAX_TENTATIVAS_LOGIN"]:
                bloqueio = (datetime.now() + timedelta(minutes=current_app.config["MINUTOS_BLOQUEIO"]))
                db.execute(
                    "UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = ? WHERE id = ?",
                    (bloqueio.replace(microsecond=0).isoformat(sep=" "), usuario["id"]),
                )
                db.commit()
                registrar_log("login_bloqueado", f"Conta bloqueada após {tentativas} tentativas", usuario["id"])
                erro = (f"Muitas tentativas inválidas. Conta bloqueada por "
                        f"{current_app.config['MINUTOS_BLOQUEIO']} minutos.")
            else:
                db.execute("UPDATE usuarios SET tentativas_falhas = ? WHERE id = ?", (tentativas, usuario["id"]))
                db.commit()
                registrar_log("login_falhou", "Senha incorreta", usuario["id"])
        elif not usuario["ativo"]:
            erro = "Sua conta está desativada. Entre em contato com o administrador."
        else:
            db.execute(
                "UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = NULL, ultimo_login = ? WHERE id = ?",
                (agora(), usuario["id"]),
            )
            db.commit()
            _iniciar_sessao(usuario)
            registrar_log("login", "Login realizado", usuario["id"])
            flash(f"Bem-vindo(a), {usuario['nome'].split()[0]}!", "success")
            return redirect(destino if url_segura(destino) else url_for("index"))

        flash(erro, "danger")

    return render_template("auth/login.html", next=destino)


@bp.route("/registrar", methods=["GET", "POST"])
def registrar():
    if g.usuario:
        return redirect(url_for("index"))

    db = get_db()
    primeiro_usuario = db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0
    if not current_app.config["PERMITIR_REGISTRO"] and not primeiro_usuario:
        flash("O cadastro público está desativado. Solicite acesso a um administrador.", "warning")
        return redirect(url_for("auth.login"))

    form = {}
    if request.method == "POST":
        form = request.form
        nome = form.get("nome", "").strip()
        usuario = form.get("usuario", "").strip()
        email = form.get("email", "").strip().lower()
        senha = form.get("senha", "")
        erros = validar_usuario_dados(nome, usuario, email, senha, form.get("confirmar_senha", ""))
        if not form.get("termos"):
            erros.append("Você precisa aceitar os termos de uso.")

        if not erros:
            papel = "admin" if primeiro_usuario else "usuario"
            try:
                cur = db.execute(
                    "INSERT INTO usuarios (nome, usuario, email, senha_hash, papel, criado_em) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (nome, usuario, email, generate_password_hash(senha), papel, agora()),
                )
                db.commit()
            except sqlite3.IntegrityError:
                erros.append("Este usuário ou e-mail já está cadastrado.")
            else:
                registrar_log("usuario_registrado", f"Novo usuário '{usuario}' ({papel})", cur.lastrowid)
                if papel == "admin":
                    flash("Conta criada! Como primeiro usuário, você é o administrador do sistema.", "success")
                else:
                    flash("Conta criada com sucesso! Faça login para continuar.", "success")
                return redirect(url_for("auth.login"))

        for erro in erros:
            flash(erro, "danger")

    return render_template("auth/registrar.html", form=form, primeiro_usuario=primeiro_usuario)


@bp.route("/logout", methods=["POST"])
def logout():
    if g.usuario:
        registrar_log("logout", "Logout realizado")
    session.clear()
    flash("Você saiu do sistema.", "info")
    return redirect(url_for("auth.login"))


@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    db = get_db()
    if request.method == "POST":
        acao = request.form.get("acao")
        if acao == "dados":
            nome = request.form.get("nome", "").strip()
            email = request.form.get("email", "").strip().lower()
            if len(nome) < 3 or not email_valido(email):
                flash("Informe nome (mín. 3 caracteres) e e-mail válidos.", "danger")
            else:
                try:
                    db.execute("UPDATE usuarios SET nome = ?, email = ? WHERE id = ?", (nome, email, g.usuario["id"]))
                    db.commit()
                except sqlite3.IntegrityError:
                    flash("Este e-mail já está em uso por outra conta.", "danger")
                else:
                    registrar_log("perfil_atualizado", "Dados do perfil alterados")
                    flash("Perfil atualizado.", "success")
                    return redirect(url_for("auth.perfil"))

        elif acao == "senha":
            atual = request.form.get("senha_atual", "")
            nova = request.form.get("nova_senha", "")
            confirmar = request.form.get("confirmar_senha", "")
            erros = []
            if not check_password_hash(g.usuario["senha_hash"], atual):
                erros.append("Senha atual incorreta.")
            erros += validar_senha(nova)
            if nova != confirmar:
                erros.append("As senhas não conferem.")
            if not erros:
                db.execute("UPDATE usuarios SET senha_hash = ? WHERE id = ?",
                           (generate_password_hash(nova), g.usuario["id"]))
                db.commit()
                registrar_log("senha_alterada", "Senha alterada pelo próprio usuário")
                flash("Senha alterada com sucesso.", "success")
                return redirect(url_for("auth.perfil"))
            for erro in erros:
                flash(erro, "danger")

    total_clientes = db.execute(
        "SELECT COUNT(*) FROM clientes WHERE criado_por = ?", (g.usuario["id"],)
    ).fetchone()[0]
    return render_template("auth/perfil.html", total_clientes=total_clientes)
