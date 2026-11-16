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
- **Princípio central:** o agente **propõe**. Nenhum agendamento, reserva ou venda é efetivado sem
  aprovação humana explícita.

## 2. Estado atual e estrutura

Projeto em fase de estruturação: ainda não há código de aplicação. As pastas `app/`, `skills/` e
`artigos/` existem apenas com `.gitkeep`.

| Caminho | Conteúdo |
| --- | --- |
| `app/` | Código do agente, ferramentas e integrações (stack a definir). |
| `skills/` | Skills / instruções de comportamento do agente. |
| `artigos/` | Pesquisa, referências e material de apoio. |
| `registros/` | Diário do projeto: `alteracoes.md` (histórico global) e um arquivo por integrante. |
| `proposta.md` | Escopo, hipótese e cenário do trabalho. |

Ao introduzir linguagem, framework, banco de dados ou comandos, **atualize as seções 3, 6 e 7**
deste arquivo na mesma alteração.

## 3. Comandos

Ainda não definidos (não há código executável). Quando existirem, documente aqui os comandos de
instalação, execução, testes e lint, por exemplo:

```bash
# instalar dependências
# rodar a aplicação
# rodar os testes
# rodar o lint / formatação
```

Não invente comandos: se um comando não existe, diga que não existe em vez de improvisar.

## 4. Regra obrigatória: registro de modificações

Toda modificação no projeto deve ser registrada em [`registros/alteracoes.md`](registros/alteracoes.md).
A regra vale para **qualquer** alteração, incluindo:

- criação, edição ou exclusão de arquivos;
- mudanças no código-fonte e nas ferramentas;
- criação ou modificação de skills;
- alterações na estrutura ou no schema do PostgreSQL;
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
- **Dados sensíveis:** nunca versionar `.env`, credenciais, dumps de banco ou dados reais de clientes.
- **Dependências:** justifique qualquer nova dependência no registro de alterações.

## 7. Limites — não faça

- **Não** efetivar agendamento, reserva ou venda sem aprovação humana explícita.
- **Não** inventar disponibilidade, horários, preços, estoque, vacinas ou dados de animais. Falta de
  informação é uma resposta válida: pergunte ou registre a pendência.
- **Não** ignorar partes de uma solicitação com múltiplas intenções.
- **Não** apagar, reescrever ou reordenar entradas de `registros/`.
- **Não** commitar segredos nem dados pessoais reais.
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