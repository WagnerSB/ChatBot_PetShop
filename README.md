# ChatBot_PetShop

Agente de IA para atendimento de um pet shop (Trabalho Final de Programação com Agentes, 2026/2).

Django com SQLite, agente Gemini pelo SDK `google-genai`, catálogo consultado no banco e propostas que só viram agendamento, reserva ou pedido depois da aprovação de um atendente humano. As regras de negócio são validadas no servidor, e a suíte de testes cobre as regras RN01 a RN27.

As instruções de trabalho do projeto estão em [`AGENTS.md`](AGENTS.md).

## Artigo

[Resultados e aprendizados de um agente de IA para atendimento em pet shop com validação no servidor (PDF)](artigos/Resultados%20e%20aprendizados%20de%20um%20agente%20de%20IA%20para%20atendimento%20em%20pet%20shop%20com%20valida%C3%A7%C3%A3o%20no%20servidor.pdf)

## Como executar

```bash
# criar o ambiente virtual (uma vez)
python3 -m venv .venv

# ativar o ambiente virtual (Windows)
.venv\Scripts\activate
# no Linux ou macOS: source .venv/bin/activate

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

## Atendente no console

O agente conversa no terminal e consulta o catálogo do banco de dados. Para usar, informe uma chave
do Google Gemini no `.env` (obtida em [https://aistudio.google.com/apikey](https://aistudio.google.com/apikey)):

```bash
# .env
GEMINI_API_KEY=sua-chave
# opcional, padrão comentado no .env.example
GEMINI_MODEL=gemini-3.5-flash-lite
```

```bash
cd app && python manage.py chat
```

Durante a conversa, `/ajuda` mostra os comandos, `/limpar` reinicia o histórico e `/sair` encerra.

O agente apenas **propõe**: agendamentos, reservas e pedidos aparecem como propostas pendentes e não
são gravados no banco. Nada é efetivado sem aprovação de um atendente humano. Antes de registrar, ele
apresenta um rascunho em texto simples e espera a confirmação explícita do cliente. Datas são aceitas
de hoje até um ano à frente, sempre no formato `dd/mm/aaaa`, e datas passadas são recusadas. Uma
mensagem pode reunir banho e tosa, hotel e produtos: o agente prepara uma proposta por operação,
apresenta todos os resumos juntos e, depois de uma única confirmação, registra todas as propostas.
Com mais de uma operação, o resumo termina com o total estimado, somado pelo próprio servidor.

As regras de comportamento ficam em [`skills/`](skills/README.md), separadas por grupo e carregadas
por `app/core/skills.py`. O prompt do sistema é totalmente estático; a data e a hora atuais vão no
bloco `[Contexto atual]` da mensagem mais recente do cliente, para favorecer o cache de entrada do
Gemini.

## Atualizar um banco existente

O `db.sqlite3` é local e não versionado; cada desenvolvedor mantém o seu. Depois de atualizar o
código, aplique as migrações:

```bash
git pull

# ative o ambiente virtual (veja "Como executar")
pip install -r requirements.txt

cd app
python manage.py migrate
python manage.py seed  # opcional: garante os dados de demonstração
```

O `migrate` aplica as migrações que já estão no repositório; não é necessário rodar
`makemigrations` para atualizar o banco. Se a saída for `No migrations to apply`, o banco já está
atualizado.

Se o `.env.example` ganhou novas variáveis, compare com o seu `.env` e atualize-o.

## API de leitura

O catálogo pode ser consultado por rotas `GET` em `/api/v1/`:

| Rota                       | Conteúdo                                                                      |
| -------------------------- | ------------------------------------------------------------------------------ |
| `/api/v1/catalog/`       | Categorias, produtos, serviços, adicionais e diárias em uma única resposta. |
| `/api/v1/categories/`    | Categorias de produtos.                                                        |
| `/api/v1/products/`      | Lista de produtos.                                                             |
| `/api/v1/products/<id>/` | Detalhe de um produto.                                                         |
| `/api/v1/services/`      | Serviços com preços por porte e adicionais.                                  |
| `/api/v1/services/<id>/` | Detalhe de um serviço.                                                        |
| `/api/v1/add-ons/`       | Adicionais de serviço.                                                        |
| `/api/v1/hotel-rates/`   | Diárias de hotel por porte.                                                   |

Exemplo:

```bash
curl http://127.0.0.1:8000/api/v1/catalog/
```

As rotas são públicas e somente leitura; métodos como `POST`, `PUT` e `DELETE` retornam `405`.
Preços são retornados como texto (`"120.00"`) para preservar a precisão. Os registros incluem
`is_active` para que o consumidor decida o que pode ser oferecido.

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

### Cenários de avaliação

Roteiros manuais de conversa, incluindo casos-limite de espécie, porte, datas,
horários, confirmação e múltiplas intenções, estão em
[`docs/cenarios_avaliacao.md`](docs/cenarios_avaliacao.md).

## Documentação

- [`docs/regras_negocio_pet_shop.md`](docs/regras_negocio_pet_shop.md): regras de negócio RN01 a RN27.
- [`docs/relatorio_testes.md`](docs/relatorio_testes.md): relatório da suíte de testes automatizados.
- [`docs/relatorio_chat_gemini.md`](docs/relatorio_chat_gemini.md) e [`docs/transcricoes_chat_gemini.md`](docs/transcricoes_chat_gemini.md): avaliação do agente em conversas reais com o Gemini.
- [`skills/`](skills/README.md): regras de comportamento do agente, separadas por assunto.
