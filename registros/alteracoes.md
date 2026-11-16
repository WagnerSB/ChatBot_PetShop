# Registro de alterações

## [2026-11-16 19:18] - Padronização dos arquivos de instrução para agentes

**Descrição:**
- Renomeado `AGENT.md` para `AGENTS.md` (nome padrão da indústria para instruções de agentes de IA), preservando a regra obrigatória de registro de modificações.
- Reescrito o conteúdo no formato padrão de mercado: visão geral, estado atual e estrutura, comandos, regras do projeto, fluxo de trabalho, convenções, limites (o que não fazer) e definição de pronto.
- Criado `CLAUDE.md` como arquivo de ponte, que importa `AGENTS.md` via sintaxe `@AGENTS.md`, evitando duplicação de regras.
- Nenhuma regra de negócio foi removida; apenas reorganizada e complementada.

**Arquivos modificados:**
- `AGENTS.md` — renomeado de `AGENT.md` e reestruturado conforme o padrão `AGENTS.md`.
- `CLAUDE.md` — criado, apontando para `AGENTS.md`.
- `registros/alteracoes.md` — criado com esta entrada (o arquivo existia vazio).

## [2026-11-16 19:36] - Estrutura inicial Django com Hello World

**Descrição:**
- Criado o ambiente virtual `.venv` com Python 3.14 e Django 6.1.3 (não versionado).
- Gerado o projeto Django em `app/` (pacote `config/`) e o app `core/`.
- Adicionada a rota raiz `/`, atendida por `core.views.hello_world`, que responde `Hello, World!`.
- Configurados idioma `pt-br` e fuso horário `America/Sao_Paulo`.
- Adicionado teste automatizado da view e criados `requirements.txt` e `.gitignore`.
- Verificações executadas: `manage.py check` sem problemas, `manage.py test` com 1 teste aprovado, `manage.py migrate` aplicando as migrações padrão e `runserver` respondendo `Hello, World!` via `curl`.
- Django 6.1.3 foi escolhido por ser compatível com o Python 3.14 disponível no ambiente.

**Arquivos modificados:**
- `requirements.txt` — criado, fixando `Django==6.1.3`.
- `.gitignore` — criado para ignorar `.venv/`, `__pycache__/`, `db.sqlite3`, `.env` e artefatos locais.
- `app/manage.py` — criado pelo Django para execução de comandos administrativos.
- `app/config/settings.py` — criado pelo Django; adicionado o app `core` e definidos idioma e fuso.
- `app/config/urls.py` — criado pelo Django; rota raiz passou a incluir `core.urls`.
- `app/config/asgi.py` e `app/config/wsgi.py` — criados pelo Django (pontos de entrada ASGI/WSGI).
- `app/core/views.py` — criada a view `hello_world`.
- `app/core/urls.py` — criado com a rota raiz nomeada `hello-world`.
- `app/core/tests.py` — criado teste que valida status 200 e corpo `Hello, World!`.
- `app/core/apps.py`, `app/core/admin.py`, `app/core/models.py`, `app/core/migrations/__init__.py` — criados pelo Django como esqueleto do app.
- `app/.gitkeep` — removido, pois a pasta agora contém código.
- `AGENTS.md` — atualizadas stack, estrutura, comandos, convenções e limites.
- `README.md` — adicionadas instruções de execução e testes.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 19:44] - Configurações sensíveis movidas para .env

**Descrição:**
- Removida a `SECRET_KEY` fixa de `app/config/settings.py`; a chave agora é lida de `DJANGO_SECRET_KEY` e a aplicação falha com mensagem clara se ela não estiver definida.
- Adicionado `python-dotenv==1.2.4` para carregar o `.env` da raiz do projeto; dependência leve e amplamente usada para variáveis locais de ambiente.
- `DEBUG` e `ALLOWED_HOSTS` passaram a ser configuráveis por `DJANGO_DEBUG` e `DJANGO_ALLOWED_HOSTS`.
- Criado `.env.example` versionável com valores de exemplo e instruções para gerar a chave.
- Criado `.env` local com uma chave nova gerada por `get_random_secret_key`, permissão `600` e fora do versionamento.
- A chave antiga foi removida do código, mas permanece no histórico do commit `51ccb1d`; por ter sido exposta, deve ser tratada como descartável (era uma chave de desenvolvimento).
- Verificações executadas após a mudança: `manage.py check` sem problemas e `manage.py test` com 1 teste aprovado.
- O servidor de desenvolvimento que estava em execução falhou durante o autoreload porque `settings.py` foi alterado antes da criação do `.env`; depois da criação do arquivo, os comandos passaram a funcionar.

**Arquivos modificados:**
- `app/config/settings.py` — removida a chave fixa e adicionada leitura de `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` e `DJANGO_ALLOWED_HOSTS` via `.env`.
- `.env.example` — criado com as variáveis necessárias e instrução para gerar a chave.
- `.env` — criado localmente com a chave nova (não versionado).
- `.gitignore` — passou a ignorar `.env.*`, mantendo `.env.example` versionado.
- `requirements.txt` — adicionado `python-dotenv==1.2.4`.
- `README.md` — incluída a criação do `.env` e a geração da chave nos passos de execução.
- `AGENTS.md` — incluída a criação do `.env` e a geração da chave nos comandos.
- `registros/alteracoes.md` — esta entrada.
