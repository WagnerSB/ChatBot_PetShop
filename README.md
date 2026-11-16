# ChatBot_PetShop

Agente de IA para atendimento de um pet shop (Trabalho Final de Programação com Agentes, 2026/2).

As instruções de trabalho do projeto estão em [`AGENTS.md`](AGENTS.md).

## Como executar

```bash
# criar o ambiente virtual (uma vez)
python3 -m venv .venv

# ativar o ambiente virtual
.venv\Scripts\activate

# instalar dependências
pip install -r requirements.txt

# criar o .env a partir do exemplo
cp .env.example .env

# gerar uma chave secreta e copiá-la para DJANGO_SECRET_KEY no .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"

# aplicar migrações do banco (SQLite em desenvolvimento)
cd app && python manage.py migrate

# iniciar o servidor em http://127.0.0.1:8000/
cd app && python manage.py runserver
```

A rota raiz responde `Hello, World!`.

## Seed

Para popular o banco com dados de demonstração:

```bash
cd app && python manage.py seed
```

O comando é idempotente e pode ser executado novamente sem duplicar registros. Os produtos,
preços e estoques são fictícios; ajuste-os pelo admin antes de usar dados reais.

## Admin

Categorias, produtos, serviços, preços, adicionais e diárias de hotel podem ser cadastrados pelo
admin:

```bash
cd app && python manage.py createsuperuser
```

Depois acesse `http://127.0.0.1:8000/admin/`.

## Testes

```bash
cd app && python manage.py test
```
