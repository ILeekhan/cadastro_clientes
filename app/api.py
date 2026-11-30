"""API REST v1 — autenticada por token de acesso (Authorization: Bearer <token>).

Os tokens são criados em "Minha conta → Tokens de acesso" e têm escopo
"leitura" (somente GET) ou "escrita" (GET, POST, PUT/PATCH e DELETE).
"""
from flask import Blueprint, current_app, g, jsonify, request

from .clientes import (_filtros, atualizar_cliente, excluir_cliente, inserir_cliente, pode_excluir,
                       verificar_duplicados)
from .conta import hash_token
from .db import agora, get_db
from .validators import formatar_cpf, validar_cliente

bp = Blueprint("api", __name__, url_prefix="/api/v1")

METODOS_ESCRITA = {"POST", "PUT", "PATCH", "DELETE"}


def erro(status, mensagem, **extra):
    resposta = jsonify({"erro": mensagem, **extra})
    resposta.status_code = status
    if status == 401:
        resposta.headers["WWW-Authenticate"] = 'Bearer realm="CadClientes API"'
    return resposta


@bp.before_request
def autenticar_token():
    g.usuario = None  # a API nunca usa o cookie de sessão
    g.token = None
    cabecalho = request.headers.get("Authorization", "")
    if not cabecalho.lower().startswith("bearer "):
        return erro(401, "Token de acesso ausente. Envie o cabeçalho 'Authorization: Bearer <token>'.")
    token = cabecalho[7:].strip()
    db = get_db()
    registro = db.execute(
        "SELECT t.*, u.ativo, u.cadastro_completo FROM tokens_api t JOIN usuarios u ON u.id = t.usuario_id "
        "WHERE t.token_hash = ?", (hash_token(token),),
    ).fetchone()
    if registro is None or registro["revogado"] or not registro["ativo"]:
        return erro(401, "Token inválido ou revogado.")
    if registro["expira_em"] and registro["expira_em"] <= agora():
        return erro(401, "Token expirado.")
    if request.method in METODOS_ESCRITA and registro["escopo"] != "escrita":
        return erro(403, "Este token tem escopo somente leitura.")

    db.execute("UPDATE tokens_api SET ultimo_uso = ? WHERE id = ?", (agora(), registro["id"]))
    db.commit()
    g.token = registro
    g.usuario = db.execute("SELECT * FROM usuarios WHERE id = ?", (registro["usuario_id"],)).fetchone()


def _serializar(c):
    return {
        "id": c["id"],
        "nome": c["nome"],
        "email": c["email"],
        "telefone": c["telefone"],
        "cpf": formatar_cpf(c["cpf"]) if c["cpf"] else None,
        "cidade": c["cidade"],
        "estado": c["estado"],
        "observacoes": c["observacoes"],
        "criado_por": c["criado_por"],
        "criado_em": c["criado_em"],
        "atualizado_em": c["atualizado_em"],
    }


def _obter(cliente_id):
    return get_db().execute("SELECT * FROM clientes WHERE id = ?", (cliente_id,)).fetchone()


def _dados_json():
    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return None
    return {k: ("" if v is None else str(v)) for k, v in dados.items()}


ORIGEM = " (via API)"


@bp.get("/me")
def me():
    u = g.usuario
    return jsonify({
        "id": u["id"], "nome": u["nome"], "usuario": u["usuario"], "email": u["email"], "papel": u["papel"],
        "token": {"nome": g.token["nome"], "escopo": g.token["escopo"], "expira_em": g.token["expira_em"]},
    })


@bp.get("/clientes")
def listar():
    from . import paginar

    db = get_db()
    where, params, _ = _filtros()
    por_pagina = min(max(request.args.get("por_pagina", 20, type=int), 1), 100)
    total = db.execute(f"SELECT COUNT(*) FROM clientes c {where}", params).fetchone()[0]
    pag = paginar(total, request.args.get("pagina", 1, type=int), por_pagina)
    linhas = db.execute(f"SELECT c.* FROM clientes c {where} ORDER BY c.id LIMIT ? OFFSET ?",
                        [*params, pag["limite"], pag["offset"]]).fetchall()
    return jsonify({"dados": [_serializar(c) for c in linhas],
                    "paginacao": {"pagina": pag["pagina"], "paginas": pag["paginas"],
                                  "por_pagina": por_pagina, "total": total}})


@bp.get("/clientes/<int:cliente_id>")
def obter(cliente_id):
    cliente = _obter(cliente_id)
    if cliente is None:
        return erro(404, "Cliente não encontrado.")
    return jsonify(_serializar(cliente))


@bp.post("/clientes")
def criar():
    entrada = _dados_json()
    if entrada is None:
        return erro(400, "Envie um objeto JSON no corpo da requisição.")
    dados, erros = validar_cliente(entrada)
    erros = erros or verificar_duplicados(dados)
    if erros:
        return erro(422, "Dados inválidos.", detalhes=erros)
    novo_id = inserir_cliente(dados, g.usuario["id"], ORIGEM)
    resposta = jsonify(_serializar(_obter(novo_id)))
    resposta.status_code = 201
    resposta.headers["Location"] = f"{request.script_root}/api/v1/clientes/{novo_id}"
    return resposta


@bp.route("/clientes/<int:cliente_id>", methods=["PUT", "PATCH"])
def atualizar(cliente_id):
    cliente = _obter(cliente_id)
    if cliente is None:
        return erro(404, "Cliente não encontrado.")
    entrada = _dados_json()
    if entrada is None:
        return erro(400, "Envie um objeto JSON no corpo da requisição.")
    if request.method == "PATCH":  # atualização parcial
        base = {k: (cliente[k] or "") for k in ("nome", "email", "telefone", "cpf", "cidade", "estado", "observacoes")}
        entrada = {**base, **entrada}
    dados, erros = validar_cliente(entrada)
    erros = erros or verificar_duplicados(dados, ignorar_id=cliente_id)
    if erros:
        return erro(422, "Dados inválidos.", detalhes=erros)
    atualizar_cliente(cliente_id, dados, ORIGEM)
    return jsonify(_serializar(_obter(cliente_id)))


@bp.delete("/clientes/<int:cliente_id>")
def excluir(cliente_id):
    cliente = _obter(cliente_id)
    if cliente is None:
        return erro(404, "Cliente não encontrado.")
    if not pode_excluir(cliente):
        return erro(403, "Você só pode excluir clientes que cadastrou.")
    excluir_cliente(cliente, ORIGEM)
    return "", 204


@bp.errorhandler(404)
def _nao_encontrado(_e):
    return erro(404, "Recurso não encontrado.")


@bp.errorhandler(405)
def _metodo(_e):
    return erro(405, "Método não permitido.")


@bp.errorhandler(500)
def _interno(_e):
    current_app.logger.exception("Erro na API")
    return erro(500, "Erro interno.")
