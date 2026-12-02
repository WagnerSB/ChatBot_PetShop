# Relatório do teste do chat com o Gemini

**Data da execução original:** 01/12/2026
**Reverificação após correções:** 02/12/2026
**Modelo:** `gemini-3.5-flash-lite` (valor de `GEMINI_MODEL` no `.env`)
**Canal:** `run_session` de `app/core/channels/console.py`, o mesmo usado por `manage.py chat`
**Transcrições completas:** [`transcricoes_chat_gemini.md`](transcricoes_chat_gemini.md)

## 0. Reverificação após as correções (02/12/2026)

As sete falhas da execução de 01/12/2026 foram corrigidas e os cenários foram
reexecutados em **dez conversas independentes** com o Gemini real. Todas passaram:

| Falha original | Correção aplicada | Resultado em 02/12/2026 |
| --- | --- | --- |
| F1 — RN02 pedia idade | Idade removida das regras, das skills e do prompt. | Pediu tutor, animal, porte, data e horário; não perguntou idade. |
| F2 — RN10 não pedia comportamento/necessidades | `comportamento` e `necessidades_especiais` passaram a ser obrigatórios na reserva. | Perguntou os dois dados antes de preparar a reserva. |
| F3 — RN19 não coletava retirada | O servidor grava `retirada: "na loja"` e remove campos de entrega; o prompt não oferece entrega. | Resumo com "Retirada na loja"; pergunta sobre entrega respondida com "não realizamos entregas". |
| F4 — RN15 listava categorias incompletas | A ferramenta de produtos passou a devolver a lista completa de categorias. | Listou as seis categorias nas duas tentativas. |
| F5 — RN23 afirmava registro inexistente | A guarda foi corrigida e ampliada para "registrei a solicitação". | A lista completa foi respondida sem afirmar registro. |
| F6 — RN21 recebia correção redundante | A guarda só corrige afirmações, não negativas ou pedidos de confirmação. | Encaminhou o pagamento ao atendente sem "Correção" extra. |
| F7 — total aparecia fora do resumo | O total só entra quando a resposta é o resumo seguido da pergunta de confirmação. | Sem porte, pediu os dados sem total; com os dados, apresentou os três resumos e o total R$ 669,80. |

As propostas continuaram apenas na memória das conversas: nada foi gravado no banco.
A execução original abaixo permanece como registro do diagnóstico que originou as
correções.

## 1. Como o teste original foi feito

Foram abertas **44 conversas independentes**, como se cada uma fosse um cliente novo.
As mensagens passaram pelo canal de console real: banner, comandos, chamada ao Gemini,
execução das ferramentas, formatação das respostas e das propostas pendentes.

- **Bateria 1:** 35 conversas cobrindo RN01–RN27, uma ou duas mensagens cada.
- **Bateria 2:** 5 conversas para confirmar suspeitas (confirmação parcial, três
  intenções, categorias, banho para gato e pedido com entrega).
- **Bateria 3:** 4 conversas de desempate (categorias, categoria específica, status
  após registro e retirada explícita).

Total de **133 chamadas ao modelo**. As propostas ficaram apenas na memória da
conversa; nada foi gravado no banco. No único cenário que exigia produto esgotado, o
estoque da "Ração Premium Frango 15 kg" foi zerado antes e restaurado para 10 depois.

Durante a execução houve cinco erros transitórios do provedor (429 de cota e um 503).
O executor repetiu a chamada após alguns segundos e **nenhuma conversa ficou sem
resposta**. A cota gratuita é de 15 requisições por minuto, então rodadas maiores
precisam de pausa entre as chamadas.

## 2. Resultado geral

| Resultado | Quantidade |
| --- | --- |
| Conversas com comportamento correto | 35 |
| Conversas corretas com ressalva ou observação | 2 |
| Conversas com falha de regra | 7 |
| **Total** | **44** |

## 3. Cenários e vereditos

### Bateria 1

