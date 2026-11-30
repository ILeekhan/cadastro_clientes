"""Área administrativa: painel, gestão de usuários e auditoria."""
import sqlite3
from datetime import date, timedelta

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from .db import agora, get_db, registrar_log
from .security import admin_required
from .validators import validar_usuario_dados

bp = Blueprint("admin", __name__, url_prefix="/admin")

ACOES_LOG = {
    "login": "Login",
    "logout": "Logout",
    "login_falhou": "Falha de login",
    "login_bloqueado": "Conta bloqueada",
    "usuario_registrado": "Usuário registrado",
    "usuario_criado": "Usuário criado (admin)",
    "usuario_atualizado": "Usuário atualizado",
    "usuario_status": "Status alterado",
    "usuario_desbloqueado": "Usuário desbloqueado",
    "usuario_excluido": "Usuário excluído",
    "perfil_atualizado": "Perfil atualizado",
    "senha_alterada": "Senha alterada",
    "cliente_criado": "Cliente criado",
    "cliente_atualizado": "Cliente atualizado",
    "cliente_excluido": "Cliente excluído",
    "clientes_exportados": "Exportação CSV",
    "cadastro_completado": "Cadastro completado",
    "conta_vinculada": "Conta vinculada",
    "conta_desvinculada": "Conta desvinculada",
    "telefone_verificado": "Celular verificado",
    "telefone_removido": "Celular removido",
    "2fa_ativado": "2FA ativado",
    "2fa_desativado": "2FA desativado",
    "2fa_codigos": "Códigos 2FA gerados",
    "2fa_recuperacao": "Login c/ código de recuperação",
    "2fa_redefinido": "2FA redefinido (admin)",
    "token_criado": "Token criado",
    "token_revogado": "Token revogado",
    "tokens_revogados_admin": "Tokens revogados (admin)",
}


@bp.app_template_filter("acao_log")
def _acao_log(acao):
    return ACOES_LOG.get(acao, acao)


def _obter_usuario(usuario_id):
    usuario = get_db().execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,)).fetchone()
    if usuario is None:
        abort(404)
    return usuario


def _admins_ativos(excluindo_id=None):
    return get_db().execute(
        "SELECT COUNT(*) FROM usuarios WHERE papel = 'admin' AND ativo = 1 AND id <> ?",
        (excluindo_id or 0,),
    ).fetchone()[0]


@bp.route("/")
@admin_required
def painel():
    db = get_db()
    hoje = date.today().isoformat()
    stats = {
        "usuarios": db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0],
        "ativos": db.execute("SELECT COUNT(*) FROM usuarios WHERE ativo = 1").fetchone()[0],
        "admins": db.execute("SELECT COUNT(*) FROM usuarios WHERE papel = 'admin'").fetchone()[0],
        "clientes": db.execute("SELECT COUNT(*) FROM clientes").fetchone()[0],
        "logins_hoje": db.execute(
            "SELECT COUNT(*) FROM logs WHERE acao = 'login' AND criado_em >= ?", (hoje,)
        ).fetchone()[0],
        "com_2fa": db.execute("SELECT COUNT(*) FROM usuarios WHERE totp_ativo = 1").fetchone()[0],
        "tokens": db.execute(
            "SELECT COUNT(*) FROM tokens_api WHERE revogado = 0 AND (expira_em IS NULL OR expira_em > ?)", (agora(),)
        ).fetchone()[0],
        "falhas_hoje": db.execute(
            "SELECT COUNT(*) FROM logs WHERE acao IN ('login_falhou', 'login_bloqueado') AND criado_em >= ?", (hoje,)
        ).fetchone()[0],
    }

    # Novos clientes por dia nos últimos 7 dias
    inicio = date.today() - timedelta(days=6)
    contagem = {
        row["dia"]: row["qtd"]
        for row in db.execute(
            "SELECT substr(criado_em, 1, 10) AS dia, COUNT(*) AS qtd FROM clientes "
            "WHERE criado_em >= ? GROUP BY dia", (inicio.isoformat(),)
        )
    }
    serie = []
    for i in range(7):
        dia = inicio + timedelta(days=i)
        serie.append({"rotulo": dia.strftime("%d/%m"), "qtd": contagem.get(dia.isoformat(), 0)})
    maximo = max((p["qtd"] for p in serie), default=0) or 1

    ranking = db.execute(
        "SELECT u.nome, u.usuario, COUNT(c.id) AS qtd FROM usuarios u "
        "LEFT JOIN clientes c ON c.criado_por = u.id GROUP BY u.id ORDER BY qtd DESC, u.nome LIMIT 5"
    ).fetchall()
    logs = db.execute(
        "SELECT l.*, u.usuario FROM logs l LEFT JOIN usuarios u ON u.id = l.usuario_id "
        "ORDER BY l.id DESC LIMIT 8"
    ).fetchall()
    return render_template("admin/painel.html", stats=stats, serie=serie, maximo=maximo,
                           ranking=ranking, logs=logs)


