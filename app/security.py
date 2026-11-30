"""Recursos de segurança: CSRF, controle de acesso e utilidades de sessão."""
import functools
import hmac
import secrets
from urllib.parse import urlparse

from flask import abort, current_app, flash, g, redirect, request, session, url_for

# ---------------------------------------------------------------- CSRF

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def verificar_csrf():
    if not current_app.config.get("CSRF_ENABLED", True):
        return
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        enviado = request.form.get("_csrf") or request.headers.get("X-CSRF-Token", "")
        esperado = session.get("_csrf", "")
        if not esperado or not hmac.compare_digest(enviado, esperado):
            abort(400, description="Token de segurança inválido ou expirado. Recarregue a página e tente novamente.")


# ---------------------------------------------------- Controle de acesso

def login_required(view):
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        if g.get("usuario") is None:
            flash("Faça login para continuar.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)

    return wrapper


def admin_required(view):
    @functools.wraps(view)
    @login_required
    def wrapper(*args, **kwargs):
        if g.usuario["papel"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapper


def url_segura(destino):
    """Evita open-redirect: só aceita caminhos relativos do próprio site."""
    if not destino:
        return False
    partes = urlparse(destino)
    return not partes.netloc and not partes.scheme and destino.startswith("/") and not destino.startswith("//")


def aplicar_cabecalhos(resposta):
    resposta.headers.setdefault("X-Content-Type-Options", "nosniff")
    resposta.headers.setdefault("X-Frame-Options", "DENY")
    resposta.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resposta
