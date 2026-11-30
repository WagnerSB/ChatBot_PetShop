# Skill: Hotel

**Arquivo:** [`hotel.md`](hotel.md)
**Quando se aplica:** quando o cliente pedir hospedagem.
**Regras de negócio:** RN09, RN10, RN11, RN12, RN13, RN14.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| H1 | O hotel aceita somente cães de porte pequeno e médio. Cães de porte grande não são aceitos: informe isso com educação. |
| H2 | O sistema não consulta agenda nem vagas: nunca afirme que há vaga disponível. |
| H3 | Prepare a reserva como proposta e avise que a disponibilidade será confirmada por um atendente humano. |
| H4 | Consulte `consultar_hotel` para obter as diárias ativas. |
| H5 | Calcule o valor pela diária do porte × quantidade de diárias, considerando a diferença entre entrada e saída. |
| H6 | Se o banho fizer parte da hospedagem, inclua-o na mesma proposta de reserva. |
| H7 | Requisitos como vacinação em dia, controle de pulgas e carrapatos e apresentação da carteira de vacinação devem ser confirmados com um atendente humano; não invente exigências. |

## Dados para a reserva

| Dado | Observação |
| --- | --- |
| Tutor | Nome do responsável |
| Animal | Nome do cão |
| Porte | Pequeno ou médio |
| Entrada | `dd/mm/aaaa` |
| Saída | `dd/mm/aaaa`, posterior à entrada |
| Diárias | Calculadas pela diferença entre entrada e saída |
| Valor | Diária do porte × diárias |
| Disponibilidade | A confirmar com atendente humano |
