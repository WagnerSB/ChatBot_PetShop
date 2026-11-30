# AGENTS.md

Guia de trabalho para agentes de IA (Claude Code, Codex, Cursor, Copilot, OpenCode e equivalentes).

Este é o **arquivo canônico** de instruções do projeto. Outros arquivos de convenção apenas
apontam para cá — `CLAUDE.md` importa este arquivo e não deve conter regras próprias.

---

## 1. Visão geral

Agente de IA para atendimento de um **pet shop** (Trabalho Final de Programação com Agentes, 2026/2).

O agente interpreta solicitações de clientes em linguagem natural, separa as múltiplas intenções
de uma mesma mensagem (hotel, banho e tosa, venda de produtos), identifica informações pendentes
e consulta os dados de cada setor para propor atendimentos e agendamentos.

- **Contexto completo:** [`proposta.md`](proposta.md) — curiosidade, pergunta de pesquisa, hipótese e cenário.
- **Integrantes:** Frederico Parise Taufer, Leopoldo Neto Rodrigues, Wagner Schröer Bagatini.
- **Stack:** Python 3.14 + Django 6.1, com SQLite em desenvolvimento. O agente usa o
  Google Gemini pelo SDK oficial `google-genai`.
- **Princípio central:** o agente **propõe**. Nenhum agendamento, reserva ou venda é efetivado sem
  aprovação humana explícita.

## 2. Estado atual e estrutura

Projeto em fase de estruturação. O esqueleto Django já existe e responde `Hello, World!` na rota
raiz, e o catálogo inicial de produtos e serviços está modelado. O agente já conversa pelo console
e consulta o catálogo, mas ainda não registra agendamentos, reservas ou pedidos no banco: ele apenas
cria propostas pendentes de aprovação. Cada operação passa por um rascunho apresentado ao cliente; o
registro da proposta só acontece após uma confirmação explícita, e datas passadas são recusadas. Uma
mesma solicitação pode reunir banho e tosa, hotel e produtos: o agente mantém um rascunho por
operação, apresenta todos juntos e, confirmado o resumo, registra as propostas de uma vez.

O catálogo fica em `app/core/models.py`: categorias e produtos (com estoque), serviços e preços por
porte para cães, adicionais de serviço e diárias de hotel. Os dados são expostos somente para leitura
em `/api/v1/` (agregado `catalog/`, listas e detalhes).

O atendimento fica em `app/core/agent.py` (conversa, prompt e laço de ferramentas), com consultas em
`app/core/catalog.py` e os canais em `app/core/channels/` (hoje, console). As regras de comportamento
são arquivos markdown em `skills/`, carregados por `app/core/skills.py`; o prompt do sistema é
estático e a data/hora atuais vão no bloco `[Contexto atual]` da mensagem do cliente, para favorecer
o cache de entrada do Gemini. A
integração com o Gemini é isolada em `GeminiBrain`; os testes usam um `Brain` simulado e não acessam
a rede. Disponibilidade, agendamentos, pagamentos e entrega ainda não foram modelados.

| Caminho | Conteúdo |
| --- | --- |
| `app/` | Projeto Django (`config/`) e app `core/` — modelos de catálogo, agente (`agent.py`), consultas (`catalog.py`), skills (`skills.py`) e canais de conversa (`channels/`). |
| `skills/` | Regras de comportamento do agente em markdown, separadas por grupo e indexadas no prompt do sistema. |
| `artigos/` | Pesquisa, referências e material de apoio. |
| `registros/` | Diário do projeto: `alteracoes.md` (histórico global) e um arquivo por integrante. |
| `proposta.md` | Escopo, hipótese e cenário do trabalho. |
| `requirements.txt` | Dependências Python do projeto. |

Ao introduzir linguagem, framework, banco de dados ou comandos, **atualize as seções 3, 6 e 7**
deste arquivo na mesma alteração.

## 3. Comandos

Requisitos: Python 3.14+ e as dependências de `requirements.txt` (Django 6.1).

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

# popular o banco com dados de demonstração (idempotente)
cd app && ../.venv/bin/python manage.py seed

# criar usuário para acessar o admin em http://127.0.0.1:8000/admin/
cd app && ../.venv/bin/python manage.py createsuperuser

# rodar a aplicação em http://127.0.0.1:8000/
cd app && ../.venv/bin/python manage.py runserver

# conversar com o atendente virtual no terminal (exige GEMINI_API_KEY no .env)
cd app && ../.venv/bin/python manage.py chat

# rodar os testes
cd app && ../.venv/bin/python manage.py test

