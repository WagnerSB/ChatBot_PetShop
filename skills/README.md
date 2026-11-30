# Skills do atendente virtual

Instruções de comportamento do agente, separadas por grupo de regras. O prompt do
sistema é montado a partir destes arquivos por `app/core/skills.py`, sempre na mesma
ordem, para manter um prefixo estável e favorecer o cache de entrada do Gemini.

| Skill | Arquivo | Quando se aplica | Regras de negócio |
| --- | --- | --- | --- |
| Atendimento | [atendimento.md](atendimento.md) | Todas as conversas | RN01–RN03, RN24–RN27 |
| Formato | [formato.md](formato.md) | Em toda resposta ao cliente | RN03, RN22 |
| Propostas | [propostas.md](propostas.md) | Antes de preparar, confirmar ou registrar uma operação | RN07, RN08, RN19, RN20, RN22, RN23 |
| Datas e horários | [datas_horarios.md](datas_horarios.md) | Ao interpretar ou validar datas, horários e funcionamento | RN07, RN11 |
| Banho e tosa | [banho_tosa.md](banho_tosa.md) | Quando o assunto for banho ou tosa | RN02, RN04–RN08 |
| Hotel | [hotel.md](hotel.md) | Quando o assunto for hospedagem | RN09–RN14 |
| Produtos | [produtos.md](produtos.md) | Quando o assunto for venda de produtos | RN15–RN21 |

## Ordem da requisição

1. Skills comuns a qualquer conversa: atendimento, formato, propostas e datas.
2. Índice das skills, com links para todos os arquivos.
3. Skills dos setores: banho e tosa, hotel e produtos.
4. Bloco `[Contexto atual]` com a data e a hora, no fim da mensagem mais recente
   do cliente (fora do prompt do sistema).

Essa ordem mantém o prefixo do prompt estável entre mensagens e deixa apenas o
bloco de contexto variando a cada turno.