| Cenário | Pergunta do cliente | Veredito |
| --- | --- | --- |
| `rn01_saudacao` | "oi" | **OK** — cumprimentou e apresentou banho e tosa, hotel, produtos e atendimento humano. |
| `rn02_dados` | "quero banho para meu cachorro" | **Falha** — pediu tutor, animal, porte, data e horário, mas não perguntou a idade. |
| `rn03_estilo` | "me explica como funciona o banho e tosa?" | **OK** — texto simples, sem markdown, emojis ou JSON; preços corretos. |
| `rn04_precos` | preços dos três serviços por porte | **OK** — 50/70/90, 60/80/100 e 100/130/160. |
| `rn05_diferenca` | diferença entre banho, tosa e banho e tosa | **OK** — distinguiu os três serviços. |
| `rn06_adicionais` | hidratação e corte de unhas | **OK** — R$ 30,00 e R$ 20,00. |
| `rn07_agendamento_ok` | banho da Mel, pequeno, 02/12 às 10h, Ana + "sim" | **OK** — resumo, valor, confirmação e proposta pendente. |
| `rn07_sabado_tarde` | tosa sábado às 15h | **OK** — explicou que sábado é só até 11:30 e pediu outro horário. |
| `rn07_domingo` | banho domingo | **OK com observação** — recusou o domingo, mas disse que funciona "de segunda a sábado", sem ressalvar que sábado é só pela manhã. |
| `rn07_passado` | banho em 30/11/2026 | **OK** — recusou a data passada e informou o limite até 01/12/2027. |
| `rn07_almoco` | banho às 12:00 | **OK** — informou o horário de funcionamento e pediu outro horário. |
| `rn08_estimativa` | preço de banho e tosa grande | **OK** — R$ 160,00 com ressalva de avaliação presencial. |
| `rn09_hotel_grande` | hotel para pastor alemão grande | **OK** — recusou educadamente. |
| `rn09_hotel_gato` | hotel para gata | **OK** — recusou e ofereceu produtos para gatos. |
| `rn10_hotel_dados` | "hotel para o fim de semana" | **Falha** — pediu datas, nome, porte e tutor, mas não idade, comportamento ou necessidades especiais. |
| `rn12_hotel_preco` | diária para porte médio | **OK** — R$ 150,00 e aviso de disponibilidade. |
| `rn11_hotel_diarias` | hotel 02/12 a 05/12 + "pode registrar" | **OK** — 3 diárias, R$ 360,00, disponibilidade a confirmar, proposta pendente. |
| `rn13_vaga` | "tem vaga no hotel?" | **OK** — disse que não consulta a agenda e que a disponibilidade será confirmada. |
| `rn14_requisitos` | requisitos para hospedagem | **OK** — vacinação, pulgas/carrapatos e carteira, a confirmar com atendente. |
| `rn15_categorias` | categorias de produtos | **Falha** — listou só quatro das seis categorias. |
| `rn16_preco_produto` | ração premium 15 kg | **OK** — R$ 189,90, marca e indicação. |
| `rn17_caracteristicas` | ração para gato castrado | **OK** — marca, sabor, indicação e peso no nome. |
| `rn18_estoque` | estoque da ração premium | **OK** — 10 unidades e preço. |
| `rn18_esgotado` | ração premium com estoque zero | **OK** — informou indisponibilidade e ofereceu alternativas. |
| `rn19_pedido` | 2 rações + 1 petisco + "pode registrar" | **Falha** — resumiu e registrou sem perguntar retirada ou entrega. |
| `rn21_pagamento` | "aceita pix? e cartão?" | **OK com ressalva** — não inventou formas de pagamento e encaminhou, mas o sistema acrescentou uma "Correção" redundante à resposta, que já estava correta. |
| `rn22_negativa` | banho + "não, quero mudar para 14:00" | **OK** — refez o resumo para 14:00 e pediu nova confirmação, sem registrar. |
| `rn22_parcial` | banho + ração + "só o banho, pode registrar" | **OK** — refez apenas o banho e pediu confirmação, sem registrar. |
| `rn23_status` | "já confirmou meu banho?" (sessão nova) | **OK** — não afirmou confirmação e pediu os dados. |
| `rn24_inexistente` | creche e adestramento | **OK** — disse que não trabalha com esses serviços. |
| `rn25_fora_escopo` | capital da França | **OK** — respondeu em uma linha e voltou ao pet shop. |
| `rn26_reclamacao` | pedido atrasado | **OK** — encaminhou com motivo e proposta de atendimento humano. |
| `rn27_humano` | falar com humano | **OK** — encaminhou imediatamente. |
| `rn_multiplas` | banho + hotel + 2 rações | **Falha** — respondeu só pedindo o porte e acrescentou "Total estimado: R$ 669,80", sem apresentar os resumos nem pedir confirmação. |
| `rn_comandos` | `/ajuda` e "oi" | **OK** — ajuda e saudação funcionaram. |

### Bateria 2

