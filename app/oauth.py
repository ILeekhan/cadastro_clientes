"""Login social com Google (Gmail) e Microsoft (Hotmail / Outlook / Live).

Implementa o fluxo OAuth 2.0 Authorization Code com PKCE e parâmetro "state"
(proteção contra CSRF), usando apenas a biblioteca padrão do Python.

Configuração (variáveis de ambiente):
  GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET
  MICROSOFT_CLIENT_ID / MICROSOFT_CLIENT_SECRET / MICROSOFT_TENANT (padrão "consumers")
"""
import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import current_app, session, url_for


class ErroOAuth(Exception):
    pass


def _provedores():
    tenant = current_app.config.get("MICROSOFT_TENANT") or "consumers"
    return {
        "google": {
            "nome": "Google",
            "icone": "google",
            "descricao": "Gmail / Conta Google",
            "autorizacao": "https://accounts.google.com/o/oauth2/v2/auth",
            "token": "https://oauth2.googleapis.com/token",
            "userinfo": "https://openidconnect.googleapis.com/v1/userinfo",
            "escopo": "openid email profile",
            "extra": {"prompt": "select_account"},
        },
        "microsoft": {
            "nome": "Microsoft",
            "icone": "microsoft",
            "descricao": "Hotmail / Outlook / Live",
            "autorizacao": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize",
            "token": f"https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token",
            "userinfo": "https://graph.microsoft.com/oidc/userinfo",
            "escopo": "openid email profile User.Read",
            "extra": {"prompt": "select_account"},
        },
    }


def _credenciais(provedor):
    prefixo = provedor.upper()
    cfg = current_app.config
    return cfg.get(f"{prefixo}_CLIENT_ID"), cfg.get(f"{prefixo}_CLIENT_SECRET")


def provedor_info(provedor):
    info = _provedores().get(provedor)
    if info is None:
        raise ErroOAuth("Provedor desconhecido.")
    return info


def provedores_disponiveis():
    """Lista [(chave, info, configurado)] para montar os botões."""
    return [(chave, info, all(_credenciais(chave))) for chave, info in _provedores().items()]


def configurado(provedor):
    return provedor in _provedores() and all(_credenciais(provedor))


def url_retorno(provedor):
    base = current_app.config.get("OAUTH_REDIRECT_BASE")
    caminho = url_for("auth.oauth_retorno", provedor=provedor)
    return base.rstrip("/") + caminho if base else url_for("auth.oauth_retorno", provedor=provedor, _external=True)


def url_autorizacao(provedor, acao):
    """Gera a URL do provedor e guarda state + PKCE na sessão."""
    info = provedor_info(provedor)
    client_id, _ = _credenciais(provedor)
    state = secrets.token_urlsafe(24)
    verificador = secrets.token_urlsafe(64)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).decode().rstrip("=")
    session["oauth"] = {"state": state, "verificador": verificador, "provedor": provedor,
                        "acao": acao, "criado": int(time.time())}
    params = {
        "client_id": client_id,
        "redirect_uri": url_retorno(provedor),
        "response_type": "code",
        "scope": info["escopo"],
        "state": state,
        "code_challenge": desafio,
        "code_challenge_method": "S256",
        **info["extra"],
    }
    return info["autorizacao"] + "?" + urllib.parse.urlencode(params)


def _post_form(url, dados):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(dados).encode(),
                                 headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def _get_json(url, access_token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def concluir(provedor, args):
    """Valida o retorno do provedor e devolve (acao, perfil).

    perfil = {"sub", "email", "nome", "email_verificado"}
    """
    pendente = session.pop("oauth", None)
    if args.get("error"):
        raise ErroOAuth("Autorização cancelada ou negada no provedor.")
    if (not pendente or pendente.get("provedor") != provedor
            or not secrets.compare_digest(str(args.get("state", "")), pendente.get("state", ""))
            or time.time() - pendente.get("criado", 0) > 600):
        raise ErroOAuth("Sessão de login expirada ou inválida. Tente novamente.")
    if not args.get("code"):
        raise ErroOAuth("Resposta inválida do provedor.")

    info = provedor_info(provedor)
    client_id, client_secret = _credenciais(provedor)
    try:
        token = _post_form(info["token"], {
            "grant_type": "authorization_code",
            "code": args["code"],
            "redirect_uri": url_retorno(provedor),
            "client_id": client_id,
            "client_secret": client_secret,
            "code_verifier": pendente["verificador"],
        })
        dados = _get_json(info["userinfo"], token["access_token"])
    except (urllib.error.URLError, KeyError, ValueError) as exc:
        current_app.logger.error("Falha OAuth (%s): %s", provedor, exc)
        raise ErroOAuth(f"Não foi possível concluir o login com {info['nome']}.") from exc

    if not dados.get("sub"):
        raise ErroOAuth("O provedor não retornou a identificação da conta.")
    email = (dados.get("email") or dados.get("preferred_username") or "").strip().lower()
    nome = dados.get("name") or " ".join(filter(None, [dados.get("given_name"), dados.get("family_name")]))
    verificado = bool(dados.get("email_verified")) if provedor == "google" else bool(email)
    return pendente["acao"], {"sub": str(dados["sub"]), "email": email, "nome": nome or "",
                              "email_verificado": verificado}
