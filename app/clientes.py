"""Gestão de clientes: CRUD, busca, filtros, paginação e exportação CSV."""
import csv
import io
from datetime import datetime, timedelta

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, url_for

from .db import agora, get_db, registrar_log
from .security import login_required
from .validators import ESTADOS, formatar_cpf, validar_cliente

bp = Blueprint("clientes", __name__, url_prefix="/clientes")

ORDENACOES = {
    "nome": "c.nome COLLATE NOCASE ASC",
    "-nome": "c.nome COLLATE NOCASE DESC",
    "recentes": "c.id DESC",
    "antigos": "c.id ASC",
    "cidade": "c.cidade COLLATE NOCASE ASC, c.nome COLLATE NOCASE ASC",
}


def _filtros():
    """Monta cláusula WHERE a partir dos parâmetros da URL."""
    termo = request.args.get("q", "").strip()
    estado = request.args.get("estado", "").strip().upper()
    meus = request.args.get("meus") == "1"
    where, params = [], []
    if termo:
        like = f"%{termo}%"
        where.append("(c.nome LIKE ? OR c.email LIKE ? OR c.cidade LIKE ? OR c.telefone LIKE ? OR c.cpf LIKE ?)")
        digitos = "".join(ch for ch in termo if ch.isdigit())
        params += [like, like, like, like, f"%{digitos}%" if digitos else like]
    if estado in ESTADOS:
        where.append("c.estado = ?")
        params.append(estado)
    if meus:
        where.append("c.criado_por = ?")
        params.append(g.usuario["id"])
    clausula = ("WHERE " + " AND ".join(where)) if where else ""
    return clausula, params, {"q": termo, "estado": estado if estado in ESTADOS else "", "meus": meus}


def _obter_cliente(cliente_id):
    cliente = get_db().execute(
        "SELECT c.*, u.nome AS criado_por_nome FROM clientes c "
        "LEFT JOIN usuarios u ON u.id = c.criado_por WHERE c.id = ?",
        (cliente_id,),
    ).fetchone()
    if cliente is None:
        abort(404)
    return cliente


def pode_excluir(cliente):
    return g.usuario["papel"] == "admin" or cliente["criado_por"] == g.usuario["id"]


def inserir_cliente(dados, usuario_id, origem=""):
    db = get_db()
    cur = db.execute(
        "INSERT INTO clientes (nome, email, telefone, cpf, cidade, estado, observacoes, criado_por, criado_em) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (dados["nome"], dados["email"], dados["telefone"], dados["cpf"], dados["cidade"],
         dados["estado"], dados["observacoes"], usuario_id, agora()),
    )
    db.commit()
    registrar_log("cliente_criado", f"Cliente #{cur.lastrowid} - {dados['nome']}{origem}")
    return cur.lastrowid


def atualizar_cliente(cliente_id, dados, origem=""):
    db = get_db()
    db.execute(
        "UPDATE clientes SET nome=?, email=?, telefone=?, cpf=?, cidade=?, estado=?, observacoes=?, "
        "atualizado_em=? WHERE id=?",
        (dados["nome"], dados["email"], dados["telefone"], dados["cpf"], dados["cidade"],
         dados["estado"], dados["observacoes"], agora(), cliente_id),
    )
    db.commit()
    registrar_log("cliente_atualizado", f"Cliente #{cliente_id} - {dados['nome']}{origem}")


def excluir_cliente(cliente, origem=""):
    db = get_db()
    db.execute("DELETE FROM clientes WHERE id = ?", (cliente["id"],))
    db.commit()
    registrar_log("cliente_excluido", f"Cliente #{cliente['id']} - {cliente['nome']}{origem}")


def verificar_duplicados(dados, ignorar_id=None):
    db = get_db()
    erros = []
    extra, params = ("AND id <> ?", [ignorar_id]) if ignorar_id else ("", [])
    if db.execute(f"SELECT 1 FROM clientes WHERE lower(email) = ? {extra}", [dados["email"], *params]).fetchone():
        erros.append("Já existe um cliente com este e-mail.")
    if dados["cpf"] and db.execute(f"SELECT 1 FROM clientes WHERE cpf = ? {extra}", [dados["cpf"], *params]).fetchone():
        erros.append("Já existe um cliente com este CPF.")
    return erros