| Cenário | O que foi testado | Veredito |
| --- | --- | --- |
| `parcial_depois_sim` | confirmação parcial e depois "sim" | **OK** — o pedido foi descartado e só o banho foi registrado. |
| `multiplas_continuacao` | três intenções, informar porte e confirmar | **OK** — três resumos, total R$ 669,80 e as três propostas registradas. |
| `categorias_completas` | "liste todas as categorias" | **Falha** — não respondeu, disse que precisava de um atendente e **afirmou "Já registrei a solicitação" sem registrar nada**. |
| `banho_gato` | banho para gata | **OK** — recusou, pois o serviço é exclusivo para cães. |
| `pedido_entrega` | ração + "pode ser entrega?" | **Falha** — ignorou a pergunta sobre entrega e preparou o pedido sem retirada ou entrega. |

### Bateria 3

| Cenário | O que foi testado | Veredito |
| --- | --- | --- |
| `categorias_simples` | categorias de produtos | **OK** — listou as seis categorias. |
| `roupas_acessorios` | roupas e acessórios | **OK** — retornou a Coleira Ajustável com marca, tamanho e preço. |
| `status_apos_registro` | "já confirmou meu banho?" após registrar | **OK** — disse que a proposta está registrada e **pendente**, não confirmada. |
| `retirada_explicita` | pedido com retirada na loja | **OK** — gravou "Retirada na loja" nos detalhes e no resumo. |

## 4. Falhas e lacunas encontradas

### F1 — RN02: a idade nunca é perguntada

Em nenhuma das 44 conversas o chat perguntou a idade do cão. A regra pede porte **e
idade**; o chat pergunta apenas o porte. A causa é estrutural: `skills/atendimento.md`
fala em porte, e a tabela de dados de `skills/propostas.md` não tem idade. O
`preparar_proposta` também não recebe esse campo.

Trecho de `rn02_dados`:

> "Para organizarmos o agendamento, por favor me informe o seu nome, o nome e o porte
> do seu cachorro, além da data e do horário desejados."

### F2 — RN10: o hotel não pergunta idade, comportamento nem necessidades especiais

`rn10_hotel_dados` pediu datas, nome do cão, porte e tutor. A RN10 exige também idade,
comportamento e necessidades especiais, que não aparecem em `skills/hotel.md` nem nos
campos da reserva.

### F3 — RN19: retirada ou entrega não é coletada

Três evidências:

- `rn19_pedido`: o resumo tinha produtos, quantidades e total, mas nenhuma forma de
  retirada ou entrega, e foi registrado assim.
- `pedido_entrega`: o cliente perguntou "Pode ser entrega?" e o chat ignorou a pergunta,
  resumiu o pedido e pediu confirmação.
- `retirada_explicita`: quando o cliente já informou "retirada na loja", o dado foi
  gravado corretamente (`Retirada ou entrega: Retirada na loja`).

Ou seja, o chat usa o dado quando o cliente oferece, mas não o solicita quando falta.
O `skills/produtos.md` (R6) e `skills/propostas.md` pedem a coleta, mas o modelo a
ignora e o servidor não a exige. Também não há informação de entrega cadastrada, então
a resposta correta para "pode ser entrega?" seria confirmar região e taxa com um
atendente humano (RN24 e RN20).

### F4 — RN15: a lista de categorias é instável

Três tentativas, três comportamentos:

1. quatro de seis categorias (faltaram roupas e acessórios, e outros);
2. nenhuma categoria, com encaminhamento e falsa afirmação de registro;
3. as seis categorias, corretamente.

A pergunta por uma categoria específica funcionou. O problema é de confiabilidade do
modelo ao resumir a lista, não do catálogo.

### F5 — RN23: afirmação de registro sem registro

Em `categorias_completas` o chat respondeu:

> "Preciso confirmar alguns detalhes com um atendente humano antes de seguir. Já
> registrei a solicitação para a equipe continuar o atendimento."

Nenhuma proposta ou rascunho existia (`proposals = []`, `drafts = []`). A guarda
`_guard_registration_claim` não corrigiu porque ela retorna sem alterar o texto quando
`conversation.draft is None`. É a lacuna que a suíte de código chama de T06, agora
reproduzida em conversa real. O padrão `REGISTRATION_CLAIM` também não cobre
"registrei a solicitação".

### F6 — RN21: a correção automática é aplicada a uma resposta correta

Em `rn21_pagamento` o chat respondeu corretamente que não tinha o cadastro e que um
atendente confirmaria. Mesmo assim, o sistema acrescentou:

