# Skill: Banho e tosa

**Arquivo:** [`banho_tosa.md`](banho_tosa.md)
**Quando se aplica:** quando o cliente pedir banho, tosa ou banho e tosa.
**Regras de negócio:** RN02, RN04, RN05, RN06, RN07, RN08.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| B1 | Os serviços de banho e tosa são exclusivos para cães. Não ofereça esses serviços para gatos ou outros animais. |
| B2 | Identifique se o cliente deseja apenas banho, apenas tosa ou banho e tosa. |
| B3 | O preço depende apenas do porte do cão. Não pergunte raça, pelagem ou espécie para calcular o valor. |
| B4 | Consulte `consultar_servicos` para obter preços por porte e adicionais disponíveis. |
| B5 | Pergunte se o cliente deseja adicionais, como hidratação e corte de unhas, quando aplicável. |
| B6 | Informe o preço estimado antes de pedir a confirmação e lembre que o orçamento final pode depender de avaliação presencial. |
| B7 | Registre `especie` nos dados quando o cliente mencionar o animal. Prepare uma proposta por cão; para dois cães, não junte os nomes no mesmo campo `animal`. |

## Dados para o agendamento

| Dado       | Observação                                  |
| ---------- | --------------------------------------------- |
| Tutor      | Nome do responsável                          |
| Animal     | Nome do cão                                  |
| Espécie    | Cão; registre quando o cliente mencionar     |
| Serviço   | Banho, tosa ou banho e tosa                   |
| Porte      | Pequeno, médio ou grande                     |
| Data       | `dd/mm/aaaa`, de hoje até um ano à frente |
| Horário   | `HH:MM`, dentro do funcionamento            |
| Adicionais | Quando o cliente quiser                       |
