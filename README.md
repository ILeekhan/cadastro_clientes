<div align="center">

# 📋 Sistema de Cadastro de Clientes

*Projeto iniciado no 1º semestre do curso de Análise e Desenvolvimento de Sistemas — agora na **versão 2.0**, como aplicação web completa com login, controle de acesso e área administrativa.*

![Status](https://img.shields.io/badge/Status-v2.0-brightgreen?style=for-the-badge)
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
A versão 2.0 transforma o antigo menu de terminal em um **sistema web profissional**, com autenticação de usuários, permissões por papel (usuário / administrador), auditoria de ações e interface responsiva com tema claro e escuro.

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
| ✅ | Cadastro de usuário (nome, usuário, e-mail e senha) |
| ✅ | Login por **usuário ou e-mail** e logout |
| ✅ | Senhas armazenadas com **hash seguro** (Werkzeug / scrypt) — nunca em texto puro |
| ✅ | Política de senha (mín. 8 caracteres, letras e números) com medidor de força |
| ✅ | **Bloqueio temporário** após 5 tentativas de login inválidas (15 min) |
| ✅ | Perfil: editar dados pessoais e alterar a própria senha |
| ✅ | O **primeiro usuário cadastrado vira administrador** automaticamente |

### 🛡️ Área administrativa
| Status | Funcionalidade |
| :---: | :--- |
| ✅ | Painel com estatísticas: clientes, usuários ativos, logins e falhas do dia |
| ✅ | Gráfico de novos clientes nos últimos 7 dias e ranking de usuários |
| ✅ | Gerenciar usuários: criar, editar, promover a admin, ativar/desativar, excluir |
| ✅ | Redefinir senha (com gerador de senha forte) e desbloquear contas |
| ✅ | Proteções: o admin não remove o próprio acesso e sempre resta 1 admin ativo |
| ✅ | **Trilha de auditoria** com filtro por ação, usuário, detalhes e IP |

### 🧱 Segurança e qualidade
- Proteção **CSRF** em todos os formulários.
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
│   ├── auth.py                # Login, cadastro de usuário, logout e perfil
│   ├── clientes.py            # CRUD de clientes, busca e exportação CSV
│   ├── admin.py               # Painel admin, usuários e auditoria
│   ├── security.py            # CSRF, decorators de acesso e cabeçalhos
│   ├── validators.py          # Validação de CPF, e-mail, telefone e senha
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

> ⚠️ `python main.py` usa o servidor de desenvolvimento do Flask. Para publicar na internet, use um servidor WSGI (ex.: `waitress-serve --call app:create_app` ou `gunicorn "app:create_app()"`) atrás de HTTPS.

---

## 👤 Papéis e permissões

| Ação | Usuário | Administrador |
| :--- | :---: | :---: |
| Ver, buscar e exportar clientes | ✅ | ✅ |
| Cadastrar e editar clientes | ✅ | ✅ |
| Excluir clientes que **cadastrou** | ✅ | ✅ |
| Excluir **qualquer** cliente | ❌ | ✅ |
| Painel administrativo e auditoria | ❌ | ✅ |
| Gerenciar usuários | ❌ | ✅ |

---

## 🗄️ Detalhes Técnicos

- **Arquitetura:** Flask com *application factory* e *blueprints* (`auth`, `clientes`, `admin`).
- **Banco:** SQLite com tabelas `usuarios`, `clientes` e `logs`, chaves estrangeiras e índices.
- **Persistência:** os dados ficam em `database/cadastro.db` (ignorado pelo Git, pois contém dados pessoais e hashes de senha).
- **Interface:** Bootstrap 5 + Bootstrap Icons, layout responsivo e tema claro/escuro.

---

<div align="center">

Feito com 💙 por **Leekhan**

</div>