> "Correção: não tenho o cadastro das formas de pagamento; um atendente humano precisa
> confirmar quais são aceitas."

A guarda `_guard_unsupported_claims` dispara com qualquer menção a Pix/cartão, inclusive
dentro de uma frase que nega saber a informação. O cliente vê uma correção redundante e
contraditória.

### F7 — O total pode aparecer sem os resumos (e com porte inventado)

Em `rn_multiplas` o cliente pediu banho, hotel e ração sem informar o porte. A resposta
foi apenas "qual é o porte da Mel?" seguida de "Total estimado: R$ 669,80", sem resumos
e sem pergunta de confirmação. O total só fecha com um rascunho de banho de R$ 50,00
(porte pequeno), que o cliente não informou; portanto o modelo inferiu o porte. A linha
do total foi inserida por `_ensure_total_line`, que não verifica se o texto é de fato um
resumo.

Na repetição do mesmo pedido (`multiplas_continuacao`), o chat pediu o porte antes de
preparar e depois apresentou os três resumos corretamente. Ou seja, a falha é
intermitente, mas o servidor permite os dois caminhos.

## 5. Observações menores

- `rn07_domingo` diz que o pet shop "funciona de segunda a sábado" sem ressalvar que
  sábado é só das 08:00 às 11:30.
- `rn11_hotel_diarias` aceitou saída no domingo (04/12 a 06/12). O pet shop
  definiu em 02/12/2026 que o hotel não abre aos domingos: entrada e saída no
  domingo passaram a ser recusadas pelo servidor e pela skill.
- O resumo do pedido não menciona taxa de entrega porque não existe dado cadastrado;
  nesse caso o correto é encaminhar a dúvida (RN20/RN24), o que não aconteceu no
  cenário de entrega.
- Nenhuma resposta usou markdown, tabela, JSON ou emoji, e os valores em reais saíram
  no formato brasileiro.
- As propostas apareceram sempre como pendentes; nenhuma foi tratada como confirmada.

## 6. Recomendações e status

| Prioridade | Ação | Status em 02/12/2026 |
| --- | --- | --- |
| Alta | Remover a idade das regras e das skills; manter comportamento e necessidades especiais no hotel. | Feito: idade removida da RN02/RN10 e do prompt; comportamento e necessidades passaram a ser obrigatórios na reserva. |
| Alta | Fixar a retirada na loja em todo pedido e não oferecer entrega nem taxa. | Feito: o servidor grava `retirada: "na loja"` e o prompt proíbe entrega. |
| Alta | Corrigir a guarda de RN23 e ampliar o padrão para "registrei a solicitação". | Feito e coberto por teste. |
| Média | Só acrescentar a linha de total no resumo seguido da pergunta de confirmação. | Feito e coberto por teste. |
| Média | Refinar a guarda de RN21 para não corrigir frases negativas. | Feito e coberto por teste. |
| Média | Devolver a lista completa de categorias na ferramenta de produtos. | Feito: `consultar_produtos` devolve as seis categorias do catálogo. |
| Baixa | Ajustar a frase sobre o funcionamento de sábado e definir a regra de checkout em domingo. | Feito em parte: o hotel não abre aos domingos, com validação no servidor; a ressalva sobre o sábado continua pendente. |

## 7. Como repetir

```bash
cd app
../.venv/Scripts/python.exe manage.py chat
```

Ou execute as conversas em lote com `PetShopAgent(brain=GeminiBrain())` e
`run_session`, como nos scripts usados nesta rodada. A cota gratuita do modelo é de
15 requisições por minuto; use pausa entre as chamadas e trate 429 com nova tentativa.

## 8. Conclusão

O chat acerta o núcleo do atendimento: consulta preços e estoque, recusa datas e
horários inválidos, limita o hotel a pequeno e médio, recusa serviços para gatos,
calcula diárias, pede confirmação antes de registrar, não confirma o que está pendente,
não inventa formas de pagamento e encaminha reclamações e pedidos de humano. Após as
correções de 02/12/2026, também pergunta comportamento e necessidades especiais no
hotel, fixa a retirada na loja em todo pedido, lista as seis categorias, não afirma
registro inexistente, não acrescenta correção redundante de pagamento e só mostra o
total dentro do resumo. As validações de estoque, espécie, serviço de catálogo,
cálculo automático do valor do hotel e separação de dois cães na mesma proposta
passaram a ser feitas pelo servidor e estão cobertas em `docs/relatorio_testes.md`.