@bp.route("/usuarios")
@admin_required
def usuarios():
    from . import paginar

    db = get_db()
    termo = request.args.get("q", "").strip()
    papel = request.args.get("papel", "")
    where, params = [], []
    if termo:
        where.append("(nome LIKE ? OR usuario LIKE ? OR email LIKE ?)")
        params += [f"%{termo}%"] * 3
    if papel in ("admin", "usuario"):
        where.append("papel = ?")
        params.append(papel)
    clausula = ("WHERE " + " AND ".join(where)) if where else ""
    total = db.execute(f"SELECT COUNT(*) FROM usuarios {clausula}", params).fetchone()[0]
    pag = paginar(total, request.args.get("pagina", 1, type=int), current_app.config["ITENS_POR_PAGINA"])
    lista = db.execute(
        f"SELECT u.*, (SELECT COUNT(*) FROM clientes c WHERE c.criado_por = u.id) AS total_clientes, "
        f"(SELECT group_concat(provedor) FROM contas_vinculadas v WHERE v.usuario_id = u.id) AS provedores "
        f"FROM usuarios u {clausula} ORDER BY u.nome COLLATE NOCASE LIMIT ? OFFSET ?",
        [*params, pag["limite"], pag["offset"]],
    ).fetchall()
    return render_template("admin/usuarios.html", usuarios=lista, pag=pag,
                           filtros={"q": termo, "papel": papel}, agora=agora())


@bp.route("/usuarios/novo", methods=["GET", "POST"])
@admin_required
def novo_usuario():
    form = {"papel": "usuario", "ativo": "1"}
    if request.method == "POST":
        form = request.form
        nome = form.get("nome", "").strip()
        usuario = form.get("usuario", "").strip()
        email = form.get("email", "").strip().lower()
        papel = form.get("papel") if form.get("papel") in ("admin", "usuario") else "usuario"
        senha = form.get("senha", "")
        erros = validar_usuario_dados(nome, usuario, email, senha, form.get("confirmar_senha", ""))
        if not erros:
            db = get_db()
            try:
                cur = db.execute(
                    "INSERT INTO usuarios (nome, usuario, email, senha_hash, papel, ativo, criado_em) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (nome, usuario, email, generate_password_hash(senha), papel,
                     1 if form.get("ativo") else 0, agora()),
                )
                db.commit()
            except sqlite3.IntegrityError:
                erros.append("Este usuário ou e-mail já está cadastrado.")
            else:
                registrar_log("usuario_criado", f"Usuário #{cur.lastrowid} '{usuario}' ({papel})")
                flash(f"Usuário “{usuario}” criado com sucesso.", "success")
                return redirect(url_for("admin.usuarios"))
        for erro in erros:
            flash(erro, "danger")
    return render_template("admin/usuario_form.html", form=form, editando=False)


