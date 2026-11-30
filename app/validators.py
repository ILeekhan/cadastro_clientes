"""Funções de validação e formatação de dados."""
import re
from datetime import date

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


# ================================================================
# Validações de identidade do usuário (versão 3.0)
# ================================================================

IDADE_MINIMA = 18
NOME_PARTE_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'’-]*$")
PARTICULAS = {"da", "das", "de", "di", "do", "dos", "du", "e", "d'", "del", "van", "von"}


def nome_completo_valido(nome):
    """Exige nome e sobrenome, apenas letras (com acentos), hífen ou apóstrofo."""
    partes = (nome or "").split()
    if len(partes) < 2 or len(" ".join(partes)) > 120:
        return False
    if not all(NOME_PARTE_RE.match(p) for p in partes):
        return False
    significativas = [p for p in partes if p.lower() not in PARTICULAS]
    return len(significativas) >= 2 and all(len(p) >= 2 for p in significativas)


def normalizar_nome(nome):
    return " ".join((nome or "").split())


def cnpj_valido(cnpj):
    """Valida CNPJ pelos dígitos verificadores."""
    cnpj = somente_digitos(cnpj)
    if len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    for tamanho in (12, 13):
        pesos = list(range(tamanho - 7, 1, -1)) + list(range(9, 1, -1))
        soma = sum(int(cnpj[i]) * pesos[i] for i in range(tamanho))
        resto = soma % 11
        digito = 0 if resto < 2 else 11 - resto
        if digito != int(cnpj[tamanho]):
            return False
    return True


def formatar_cnpj(cnpj):
    d = somente_digitos(cnpj)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}" if len(d) == 14 else (cnpj or "")


def normalizar_rg(rg):
    return re.sub(r"[^0-9Xx]", "", rg or "").upper()


def rg_valido(rg):
    """O RG não tem padrão nacional (cada estado usa o seu), então valida o formato:
    5 a 14 caracteres numéricos, sendo que o último pode ser "X", e rejeita sequências repetidas.
    """
    rg = normalizar_rg(rg)
    return bool(re.fullmatch(r"\d{4,13}[\dX]", rg)) and len(set(rg)) > 1


def calcular_idade(nascimento, hoje=None):
    hoje = hoje or date.today()
    return hoje.year - nascimento.year - ((hoje.month, hoje.day) < (nascimento.month, nascimento.day))


def validar_nascimento(valor):
    """Retorna (data, erro). Exige maioridade (18+)."""
    try:
        nascimento = date.fromisoformat((valor or "").strip())
    except ValueError:
        return None, "Informe uma data de nascimento válida."
    idade = calcular_idade(nascimento)
    if nascimento > date.today() or idade > 120:
        return None, "Informe uma data de nascimento válida."
    if idade < IDADE_MINIMA:
        return None, f"É necessário ter {IDADE_MINIMA} anos ou mais para criar uma conta."
    return nascimento, None


def celular_valido(tel):
    """Celular brasileiro: DDD (11-99) + 9 + 8 dígitos."""
    d = somente_digitos(tel)
    if d.startswith("55") and len(d) == 13:
        d = d[2:]
    return len(d) == 11 and d[0] != "0" and d[1] != "0" and d[2] == "9"


def normalizar_celular(tel):
    d = somente_digitos(tel)
    return d[2:] if d.startswith("55") and len(d) == 13 else d


def mascarar_documento(valor, tipo):
    """Exibe apenas parte do documento (LGPD)."""
    d = somente_digitos(valor) if tipo != "rg" else normalizar_rg(valor)
    if not d:
        return "—"
    if tipo == "cpf" and len(d) == 11:
        return f"***.{d[3:6]}.{d[6:9]}-**"
    if tipo == "cnpj" and len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.***/****-{d[12:]}"
    if tipo == "telefone" and len(d) == 11:
        return f"({d[:2]}) *****-{d[7:]}"
    return d[:2] + "*" * max(0, len(d) - 4) + d[-2:]


def validar_identidade(form):
    """Valida os dados de identidade do cadastro (PF ou PJ).

    Retorna (dados_limpos, erros).
    """
    tipo = (form.get("tipo_pessoa") or "PF").upper()
    limpo = {
        "tipo_pessoa": tipo if tipo in ("PF", "PJ") else "PF",
        "nome": normalizar_nome(form.get("nome")),
        "cpf": somente_digitos(form.get("cpf")) or None,
        "rg": normalizar_rg(form.get("rg")) or None,
        "cnpj": somente_digitos(form.get("cnpj")) or None,
        "razao_social": normalizar_nome(form.get("razao_social")) or None,
        "telefone": normalizar_celular(form.get("telefone")) or None,
        "data_nascimento": None,
    }
    erros = []
    if not nome_completo_valido(limpo["nome"]):
        erros.append("Informe seu nome completo (nome e sobrenome, apenas letras).")
    nascimento, erro = validar_nascimento(form.get("data_nascimento"))
    if erro:
        erros.append(erro)
    else:
        limpo["data_nascimento"] = nascimento.isoformat()

    if not limpo["cpf"] or not cpf_valido(limpo["cpf"]):
        erros.append("Informe um CPF válido." if limpo["tipo_pessoa"] == "PF"
                     else "Informe um CPF válido do responsável legal.")
    if limpo["tipo_pessoa"] == "PF":
        if not limpo["rg"] or not rg_valido(limpo["rg"]):
            erros.append("Informe um RG válido (somente números; o último dígito pode ser X).")
        limpo["cnpj"] = limpo["razao_social"] = None
    else:
        if not limpo["cnpj"] or not cnpj_valido(limpo["cnpj"]):
            erros.append("Informe um CNPJ válido.")
        if not limpo["razao_social"] or len(limpo["razao_social"]) < 3:
            erros.append("Informe a razão social da empresa.")
        if limpo["rg"] and not rg_valido(limpo["rg"]):
            erros.append("RG do responsável inválido.")
    if limpo["telefone"] and not celular_valido(limpo["telefone"]):
        erros.append("Celular inválido: informe DDD + número com 9 dígitos.")
    return limpo, erros
