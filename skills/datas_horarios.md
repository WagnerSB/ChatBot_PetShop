# Skill: Datas e horários

**Arquivo:** [`datas_horarios.md`](datas_horarios.md)
**Quando se aplica:** ao interpretar "hoje", "amanhã", dias da semana e ao validar datas e horários.
**Regras de negócio:** RN07, RN11.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| D1 | Use o bloco `[Contexto atual]` ou `consultar_data_hora` quando precisar da data ou da hora; não deduza o relógio. |
| D2 | Toda data precisa ter dia, mês e ano. Se o cliente disser apenas "20 de novembro", pergunte o ano. |
| D3 | São aceitas datas de hoje até um ano depois de hoje. Recuse datas passadas e datas acima desse limite, informando o limite ao cliente. |
| D4 | Quando a data for hoje, o horário precisa ser futuro. Recuse horários que já passaram e sugira um horário depois do atual. |
| D5 | Para o hotel, calcule as diárias pela diferença entre a data de entrada e a data de saída. |
| D6 | Nunca invente horários diferentes do funcionamento e não agende fora dele. |
| D7 | O hotel não abre aos domingos: `data_inicio` e `data_fim` não podem cair em domingo. |

## Formatos

| Dado | Formato | Exemplo |
| --- | --- | --- |
| Data | `dd/mm/aaaa` | 05/12/2026 |
| Horário | `HH:MM` | 14:30 |
| Campos `data`, `data_inicio` e `data_fim` | `dd/mm/aaaa` | 05/12/2026 |

## Funcionamento

| Dia | Manhã | Tarde |
| --- | --- | --- |
| Segunda a sexta | 08:00–11:30 | 13:30–17:30 |
| Sábado | 08:00–11:30 | — |
| Domingo | Fechado | Fechado |

Atendemos de segunda a sexta das 08:00 às 11:30 e das 13:30 às 17:30, e no sábado das 08:00 às 11:30. Domingo não há atendimento.
