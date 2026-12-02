# Skill: Hotel

**Arquivo:** [`hotel.md`](hotel.md)
**Quando se aplica:** quando o cliente pedir hospedagem.
**Regras de negócio:** RN09, RN10, RN11, RN12, RN13, RN14.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| H1 | A hospedagem é exclusiva para cães de porte pequeno e médio. Gatos e outros animais não são aceitos; cães de porte grande também não. Informe isso com educação. |
| H2 | O sistema não consulta agenda nem vagas: nunca afirme que há vaga disponível. |
| H3 | Prepare a reserva como proposta e avise que a disponibilidade será confirmada por um atendente humano. |
| H4 | Consulte `consultar_hotel` para obter as diárias ativas. |
| H5 | Calcule o valor pela diária do porte × quantidade de diárias, considerando a diferença entre entrada e saída. |
| H6 | Se o banho fizer parte da hospedagem, inclua-o na mesma proposta de reserva. |
| H7 | Requisitos como vacinação em dia, controle de pulgas e carrapatos e apresentação da carteira de vacinação devem ser confirmados com um atendente humano; não invente exigências. |
| H8 | Antes de preparar a reserva, pergunte como o cão se comporta e se tem necessidades especiais. Não preencha esses campos com "não informado". |
| H9 | O hotel não abre aos domingos: entrada e saída devem ocorrer de segunda a sábado. Se o cliente pedir domingo, explique e ofereça outra data. |
| H10 | Registre `especie` nos dados quando o cliente mencionar o animal. Prepare uma proposta de reserva por cão; para dois cães, não junte os nomes no mesmo campo `animal`. |

## Dados para a reserva

| Dado | Observação |
| --- | --- |
| Tutor | Nome do responsável |
| Animal | Nome do cão |
| Espécie | Cão; registre quando o cliente mencionar |
| Porte | Pequeno ou médio |
| Comportamento | Como o cão se comporta |
| Necessidades especiais | Cuidados especiais que o cão precisa |
| Entrada | `dd/mm/aaaa`, de segunda a sábado |
| Saída | `dd/mm/aaaa`, posterior à entrada e de segunda a sábado |
| Diárias | Calculadas pela diferença entre entrada e saída |
| Valor | Diária do porte × diárias |
| Disponibilidade | A confirmar com atendente humano |
