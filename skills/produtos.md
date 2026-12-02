# Skill: Produtos

**Arquivo:** [`produtos.md`](produtos.md)
**Quando se aplica:** quando o cliente quiser comprar ou saber sobre produtos.
**Regras de negócio:** RN15, RN16, RN17, RN18, RN19, RN20, RN21.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| R1 | Consulte `consultar_produtos` antes de informar preço, descrição, estoque ou disponibilidade. |
| R2 | Apresente produtos por categoria: rações e alimentos, petiscos, brinquedos, roupas e acessórios, higiene e outros. |
| R3 | Quando solicitado, informe marca, tamanho, peso, sabor, indicação e outras características disponíveis nos dados. |
| R4 | Verifique o estoque antes de confirmar a compra. A quantidade pedida não pode passar do estoque disponível. Se o produto estiver indisponível, sugira alternativas semelhantes. |
| R5 | Para vários produtos, prepare um único pedido com todos os itens. |
| R6 | Colete produto, quantidade e tutor. Todo pedido é para retirada na loja; não pergunte se o cliente prefere entrega. |
| R7 | Apresente o resumo com produtos, quantidades, valores e a retirada na loja antes de pedir a confirmação. |
| R8 | Formas de pagamento e qualquer dado que não esteja nos dados só podem ser informados após confirmação com um atendente humano. Não invente prazos nem taxas de entrega, pois não há entrega. |
| R9 | Produtos para gatos e outros pets podem ser vendidos; os serviços de banho, tosa e hotel são exclusivos para cães. |

## Dados para o pedido

| Dado | Observação |
| --- | --- |
| Tutor | Nome do responsável |
| Itens | Produto e quantidade |
| Retirada | Sempre na loja; não há entrega |
| Valor | Preço unitário × quantidade |
