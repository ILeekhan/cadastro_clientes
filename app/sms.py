"""Envio e verificação de códigos por SMS.

Provedores suportados (variável SMS_PROVEDOR):
  - "console" (padrão): o código é exibido no terminal do servidor — ideal para desenvolvimento.
  - "twilio": envio real via API do Twilio (TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM).
"""
import base64
import hashlib
import hmac
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

from flask import current_app

from .db import agora, get_db

VALIDADE_MINUTOS = 10
MAX_TENTATIVAS = 5
INTERVALO_REENVIO_SEGUNDOS = 60
MAX_ENVIOS_POR_HORA = 5


class ErroSMS(Exception):
    """Falha ao enviar SMS (mensagem pode ser exibida ao usuário)."""


def _hash(telefone, codigo):
    chave = current_app.config["SECRET_KEY"].encode()
    return hmac.new(chave, f"{telefone}:{codigo}".encode(), hashlib.sha256).hexdigest()


def _enviar_twilio(telefone, mensagem):
    cfg = current_app.config
    sid, token, remetente = cfg.get("TWILIO_ACCOUNT_SID"), cfg.get("TWILIO_AUTH_TOKEN"), cfg.get("TWILIO_FROM")
    if not (sid and token and remetente):
        raise ErroSMS("Envio de SMS não configurado no servidor.")
    dados = urllib.parse.urlencode({"To": f"+55{telefone}", "From": remetente, "Body": mensagem}).encode()
    req = urllib.request.Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json", data=dados)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            json.load(resp)
    except (urllib.error.URLError, ValueError) as exc:
        current_app.logger.error("Falha no envio de SMS via Twilio: %s", exc)
        raise ErroSMS("Não foi possível enviar o SMS agora. Tente novamente em instantes.") from exc


def enviar_mensagem(telefone, mensagem):
    provedor = current_app.config.get("SMS_PROVEDOR", "console")
    if provedor == "twilio":
        _enviar_twilio(telefone, mensagem)
    else:
        current_app.extensions.setdefault("sms_console", []).append((telefone, mensagem))
        current_app.logger.warning("[SMS para +55%s] %s", telefone, mensagem)


def enviar_codigo(telefone, finalidade, usuario_id=None):
    """Gera e envia um código de 6 dígitos. Lança ErroSMS em caso de limite ou falha."""
    db = get_db()
    ultimo = db.execute(
        "SELECT criado_em FROM codigos_sms WHERE telefone = ? AND finalidade = ? ORDER BY id DESC LIMIT 1",
        (telefone, finalidade),
    ).fetchone()
    if ultimo:
        decorrido = (datetime.now() - datetime.fromisoformat(ultimo["criado_em"])).total_seconds()
        if decorrido < INTERVALO_REENVIO_SEGUNDOS:
            raise ErroSMS(f"Aguarde {int(INTERVALO_REENVIO_SEGUNDOS - decorrido) + 1} s para solicitar um novo código.")
    uma_hora = (datetime.now() - timedelta(hours=1)).replace(microsecond=0).isoformat(sep=" ")
    envios = db.execute(
        "SELECT COUNT(*) FROM codigos_sms WHERE telefone = ? AND criado_em >= ?", (telefone, uma_hora)
    ).fetchone()[0]
    if envios >= MAX_ENVIOS_POR_HORA:
        raise ErroSMS("Limite de códigos por hora atingido para este número. Tente mais tarde.")

    codigo = f"{secrets.randbelow(10 ** 6):06d}"
    expira = (datetime.now() + timedelta(minutes=VALIDADE_MINUTOS)).replace(microsecond=0).isoformat(sep=" ")
    db.execute("UPDATE codigos_sms SET usado = 1 WHERE telefone = ? AND finalidade = ? AND usado = 0",
               (telefone, finalidade))
    db.execute(
        "INSERT INTO codigos_sms (telefone, finalidade, usuario_id, codigo_hash, expira_em, criado_em) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (telefone, finalidade, usuario_id, _hash(telefone, codigo), expira, agora()),
    )
    db.commit()
    enviar_mensagem(telefone, f"CadClientes: seu código de verificação é {codigo}. "
                              f"Válido por {VALIDADE_MINUTOS} minutos. Não compartilhe.")


def verificar_codigo(telefone, finalidade, codigo, usuario_id=None):
    """Confere o código mais recente. Cada código aceita no máximo 5 tentativas."""
    db = get_db()
    registro = db.execute(
        "SELECT * FROM codigos_sms WHERE telefone = ? AND finalidade = ? AND usado = 0 "
        "AND expira_em > ? ORDER BY id DESC LIMIT 1",
        (telefone, finalidade, agora()),
    ).fetchone()
    if registro is None or registro["tentativas"] >= MAX_TENTATIVAS:
        return False
    if usuario_id is not None and registro["usuario_id"] != usuario_id:
        return False
    codigo = "".join(ch for ch in (codigo or "") if ch.isdigit())
    if hmac.compare_digest(registro["codigo_hash"], _hash(telefone, codigo)):
        db.execute("UPDATE codigos_sms SET usado = 1 WHERE id = ?", (registro["id"],))
        db.commit()
        return True
    db.execute("UPDATE codigos_sms SET tentativas = tentativas + 1 WHERE id = ?", (registro["id"],))
    db.commit()
    return False
