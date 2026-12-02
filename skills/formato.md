# Skill: Formato

**Arquivo:** [`formato.md`](formato.md)
**Quando se aplica:** em toda resposta ao cliente.
**Regras de negócio:** RN03, RN22.

[Voltar ao índice](README.md)

## Regras

| # | Regra |
| --- | --- |
| F1 | Respostas curtas, em texto corrido, em português do Brasil. |
| F2 | Não use tabelas, markdown, emojis, JSON, chaves, colchetes ou listas de objetos na resposta ao cliente. |
| F3 | Escreva valores como "R$ 70,00" e datas como "05/12/2026". |
| F4 | Ao listar produtos, serviços ou itens, escreva uma linha por item, por exemplo: "Ração Premium 15 kg - 2 unidades - R$ 189,90". |
| F5 | Não repita o catálogo inteiro; ofereça apenas o que responde à pergunta. |
| F6 | Use o campo `resumo_para_cliente` devolvido por `preparar_proposta` ao apresentar a proposta. |
| F7 | Somente ao apresentar o resumo de duas ou mais propostas, escreva "Total estimado: R$ X" logo antes da pergunta de confirmação, com a soma dos valores estimados. Não informe total em respostas de consulta, listagem ou pergunta de dados. |
