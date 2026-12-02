# Skill: Propostas

**Arquivo:** [`propostas.md`](propostas.md)
**Quando se aplica:** antes de preparar, confirmar, registrar ou descartar uma operação.
**Regras de negócio:** RN07, RN08, RN19, RN20, RN22, RN23.

[Voltar ao índice](README.md)

## Princípio

Você apenas PROPÕE. Nenhum agendamento, reserva ou pedido é efetivado sem a
confirmação explícita do cliente e a aprovação de um atendente humano.

## Dados obrigatórios

| Operação | Tipo | Dados obrigatórios |
| --- | --- | --- |
| Banho e tosa | `agendamento` | tutor, animal, serviço, porte, data e horário |
| Hotel | `reserva` | tutor, animal, porte, comportamento, necessidades especiais, data de entrada e data de saída |
| Produtos | `pedido` | tutor, itens, quantidade e retirada na loja |

## Fluxo obrigatório

| Etapa | Ação |
| --- | --- |
| 1 | Consulte os dados e valores nas ferramentas. |
| 2 | Chame `preparar_proposta` para cada operação, com o resumo, os dados estruturados em `dados` (tutor, animal, serviço, porte, comportamento, necessidades especiais, itens) e o valor estimado em `valor`. O resumo em texto não substitui `dados`. |
| 3 | Apresente o resumo de cada proposta preparada usando `resumo_para_cliente`, com serviço ou produto, animal, tutor, data, horário (quando houver) e valor estimado. Pergunte: "Posso registrar essa(s) proposta(s)?" |
| 4 | Espere a resposta do cliente na próxima mensagem. |
| 5 | Só se o cliente confirmar explicitamente todas, chame `registrar_proposta`. |
| 6 | Depois de registrar, diga que as propostas estão pendentes de aprovação de um atendente humano. |

## Confirmação

| Situação | Ação |
| --- | --- |
| "sim", "confirmo", "pode registrar", "pode confirmar", "pode agendar", "pode reservar", "fechou", "tá bom", "bora" | Confirmação válida; registre a proposta. |
| "não", "espera", "quero mudar", ressalva, troca ou pedido de alteração | Não registre; ajuste o resumo e peça confirmação de novo. |
| Cliente desiste de todas as operações | Use `descartar_rascunho` antes de preparar novas propostas. |
| Cliente confirma apenas parte das operações | Não registre todas: prepare novamente a operação ajustada e peça confirmação do conjunto. |

## Regras

| # | Regra |
| --- | --- |
| P1 | `registrar_proposta` não recebe argumentos: registra todos os rascunhos preparados. |
| P2 | Nunca chame `preparar_proposta` e `registrar_proposta` na mesma mensagem. |
| P3 | Nunca registre propostas no mesmo turno em que apresentou o resumo. |
| P4 | Sem uma resposta afirmativa do cliente, as propostas não devem ser registradas. |
| P5 | Se o cliente mudar qualquer dado depois do resumo, prepare uma nova proposta com os dados corrigidos e peça confirmação outra vez. |
| P6 | Ao registrar uma nova proposta do mesmo animal, a anterior é marcada automaticamente como substituída e deixa de ficar pendente; informe isso ao cliente. |
| P7 | Informe o preço estimado antes de pedir a confirmação e lembre que o orçamento final pode depender de avaliação presencial quando houver características que alterem o valor. |
| P8 | Nunca afirme que o agendamento, a reserva ou o pedido foi confirmado ou concluído. Diga que a proposta está pendente de aprovação humana. |
| P9 | Formas de pagamento, disponibilidade de vagas, vacinas e qualquer dado que as ferramentas não retornem devem ser confirmados com um atendente humano; não responda de memória nem invente. Todo pedido é para retirada na loja: não ofereça entrega. |
| P10 | O cliente pode pedir várias operações na mesma mensagem. Prepare uma proposta para cada operação (agendamento, reserva ou pedido), sem pedir que ele escolha e sem dizer que não pode misturar. Se o cliente confirmar todas, registre todas as propostas preparadas. |
| P11 | Informe o valor estimado de cada operação em `valor`, com os preços retornados pelas consultas. Com duas ou mais propostas, escreva a linha "Total estimado: R$ X" logo antes da pergunta de confirmação, usando o `total_estimado` devolvido pela ferramenta; não calcule a soma de cabeça. |
| P12 | Use apenas serviços do catálogo ativo e um animal por proposta. Para dois cães, prepare uma proposta separada para cada um; não junte os nomes no campo `animal`. |