@bp.route("/usuarios/<int:usuario_id>/editar", methods=["GET", "POST"])
@admin_required
def editar_usuario(usuario_id):
    alvo = _obter_usuario(usuario_id)
    form = dict(alvo)
    proprio = alvo["id"] == g.usuario["id"]
    if request.method == "POST":
        form = request.form.to_dict()
        nome = form.get("nome", "").strip()
        usuario = form.get("usuario", "").strip()
        email = form.get("email", "").strip().lower()
        papel = form.get("papel") if form.get("papel") in ("admin", "usuario") else alvo["papel"]
        ativo = 1 if form.get("ativo") else 0
        senha = form.get("senha", "")
        erros = validar_usuario_dados(nome, usuario, email, senha, form.get("confirmar_senha", ""),
                                      exigir_senha=False)
        if proprio and (papel != "admin" or not ativo):
            erros.append("Você não pode remover seu próprio acesso de administrador nem desativar sua conta.")
        if alvo["papel"] == "admin" and (papel != "admin" or not ativo) and _admins_ativos(alvo["id"]) == 0:
            erros.append("O sistema precisa de pelo menos um administrador ativo.")
        if not erros:
            db = get_db()
            try:
                db.execute(
                    "UPDATE usuarios SET nome=?, usuario=?, email=?, papel=?, ativo=? WHERE id=?",
                    (nome, usuario, email, papel, ativo, usuario_id),
                )
                if senha:
                    db.execute(
                        "UPDATE usuarios SET senha_hash=?, senha_definida=1, tentativas_falhas=0, bloqueado_ate=NULL WHERE id=?",
                        (generate_password_hash(senha), usuario_id),
                    )
                db.commit()
            except sqlite3.IntegrityError:
                db.rollback()
                erros.append("Este usuário ou e-mail já está em uso.")
            else:
                detalhe = f"Usuário #{usuario_id} '{usuario}' (papel={papel}, ativo={ativo})"
                if senha:
                    detalhe += " — senha redefinida"
                registrar_log("usuario_atualizado", detalhe)
                flash("Usuário atualizado com sucesso.", "success")
                return redirect(url_for("admin.usuarios"))
        for erro in erros:
            flash(erro, "danger")
        form["id"] = usuario_id
    tokens_ativos = get_db().execute(
        "SELECT COUNT(*) FROM tokens_api WHERE usuario_id = ? AND revogado = 0", (usuario_id,)
    ).fetchone()[0]
    vinculos = get_db().execute("SELECT provedor, email FROM contas_vinculadas WHERE usuario_id = ?",
                                (usuario_id,)).fetchall()
    return render_template("admin/usuario_form.html", form=form, editando=True, proprio=proprio, alvo=alvo,
                           tokens_ativos=tokens_ativos, vinculos=vinculos)


@bp.route("/usuarios/<int:usuario_id>/redefinir-2fa", methods=["POST"])
@admin_required
def redefinir_2fa(usuario_id):
    """Para quando o usuário perde o celular e os códigos de recuperação."""
    alvo = _obter_usuario(usuario_id)
    db = get_db()
    db.execute("UPDATE usuarios SET totp_ativo = 0, totp_segredo = NULL, totp_ultimo_passo = NULL WHERE id = ?",
               (usuario_id,))
    db.execute("DELETE FROM codigos_recuperacao WHERE usuario_id = ?", (usuario_id,))
    db.commit()
    registrar_log("2fa_redefinido", f"Usuário #{usuario_id} '{alvo['usuario']}'")
    flash(f"Verificação em duas etapas de “{alvo['usuario']}” redefinida. Oriente o usuário a ativá-la novamente.",
          "success")
    return redirect(url_for("admin.editar_usuario", usuario_id=usuario_id))


@bp.route("/usuarios/<int:usuario_id>/revogar-tokens", methods=["POST"])
@admin_required
def revogar_tokens(usuario_id):
    alvo = _obter_usuario(usuario_id)
    db = get_db()
    cur = db.execute("UPDATE tokens_api SET revogado = 1 WHERE usuario_id = ? AND revogado = 0", (usuario_id,))
    db.commit()
    registrar_log("tokens_revogados_admin", f"{cur.rowcount} token(s) de '{alvo['usuario']}'")
    flash(f"{cur.rowcount} token(s) de “{alvo['usuario']}” revogado(s).", "success")
    return redirect(url_for("admin.editar_usuario", usuario_id=usuario_id))


