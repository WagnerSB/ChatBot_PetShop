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
