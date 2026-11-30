<div align="center">

# 📋 Sistema de Cadastro de Clientes

*Projeto iniciado no 1º semestre do curso de Análise e Desenvolvimento de Sistemas — agora na **versão 3.0**, como aplicação web completa com login social (Gmail, Hotmail, celular), verificação de identidade, autenticação em dois fatores e API com tokens de acesso.*

![Status](https://img.shields.io/badge/Status-v3.0-brightgreen?style=for-the-badge)
![Linguagem](https://img.shields.io/badge/Python-3.10+-yellow?style=for-the-badge)
![Framework](https://img.shields.io/badge/Flask-3-black?style=for-the-badge)
![Database](https://img.shields.io/badge/Database-SQLite-blue?style=for-the-badge)
![Testes](https://img.shields.io/badge/Testes-pytest-success?style=for-the-badge)

---

### 🛠️ Tecnologias e Ferramentas Utilizadas

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![Bootstrap](https://img.shields.io/badge/Bootstrap-7952B3?style=for-the-badge&logo=bootstrap&logoColor=white)
![Pytest](https://img.shields.io/badge/Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)
![Git](https://img.shields.io/badge/Git-F05032?style=for-the-badge&logo=git&logoColor=white)

</div>

---

## 🎯 Sobre o Projeto

O objetivo continua o mesmo: **cadastrar e gerenciar clientes** com dados persistidos em SQLite.
A versão 2.0 transformou o antigo menu de terminal em um **sistema web profissional**, com autenticação de usuários, permissões por papel (usuário / administrador), auditoria de ações e interface responsiva com tema claro e escuro.

A versão 3.0 adiciona **login com Gmail, Hotmail/Outlook e celular (SMS)**, **verificação de identidade** (nome completo, CPF, RG ou CNPJ e maioridade), **autenticação em dois fatores** e uma **API REST protegida por tokens de acesso**.

---

## ✨ Funcionalidades

### 👥 Clientes
| Status | Funcionalidade |
| :---: | :--- |
| ✅ | Cadastrar, visualizar, editar e excluir clientes (CRUD completo) |
| ✅ | Campos: nome, e-mail, telefone, CPF, cidade, UF e observações |
| ✅ | Validação de e-mail, telefone e **CPF (dígitos verificadores)** |
| ✅ | Bloqueio de e-mail e CPF duplicados |
| ✅ | Máscaras automáticas de CPF e telefone |
| ✅ | Busca por nome, e-mail, cidade, telefone ou CPF |
| ✅ | Filtro por estado, "só os meus", ordenação e paginação |
| ✅ | Exportação para **CSV** (compatível com Excel) respeitando os filtros |
| ✅ | Painel inicial com indicadores e clientes recentes |

### 🔐 Usuários e login
| Status | Funcionalidade |
| :---: | :--- |
| ✅ | Cadastro de **pessoa física** (CPF + RG) ou **empresa** (CNPJ + razão social + CPF do responsável) |
| ✅ | **Somente maiores de 18 anos** podem criar conta (data de nascimento validada) |
| ✅ | Validação de **nome completo** (nome e sobrenome), **CPF** e **CNPJ** (dígitos verificadores) e **RG** (formato) |
| ✅ | CPF e CNPJ únicos: o mesmo documento não abre duas contas |
| ✅ | Login por **usuário ou e-mail** + senha |
| ✅ | **Entrar com Google (Gmail)** e **Microsoft (Hotmail / Outlook / Live)** — OAuth 2.0 com PKCE |
| ✅ | **Entrar com celular**: código de 6 dígitos por SMS |
| ✅ | **Conexões**: vincular/desvincular Google, Microsoft e celular na própria conta |
| ✅ | **Verificação em duas etapas (2FA)** com app autenticador (QR code) + 10 códigos de recuperação |
| ✅ | **Tokens de acesso** pessoais para a API, com permissão (leitura/escrita), validade e revogação |
| ✅ | Senhas com **hash seguro** (Werkzeug / scrypt) e política de senha com medidor de força |
| ✅ | **Bloqueio temporário** após 5 tentativas inválidas (senha, SMS ou 2FA) |
| ✅ | Contas antigas são levadas a **completar o cadastro** (documentos e maioridade) no próximo login |
| ✅ | O **primeiro usuário cadastrado vira administrador** automaticamente |

### 🛡️ Área administrativa
| Status | Funcionalidade |
| :---: | :--- |
| ✅ | Painel com estatísticas: clientes, usuários ativos, logins e falhas do dia |
| ✅ | Gráfico de novos clientes nos últimos 7 dias e ranking de usuários |
| ✅ | Gerenciar usuários: criar, editar, promover a admin, ativar/desativar, excluir |
| ✅ | Redefinir senha (com gerador de senha forte) e desbloquear contas |
| ✅ | Ver identidade (documentos mascarados), contas conectadas e status de 2FA de cada usuário |
| ✅ | Redefinir o 2FA de quem perdeu o celular e revogar todos os tokens de um usuário |
| ✅ | Proteções: o admin não remove o próprio acesso e sempre resta 1 admin ativo |
| ✅ | **Trilha de auditoria** com filtro por ação, usuário, detalhes e IP |

### 🧱 Segurança e qualidade
- Proteção **CSRF** em todos os formulários; login social com parâmetro `state` + **PKCE**.
- Códigos SMS, códigos de recuperação e tokens de API são guardados **apenas como hash**.
- Códigos TOTP não podem ser reutilizados; códigos SMS expiram em 10 min, aceitam 5 tentativas e têm limite de reenvio.
- Login por celular e login social não revelam se um número/e-mail está cadastrado nem vinculam contas automaticamente por e-mail.
- Documentos aparecem **mascarados** para administradores (LGPD).
- Cookies de sessão `HttpOnly` + `SameSite`, expiração em 8 horas.
- Cabeçalhos de segurança (`X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`).
- Proteção contra *open redirect* no login e contra *CSV injection* na exportação.
- Consultas SQL 100% parametrizadas (sem SQL injection).
- **Permissões:** usuários comuns excluem apenas os clientes que cadastraram; administradores excluem qualquer um.
- **Migração automática:** bancos da versão 1.0 (terminal) são atualizados sem perder dados.
- Funciona **offline** — Bootstrap e ícones vêm embutidos no projeto.
- Suíte de **testes automatizados** com pytest.

---

## 📂 Estrutura dos Arquivos

```
cadastro_clientes/
├── 📜 main.py                 # Ponto de entrada (inicia o servidor)
├── 📂 app/
│   ├── __init__.py            # Criação da aplicação, configuração e filtros
│   ├── db.py                  # Banco de dados, schema, migração e comandos CLI
│   ├── auth.py                # Cadastro, login (senha, Google, Microsoft, SMS), 2FA e logout
│   ├── conta.py               # Perfil, segurança, conexões e tokens de acesso
│   ├── api.py                 # API REST v1 (autenticada por token)
│   ├── oauth.py               # Login social Google / Microsoft (OAuth 2.0 + PKCE)
│   ├── totp.py                # 2FA: códigos TOTP, QR code e códigos de recuperação
│   ├── sms.py                 # Envio/validação de códigos SMS (console ou Twilio)
│   ├── clientes.py            # CRUD de clientes, busca e exportação CSV
│   ├── admin.py               # Painel admin, usuários e auditoria
│   ├── security.py            # CSRF, decorators de acesso e cabeçalhos
│   ├── validators.py          # Validação de nome, idade, CPF, RG, CNPJ, e-mail, celular e senha
│   ├── 📂 templates/          # Páginas HTML (Jinja2)
│   └── 📂 static/             # CSS, JavaScript e bibliotecas (Bootstrap)
├── 📂 tests/                  # Testes automatizados (pytest)
├── 📂 database/
│   └── 💾 cadastro.db         # Banco SQLite (criado automaticamente)
├── 📄 requirements.txt        # Dependências
├── 📄 requirements-dev.txt    # Dependências de desenvolvimento (testes)
└── 📄 .env.example            # Exemplo de variáveis de ambiente
```

---

## 🚀 Como Executar o Projeto

### ✅ Pré-requisito
- 🐍 **Python 3.10+** instalado

### Passo a passo

```bash
# 1. Clone o repositório e entre na pasta
git clone https://github.com/ileekhan/cadastro_clientes.git
cd cadastro_clientes

# 2. Crie e ative um ambiente virtual
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Execute o sistema
python main.py
```

Acesse **http://127.0.0.1:5000** no navegador.

> 💡 No primeiro acesso, clique em **"Cadastre-se"**: a primeira conta criada se torna automaticamente o **administrador** do sistema.

### 🔑 Ativar login com Gmail, Hotmail e SMS

Copie `.env.example` para `.env` e preencha as chaves (o arquivo é lido automaticamente):

- **Google (Gmail):** crie um *ID do cliente OAuth* (tipo "Aplicativo da Web") no [Google Cloud Console](https://console.cloud.google.com/apis/credentials) com o redirecionamento `http://127.0.0.1:5000/auth/oauth/google/retorno`.
- **Microsoft (Hotmail/Outlook):** registre um aplicativo no [Microsoft Entra](https://entra.microsoft.com) com o redirecionamento (Web) `http://127.0.0.1:5000/auth/oauth/microsoft/retorno` e crie um segredo do cliente.
- **SMS:** por padrão (`SMS_PROVEDOR=console`) o código aparece **no terminal do servidor** — ótimo para testar. Para envio real, use `SMS_PROVEDOR=twilio` com as credenciais do [Twilio](https://www.twilio.com).

Enquanto Google/Microsoft não estiverem configurados, os botões aparecem esmaecidos e avisam que o método não está disponível.

### 👑 Criar um administrador pelo terminal (opcional)

```bash
flask --app main criar-admin
```

### 🧪 Rodar os testes

```bash
pip install -r requirements-dev.txt
pytest
```

---

## ⚙️ Configuração (variáveis de ambiente)

| Variável | Padrão | Descrição |
| :--- | :--- | :--- |
| `SECRET_KEY` | gerada em `instance/secret_key` | Chave usada para assinar a sessão. Defina uma própria em produção. |
| `DATABASE` | `database/cadastro.db` | Caminho do arquivo SQLite. |
| `PERMITIR_REGISTRO` | `1` | `0` desativa o cadastro público (só admins criam contas). |
| `SESSION_COOKIE_SECURE` | `0` | `1` em produção com HTTPS. |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Endereço do servidor. |
| `FLASK_DEBUG` | `0` | `1` ativa o modo de desenvolvimento. |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | — | Credenciais do login com Google. |
| `MICROSOFT_CLIENT_ID` / `MICROSOFT_CLIENT_SECRET` | — | Credenciais do login com Microsoft. |
| `MICROSOFT_TENANT` | `consumers` | `consumers` (Hotmail/Outlook pessoal) ou `common`. |
| `OAUTH_REDIRECT_BASE` | — | Endereço público usado nos redirecionamentos OAuth em produção. |
| `SMS_PROVEDOR` | `console` | `console` (código no terminal) ou `twilio`. |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` / `TWILIO_FROM` | — | Credenciais do Twilio. |

> ⚠️ `python main.py` usa o servidor de desenvolvimento do Flask. Para publicar na internet, use um servidor WSGI (ex.: `waitress-serve --call app:create_app` ou `gunicorn "app:create_app()"`) atrás de HTTPS.

---

## 🔌 API REST

Crie um token em **Minha conta → Tokens de acesso** e envie-o no cabeçalho `Authorization`:

```bash
curl -H "Authorization: Bearer cc_SEU_TOKEN" http://127.0.0.1:5000/api/v1/clientes
```

| Método | Rota | Descrição | Permissão |
| :--- | :--- | :--- | :---: |
| `GET` | `/api/v1/me` | Dados do dono do token | leitura |
| `GET` | `/api/v1/clientes?q=&estado=&pagina=&por_pagina=` | Lista paginada com busca | leitura |
| `GET` | `/api/v1/clientes/<id>` | Detalhe de um cliente | leitura |
| `POST` | `/api/v1/clientes` | Cria cliente (JSON) | escrita |
| `PUT` / `PATCH` | `/api/v1/clientes/<id>` | Atualiza (total / parcial) | escrita |
| `DELETE` | `/api/v1/clientes/<id>` | Exclui | escrita |

Respostas de erro seguem o formato `{"erro": "...", "detalhes": [...]}` com os códigos HTTP 400, 401, 403, 404 e 422.

---

## 👤 Papéis e permissões

| Ação | Usuário | Administrador |
| :--- | :---: | :---: |
| Ver, buscar e exportar clientes | ✅ | ✅ |
| Cadastrar e editar clientes | ✅ | ✅ |
| Excluir clientes que **cadastrou** | ✅ | ✅ |
| Excluir **qualquer** cliente | ❌ | ✅ |
| Painel administrativo e auditoria | ❌ | ✅ |
| Gerenciar usuários, redefinir 2FA, revogar tokens | ❌ | ✅ |
| Criar tokens de API e usar a API | ✅ | ✅ |

---

## 🗄️ Detalhes Técnicos

- **Arquitetura:** Flask com *application factory* e *blueprints* (`auth`, `clientes`, `admin`).
- **Banco:** SQLite com tabelas `usuarios`, `clientes`, `logs`, `contas_vinculadas`, `tokens_api`, `codigos_recuperacao` e `codigos_sms`, com chaves estrangeiras e índices únicos (CPF, CNPJ, celular verificado).
- **Migração automática:** bancos das versões 1.0 e 2.0 são atualizados ao iniciar, sem perder dados.
- **Persistência:** os dados ficam em `database/cadastro.db` (ignorado pelo Git, pois contém dados pessoais e hashes de senha).
- **Interface:** Bootstrap 5 + Bootstrap Icons, layout responsivo e tema claro/escuro.

---

<div align="center">

Feito com 💙 por **Leekhan**

</div>
