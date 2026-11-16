# ChatBot_PetShop

Agente de IA para atendimento de um pet shop (Trabalho Final de Programação com Agentes, 2026/2).

As instruções de trabalho do projeto estão em [`AGENTS.md`](AGENTS.md).

## Como executar

```bash
# criar o ambiente virtual (uma vez)
python3 -m venv .venv

# instalar dependências
.venv/bin/pip install -r requirements.txt

# criar o .env a partir do exemplo
cp .env.example .env

# gerar uma chave secreta e copiá-la para DJANGO_SECRET_KEY no .env
.venv/bin/python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# aplicar migrações do banco (SQLite em desenvolvimento)
cd app && ../.venv/bin/python manage.py migrate

# iniciar o servidor em http://127.0.0.1:8000/
cd app && ../.venv/bin/python manage.py runserver
```

A rota raiz responde `Hello, World!`.

## Testes

```bash
cd app && ../.venv/bin/python manage.py test
```