@bp.route("/usuarios/<int:usuario_id>/status", methods=["POST"])
@admin_required
def alternar_status(usuario_id):
    alvo = _obter_usuario(usuario_id)
    if alvo["id"] == g.usuario["id"]:
        flash("Você não pode desativar a própria conta.", "warning")
    elif alvo["ativo"] and alvo["papel"] == "admin" and _admins_ativos(alvo["id"]) == 0:
        flash("O sistema precisa de pelo menos um administrador ativo.", "warning")
    else:
        novo = 0 if alvo["ativo"] else 1
        db = get_db()
        db.execute("UPDATE usuarios SET ativo = ? WHERE id = ?", (novo, usuario_id))
        db.commit()
        registrar_log("usuario_status", f"Usuário #{usuario_id} '{alvo['usuario']}' "
                                        f"{'ativado' if novo else 'desativado'}")
        flash(f"Usuário “{alvo['usuario']}” {'ativado' if novo else 'desativado'}.", "success")
    return redirect(request.referrer or url_for("admin.usuarios"))


@bp.route("/usuarios/<int:usuario_id>/desbloquear", methods=["POST"])
@admin_required
def desbloquear(usuario_id):
    alvo = _obter_usuario(usuario_id)
    db = get_db()
    db.execute("UPDATE usuarios SET tentativas_falhas = 0, bloqueado_ate = NULL WHERE id = ?", (usuario_id,))
    db.commit()
    registrar_log("usuario_desbloqueado", f"Usuário #{usuario_id} '{alvo['usuario']}'")
    flash(f"Usuário “{alvo['usuario']}” desbloqueado.", "success")
    return redirect(request.referrer or url_for("admin.usuarios"))


@bp.route("/usuarios/<int:usuario_id>/excluir", methods=["POST"])
@admin_required
def excluir_usuario(usuario_id):
    alvo = _obter_usuario(usuario_id)
    if alvo["id"] == g.usuario["id"]:
        flash("Você não pode excluir a própria conta.", "warning")
    elif alvo["papel"] == "admin" and _admins_ativos(alvo["id"]) == 0:
        flash("O sistema precisa de pelo menos um administrador ativo.", "warning")
    else:
        db = get_db()
        # Os clientes cadastrados por ele são mantidos (criado_por fica nulo).
        db.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        db.commit()
        registrar_log("usuario_excluido", f"Usuário #{usuario_id} '{alvo['usuario']}'")
        flash(f"Usuário “{alvo['usuario']}” excluído.", "success")
    return redirect(url_for("admin.usuarios"))


@bp.route("/logs")
@admin_required
def logs():
    from . import paginar

    db = get_db()
    acao = request.args.get("acao", "")
    termo = request.args.get("q", "").strip()
    where, params = [], []
    if acao in ACOES_LOG:
        where.append("l.acao = ?")
        params.append(acao)
    if termo:
        where.append("(u.usuario LIKE ? OR l.detalhes LIKE ? OR l.ip LIKE ?)")
        params += [f"%{termo}%"] * 3
    clausula = ("WHERE " + " AND ".join(where)) if where else ""
    base = f"FROM logs l LEFT JOIN usuarios u ON u.id = l.usuario_id {clausula}"
    total = db.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    pag = paginar(total, request.args.get("pagina", 1, type=int), 25)
    registros = db.execute(
        f"SELECT l.*, u.usuario, u.nome {base} ORDER BY l.id DESC LIMIT ? OFFSET ?",
        [*params, pag["limite"], pag["offset"]],
    ).fetchall()
    return render_template("admin/logs.html", logs=registros, pag=pag, acoes=ACOES_LOG,
                           filtros={"acao": acao, "q": termo})