# checar configuração e modelos
cd app && ../.venv/bin/python manage.py check
```

Não há lint ou formatador configurado; não invente comandos que não existem.

## 4. Regra obrigatória: registro de modificações

Toda modificação no projeto deve ser registrada em [`registros/alteracoes.md`](registros/alteracoes.md).
A regra vale para **qualquer** alteração, incluindo:

- criação, edição ou exclusão de arquivos;
- mudanças no código-fonte e nas ferramentas;
- criação ou modificação de skills;
- alterações na estrutura ou no schema do banco de dados;
- mudanças em consultas SQL, configurações e documentação;
- correções de bugs e melhorias de funcionamento.

### 4.1 Formato da entrada

Adicione **ao final** do arquivo, sem apagar ou reescrever entradas anteriores:

```markdown
## [AAAA-MM-DD HH:MM] - Título da modificação

**Descrição:**
- O que foi realizado.
- Quais funcionalidades foram criadas, alteradas ou corrigidas.

**Arquivos modificados:**
- `caminho/do/arquivo.py` — descrição da alteração.
```

### 4.2 Regras do registro

1. Nunca faça uma modificação sem gerar o respectivo registro.
2. Sempre acrescente ao final; o histórico é imutável.
3. Use a data e o horário reais da execução.
4. Seja objetivo, mas detalhado o suficiente para outra pessoa entender a mudança.
5. Registre também tentativas que não funcionaram, explicando o problema.
6. Modificações relacionadas podem ser agrupadas em uma única entrada, desde que todas sejam descritas.
7. Não afirme que testes foram executados quando isso não aconteceu.
8. Se não for possível atualizar o registro, avise o usuário explicitamente e **não** considere a tarefa concluída.

## 5. Fluxo de trabalho

1. Leia `AGENTS.md` (este arquivo), `proposta.md` e o final de `registros/alteracoes.md`.
2. Verifique o estado real do repositório antes de assumir que algo já existe.
3. Faça a menor mudança que resolve o problema; preserve o trabalho existente.
4. Execute as verificações disponíveis (seção 3) ou declare que não há como verificar.
5. Registre a alteração em `registros/alteracoes.md`.
6. Só então relate a conclusão ao usuário.

## 6. Convenções

- **Idioma:** português do Brasil em documentação, registros, mensagens de interface e conteúdo das
  skills. Identificadores de código, nomes de tabelas e mensagens de API em inglês.
- **Markdown:** um assunto por arquivo, títulos `##`/`###`, listas curtas, caminhos em `code`.
- **Commits:** Conventional Commits no imperativo (`docs:`, `feat:`, `fix:`, `refactor:`, `chore:`),
  seguindo o histórico do repositório. Um commit por assunto.
- **Python/Django:** siga PEP 8 e as convenções do Django (views, URLs, models e migrações);
  identificadores em inglês e mensagens de interface em português.
- **Dados sensíveis:** nunca versionar `.env`, credenciais, dumps de banco ou dados reais de clientes.
- **Dependências:** justifique qualquer nova dependência no registro de alterações.

## 7. Limites — não faça

- **Não** efetivar agendamento, reserva ou venda sem aprovação humana explícita.
- **Não** inventar disponibilidade, horários, preços, estoque, vacinas ou dados de animais. Falta de
  informação é uma resposta válida: pergunte ou registre a pendência.
- **Não** ignorar partes de uma solicitação com múltiplas intenções.
- **Não** apagar, reescrever ou reordenar entradas de `registros/`.
- **Não** commitar segredos nem dados pessoais reais.
- **Não** versionar `.venv/`, `db.sqlite3` ou outros artefatos locais de execução.
- **Não** alterar o schema do banco sem criar a migração Django correspondente.
- **Não** afirmar que algo foi testado, validado ou executado sem evidência.
- **Não** reestruturar pastas ou renomear arquivos centrais sem pedido explícito.

## 8. Definição de pronto

Uma tarefa só está concluída quando:

- [ ] o objetivo pedido foi atendido (ou a impossibilidade foi explicada);
- [ ] as mudanças são as menores possíveis e seguem as convenções da seção 6;
- [ ] as verificações disponíveis foram executadas ou declaradas como inexistentes;
- [ ] `registros/alteracoes.md` recebeu a entrada correspondente;
- [ ] `AGENTS.md` foi atualizado se comandos, stack ou estrutura mudaram.

# Referências

Caso necessário, as regras de negócio devem ser acessadas no arquivo "docs/regras_negocio_pet_shop.md"