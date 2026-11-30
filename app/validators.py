"""Funções de validação e formatação de dados."""
import re

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
USUARIO_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")

ESTADOS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS", "MG", "PA",
    "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]


def somente_digitos(valor):
    return re.sub(r"\D", "", valor or "")


def email_valido(email):
    return bool(EMAIL_RE.match(email or ""))


def cpf_valido(cpf):
    """Valida CPF pelos dígitos verificadores."""
    cpf = somente_digitos(cpf)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    for tamanho in (9, 10):
        soma = sum(int(cpf[i]) * (tamanho + 1 - i) for i in range(tamanho))
        digito = (soma * 10 % 11) % 10
        if digito != int(cpf[tamanho]):
            return False
    return True


def formatar_cpf(cpf):
    d = somente_digitos(cpf)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (cpf or "")


def formatar_telefone(tel):
    d = somente_digitos(tel)
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return tel or ""


def validar_senha(senha):
    """Retorna lista de problemas da senha (vazia se for forte o suficiente)."""
    erros = []
    if len(senha or "") < 8:
        erros.append("A senha deve ter pelo menos 8 caracteres.")
    if not re.search(r"[A-Za-z]", senha or "") or not re.search(r"\d", senha or ""):
        erros.append("A senha deve conter letras e números.")
    return erros


def validar_usuario_dados(nome, usuario, email, senha, confirmacao, exigir_senha=True):
    erros = []
    if len((nome or "").strip()) < 3:
        erros.append("Informe o nome completo (mínimo 3 caracteres).")
    if not USUARIO_RE.match((usuario or "").strip()):
        erros.append("Usuário deve ter de 3 a 30 caracteres: letras, números, '.', '_' ou '-'.")
    if not email_valido((email or "").strip()):
        erros.append("Informe um e-mail válido.")
    if exigir_senha or senha:
        erros.extend(validar_senha(senha))
        if senha != confirmacao:
            erros.append("As senhas não conferem.")
    return erros


def validar_cliente(dados):
    """Valida e normaliza os dados de um cliente. Retorna (dados_limpos, erros)."""
    limpo = {
        "nome": (dados.get("nome") or "").strip(),
        "email": (dados.get("email") or "").strip().lower(),
        "telefone": formatar_telefone((dados.get("telefone") or "").strip()),
        "cpf": somente_digitos(dados.get("cpf")),
        "cidade": (dados.get("cidade") or "").strip(),
        "estado": (dados.get("estado") or "").strip().upper(),
        "observacoes": (dados.get("observacoes") or "").strip(),
    }
    erros = []
    if len(limpo["nome"]) < 3:
        erros.append("O nome deve ter pelo menos 3 caracteres.")
    if len(limpo["nome"]) > 120:
        erros.append("O nome deve ter no máximo 120 caracteres.")
    if not limpo["email"]:
        erros.append("O e-mail é obrigatório.")
    elif not email_valido(limpo["email"]):
        erros.append("E-mail inválido.")
    tel = somente_digitos(limpo["telefone"])
    if tel and len(tel) not in (10, 11):
        erros.append("Telefone deve ter DDD + número (10 ou 11 dígitos).")
    if limpo["cpf"] and not cpf_valido(limpo["cpf"]):
        erros.append("CPF inválido.")
    if limpo["estado"] and limpo["estado"] not in ESTADOS:
        erros.append("Estado (UF) inválido.")
    if len(limpo["observacoes"]) > 1000:
        erros.append("Observações devem ter no máximo 1000 caracteres.")
    limpo["cpf"] = limpo["cpf"] or None
    return limpo, erros
