"""Autenticação em dois fatores (2FA) com TOTP — RFC 6238.

Compatível com Google Authenticator, Microsoft Authenticator, Authy, 1Password etc.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

import segno

PASSO_SEGUNDOS = 30
DIGITOS = 6
JANELA = 1  # aceita o código anterior e o próximo (tolerância de relógio de ±30 s)


def gerar_segredo():
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _codigo(segredo, passo):
    chave = base64.b32decode(segredo + "=" * (-len(segredo) % 8), casefold=True)
    digest = hmac.new(chave, struct.pack(">Q", passo), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    valor = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(valor % 10 ** DIGITOS).zfill(DIGITOS)


def passo_atual(instante=None):
    return int((instante if instante is not None else time.time()) // PASSO_SEGUNDOS)


def gerar_codigo(segredo, instante=None):
    return _codigo(segredo, passo_atual(instante))


def verificar(segredo, codigo, ultimo_passo=None, instante=None):
    """Retorna o passo aceito (para impedir reutilização) ou None se inválido."""
    codigo = "".join(ch for ch in (codigo or "") if ch.isdigit())
    if not segredo or len(codigo) != DIGITOS:
        return None
    atual = passo_atual(instante)
    for passo in range(atual - JANELA, atual + JANELA + 1):
        if ultimo_passo is not None and passo <= ultimo_passo:
            continue
        if hmac.compare_digest(_codigo(segredo, passo), codigo):
            return passo
    return None


def uri_provisionamento(segredo, conta, emissor="CadClientes"):
    rotulo = quote(f"{emissor}:{conta}")
    params = urlencode({"secret": segredo, "issuer": emissor, "digits": DIGITOS, "period": PASSO_SEGUNDOS})
    return f"otpauth://totp/{rotulo}?{params}"


def qr_code_svg(conteudo):
    """QR code como data URI SVG, pronto para usar em <img src>."""
    return segno.make(conteudo, error="m").svg_data_uri(scale=5, border=2)


# ------------------------------------------------- Códigos de recuperação

ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def gerar_codigos_recuperacao(qtd=10):
    codigos = []
    for _ in range(qtd):
        bruto = "".join(secrets.choice(ALFABETO) for _ in range(10))
        codigos.append(f"{bruto[:5]}-{bruto[5:]}")
    return codigos


def hash_codigo_recuperacao(codigo):
    normalizado = "".join(ch for ch in (codigo or "").upper() if ch.isalnum())
    return hashlib.sha256(normalizado.encode()).hexdigest()