def _csv_seguro(valor):
    """Neutraliza fórmulas (CSV injection) ao abrir o arquivo no Excel."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


@login_required
def index():
    """Página inicial (painel) do usuário logado."""
    db = get_db()
    sete_dias = (datetime.now() - timedelta(days=7)).isoformat(sep=" ")
    stats = {
        "total": db.execute("SELECT COUNT(*) FROM clientes").fetchone()[0],
        "meus": db.execute("SELECT COUNT(*) FROM clientes WHERE criado_por = ?", (g.usuario["id"],)).fetchone()[0],
        "semana": db.execute("SELECT COUNT(*) FROM clientes WHERE criado_em >= ?", (sete_dias,)).fetchone()[0],
        "cidades": db.execute(
            "SELECT COUNT(DISTINCT lower(cidade)) FROM clientes WHERE cidade IS NOT NULL AND cidade <> ''"
        ).fetchone()[0],
    }
    recentes = db.execute(
        "SELECT c.*, u.nome AS criado_por_nome FROM clientes c "
        "LEFT JOIN usuarios u ON u.id = c.criado_por ORDER BY c.id DESC LIMIT 5"
    ).fetchall()
    por_estado = db.execute(
        "SELECT COALESCE(NULLIF(estado, ''), 'N/I') AS uf, COUNT(*) AS qtd FROM clientes "
        "GROUP BY uf ORDER BY qtd DESC LIMIT 6"
    ).fetchall()
    return render_template("index.html", stats=stats, recentes=recentes, por_estado=por_estado)


@bp.route("/")
@login_required
def lista():
    from . import paginar

    db = get_db()
    where, params, filtros = _filtros()
    ordem = request.args.get("ordem", "nome")
    ordem_sql = ORDENACOES.get(ordem, ORDENACOES["nome"])
    total = db.execute(f"SELECT COUNT(*) FROM clientes c {where}", params).fetchone()[0]
    pag = paginar(total, request.args.get("pagina", 1, type=int), current_app.config["ITENS_POR_PAGINA"])
    clientes = db.execute(
        f"SELECT c.*, u.nome AS criado_por_nome FROM clientes c LEFT JOIN usuarios u ON u.id = c.criado_por "
        f"{where} ORDER BY {ordem_sql} LIMIT ? OFFSET ?",
        [*params, pag["limite"], pag["offset"]],
    ).fetchall()
    return render_template("clientes/lista.html", clientes=clientes, pag=pag, filtros=filtros,
                           ordem=ordem, estados=ESTADOS, pode_excluir=pode_excluir)


@bp.route("/novo", methods=["GET", "POST"])
@login_required
def novo():
    dados = {}
    if request.method == "POST":
        dados, erros = validar_cliente(request.form)
        erros = erros or verificar_duplicados(dados)
        if not erros:
            novo_id = inserir_cliente(dados, g.usuario["id"])
            flash(f"Cliente “{dados['nome']}” cadastrado com sucesso!", "success")
            if request.form.get("continuar"):
                return redirect(url_for("clientes.novo"))
            return redirect(url_for("clientes.detalhe", cliente_id=novo_id))
        for erro in erros:
            flash(erro, "danger")
    return render_template("clientes/form.html", cliente=dados, estados=ESTADOS, editando=False)


@bp.route("/<int:cliente_id>")
@login_required
def detalhe(cliente_id):
    cliente = _obter_cliente(cliente_id)
    return render_template("clientes/detalhe.html", cliente=cliente, pode_excluir=pode_excluir(cliente))


@bp.route("/<int:cliente_id>/editar", methods=["GET", "POST"])
@login_required
def editar(cliente_id):
    cliente = _obter_cliente(cliente_id)
    dados = dict(cliente)
    if request.method == "POST":
        dados, erros = validar_cliente(request.form)
        erros = erros or verificar_duplicados(dados, ignorar_id=cliente_id)
        if not erros:
            atualizar_cliente(cliente_id, dados)
            flash("Cliente atualizado com sucesso!", "success")
            return redirect(url_for("clientes.detalhe", cliente_id=cliente_id))
        dados["id"] = cliente_id
        for erro in erros:
            flash(erro, "danger")
    return render_template("clientes/form.html", cliente=dados, estados=ESTADOS, editando=True)


@bp.route("/<int:cliente_id>/excluir", methods=["POST"])
@login_required
def excluir(cliente_id):
    cliente = _obter_cliente(cliente_id)
    if not pode_excluir(cliente):
        abort(403)
    excluir_cliente(cliente)
    flash(f"Cliente “{cliente['nome']}” excluído.", "success")
    return redirect(url_for("clientes.lista"))


@bp.route("/exportar.csv")
@login_required
def exportar():
    where, params, _ = _filtros()
    linhas = get_db().execute(
        f"SELECT c.* FROM clientes c {where} ORDER BY c.nome COLLATE NOCASE", params
    ).fetchall()

    buffer = io.StringIO()
    buffer.write("﻿")  # BOM: o Excel reconhece UTF-8 corretamente
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["ID", "Nome", "E-mail", "Telefone", "CPF", "Cidade", "UF", "Observações", "Cadastrado em"])
    for c in linhas:
        writer.writerow([_csv_seguro(v) for v in (
            c["id"], c["nome"], c["email"], c["telefone"], formatar_cpf(c["cpf"]) if c["cpf"] else "",
            c["cidade"], c["estado"], c["observacoes"], c["criado_em"],
        )])
    registrar_log("clientes_exportados", f"{len(linhas)} cliente(s) exportado(s) para CSV")
    nome = f"clientes_{datetime.now():%Y%m%d_%H%M}.csv"
    return Response(buffer.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={nome}"})
