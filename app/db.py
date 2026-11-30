"""Camada de acesso ao banco de dados SQLite.

Responsável por abrir/fechar conexões por requisição, criar o schema e
migrar bancos antigos (da versão em linha de comando) sem perder dados.
"""
import os
import sqlite3
from datetime import datetime

import click
from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    nome              TEXT NOT NULL,
    usuario           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    senha_hash        TEXT NOT NULL,
    papel             TEXT NOT NULL DEFAULT 'usuario' CHECK (papel IN ('admin', 'usuario')),
    ativo             INTEGER NOT NULL DEFAULT 1,
    tentativas_falhas INTEGER NOT NULL DEFAULT 0,
    bloqueado_ate     TEXT,
    ultimo_login      TEXT,
    criado_em         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clientes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    nome      TEXT NOT NULL,
    email     TEXT UNIQUE,
    telefone  TEXT,
    cidade    TEXT
);

CREATE TABLE IF NOT EXISTS logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id  INTEGER REFERENCES usuarios(id) ON DELETE SET NULL,
    acao        TEXT NOT NULL,
    detalhes    TEXT,
    ip          TEXT,
    criado_em   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_logs_criado_em ON logs(criado_em);
"""

# Colunas adicionadas à tabela "clientes" na versão 2.0.
# Bancos criados pela versão de terminal recebem essas colunas via ALTER TABLE.
CLIENTES_NOVAS_COLUNAS = {
    "cpf": "TEXT",
    "estado": "TEXT",
    "observacoes": "TEXT",
    "criado_por": "INTEGER REFERENCES usuarios(id) ON DELETE SET NULL",
    "criado_em": "TEXT",
    "atualizado_em": "TEXT",
}


def agora():
    """Data/hora atual no formato ISO, sem microssegundos."""
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def get_db():
    """Retorna a conexão da requisição atual (abre se necessário)."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Cria as tabelas e aplica migrações. Pode ser executado várias vezes."""
    caminho = current_app.config["DATABASE"]
    pasta = os.path.dirname(caminho)
    if pasta:
        os.makedirs(pasta, exist_ok=True)

    db = get_db()
    db.executescript(SCHEMA)

    existentes = {row["name"] for row in db.execute("PRAGMA table_info(clientes)")}
    for coluna, tipo in CLIENTES_NOVAS_COLUNAS.items():
        if coluna not in existentes:
            db.execute(f"ALTER TABLE clientes ADD COLUMN {coluna} {tipo}")

    db.execute("UPDATE clientes SET criado_em = ? WHERE criado_em IS NULL", (agora(),))
    db.execute("CREATE INDEX IF NOT EXISTS idx_clientes_nome ON clientes(nome)")
    db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_clientes_cpf ON clientes(cpf) "
        "WHERE cpf IS NOT NULL AND cpf <> ''"
    )
    db.commit()


def registrar_log(acao, detalhes=None, usuario_id=None):
    """Grava um evento na trilha de auditoria."""
    from flask import request

    if usuario_id is None and g.get("usuario") is not None:
        usuario_id = g.usuario["id"]
    ip = request.headers.get("X-Forwarded-For", request.remote_addr) if request else None
    db = get_db()
    db.execute(
        "INSERT INTO logs (usuario_id, acao, detalhes, ip, criado_em) VALUES (?, ?, ?, ?, ?)",
        (usuario_id, acao, detalhes, ip, agora()),
    )
    db.commit()


@click.command("init-db")
def init_db_command():
    """Cria/atualiza as tabelas do banco de dados."""
    init_db()
    click.echo("Banco de dados inicializado.")


@click.command("criar-admin")
@click.option("--nome", prompt="Nome completo")
@click.option("--usuario", prompt="Usuário")
@click.option("--email", prompt="E-mail")
@click.option("--senha", prompt="Senha", hide_input=True, confirmation_prompt=True)
def criar_admin_command(nome, usuario, email, senha):
    """Cria um usuário administrador pelo terminal."""
    from werkzeug.security import generate_password_hash

    from .validators import validar_usuario_dados

    init_db()
    erros = validar_usuario_dados(nome, usuario, email, senha, senha)
    if erros:
        for erro in erros:
            click.echo(f"Erro: {erro}", err=True)
        raise SystemExit(1)
    db = get_db()
    try:
        db.execute(
            "INSERT INTO usuarios (nome, usuario, email, senha_hash, papel, criado_em) "
            "VALUES (?, ?, ?, ?, 'admin', ?)",
            (nome.strip(), usuario.strip(), email.strip().lower(), generate_password_hash(senha), agora()),
        )
        db.commit()
    except sqlite3.IntegrityError:
        click.echo("Erro: usuário ou e-mail já cadastrado.", err=True)
        raise SystemExit(1)
    click.echo(f"Administrador '{usuario}' criado com sucesso.")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(criar_admin_command)
