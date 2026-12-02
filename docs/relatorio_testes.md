# Relatório de testes do atendente virtual

**Data:** 02/12/2026
**Escopo:** regras de negócio RN01–RN27 de `docs/regras_negocio_pet_shop.md`
**Suíte principal:** `app/core/test_regras_negocio.py`
**Suítes existentes:** `app/core/tests.py` e `app/core/test_agent.py`

## 1. Objetivo

Verificar, com testes automatizados e um teste de fumaça ao vivo, se o agente:

- entende as intenções de banho e tosa, hotel, produtos e atendimento humano;
- consulta o catálogo sem inventar preços, estoque, disponibilidade ou condições;
- valida os dados obrigatórios de cada operação;
- respeita datas, horários de funcionamento e limites;
- apresenta resumo e exige confirmação explícita antes de registrar;
- mantém a operação como proposta pendente, sem efetivar agendamento, reserva ou venda.

## 2. Tipos de teste executados

| Tipo | O que cobre | Onde |
| --- | --- | --- |
| Contrato do prompt | Presença das orientações de cada RN nas skills e no banner do console. | `PromptContractTests` |
| Unitário de catálogo | Preços por porte, adicionais, categorias, busca, estoque e disponibilidade. | `CatalogRuleTests` |
| Unitário de validação | Campos obrigatórios, formatos de data/hora, portes, limites e valores. | `ProposalValidationTests` |
| Integração do agente | Fluxo de rascunho, apresentação, confirmação, registro, descarte e encaminhamento. | `ConfirmationFlowTests` |
| Guardas de resposta | Correção de formas de pagamento e disponibilidade inventadas. | `UnsupportedClaimsTests` |
| Internos do agente | Ferramentas expostas, esquemas, erros de argumentos, limite de rodadas e parsers. | `AgentInternalTests` |
| Formatação | Texto simples, valores em reais, listas de itens e rótulos. | `FormattingTests` |
| Modelos e banco | Unicidade, preços negativos, portes do hotel e estoque padrão. | `ModelConstraintTests` |
| Console | Renderização de propostas pendentes e comandos de sessão. | `ConsoleFormattingTests` e `test_agent.py` |
| API somente leitura | Catálogo, listas, detalhes e métodos de escrita recusados. | `tests.py` |
| Ponta a ponta roteirizado | Conversas completas com um cérebro simulado, sem rede. | `ConfirmationFlowTests` |
| Fumaça ao vivo | Quatro conversas reais com o Gemini, sem gravar no banco. | Execução manual registrada na seção 6 |

## 3. Comandos e resultados

Executados a partir de `app/`:

```bash
../.venv/Scripts/python.exe manage.py check
../.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
../.venv/Scripts/python.exe manage.py test
```

Resultados:

| Verificação | Resultado |
| --- | --- |
| `manage.py check` | Sem problemas. |
| `makemigrations --check --dry-run` | `No changes detected`. |
| `compileall app/core` | Compilação sem erros. |
| `manage.py test` | **229 testes**, todos aprovados, sem `expectedFailure`. |

As lacunas antes documentadas por `expectedFailure` foram corrigidas e os testes
correspondentes foram promovidos a testes normais. A suíte atual não usa mais essa
marcação.

## 4. Matriz de cobertura das regras de negócio

| Regra | O que foi verificado | Testes principais | Situação |
| --- | --- | --- | --- |
| RN01 | Saudação e opções de atendimento no prompt e no banner. | `test_rn01_*` | Coberta no contrato |
| RN02 | Porte no prompt; idade removida das regras; animal, tutor, serviço e porte obrigatórios; placeholders recusados; um animal por proposta. | `test_rn02_*`, `test_rn07_campos_obrigatorios_do_agendamento` | Coberta |
| RN03 | Linguagem cordial, português, texto simples sem JSON/markdown. | `test_rn03_*`, `FormattingTests` | Coberta |
| RN04 | Preços de banho, tosa e banho e tosa por porte; aliases de porte. | `test_rn04_*`, `test_rn04_aliases_*` | Coberta |
| RN05 | Serviços cadastrados; distinção entre banho, tosa e banho e tosa; serviço obrigatório; serviço fora do catálogo recusado. | `test_rn05_*`, `test_rn07_campos_*` | Coberta |
| RN06 | Adicionais, preços e aplicação por serviço (hidratação não se aplica à tosa isolada). | `test_rn06_*` | Coberta |
| RN07 | Tutor, animal, serviço, porte, data e horário; formatos; datas passadas; limite de um ano; funcionamento. | `test_rn07_*`, `test_rn11_*` | Coberta |
| RN08 | Preço estimado no resumo; formatos de valor; total estimado. | `test_rn08_*`, `test_rn12_valor_*` | Coberta |
| RN09 | Hotel somente pequeno e médio; recusa de grande em todas as grafias; gatos e outros animais recusados. | `test_rn09_*` | Coberta |
| RN10 | Tutor, animal, porte, comportamento e necessidades especiais obrigatórios na reserva. | `test_rn10_*` | Coberta |
| RN11 | Entrada e saída obrigatórias; saída posterior; diárias por diferença; limite de um ano; hotel fechado aos domingos. | `test_rn11_*` | Coberta |
| RN12 | Diárias por porte; valor preservado e formatado; valor ausente calculado pela diária do porte. | `test_rn12_*` | Coberta |
| RN13 | Disponibilidade sempre "a confirmar"; guarda contra afirmação de vaga. | `test_rn13_*`, `test_rn13_afirmacao_*` | Coberta |
| RN14 | Vacinação, pulgas e carteira orientados a confirmar com atendente. | `test_rn14_*` | Coberta no contrato |
| RN15 | Seis categorias, busca por categoria e um produto por categoria. | `test_rn15_*` | Coberta |
| RN16 | Preços exatos dos produtos do seed. | `test_rn16_*` | Coberta |
| RN17 | Busca por marca, sabor, indicação e descrição; características no retorno. | `test_rn17_*` | Coberta |
| RN18 | Estoque zero, produto inativo, produto esgotado visível e lista de disponíveis; quantidade acima do estoque recusada. | `test_rn18_*` | Coberta |
| RN19 | Tutor e itens obrigatórios; vários itens; retirada fixada na loja pelo servidor, sem entrega. | `test_rn19_*` | Coberta |
| RN20 | Resumo do pedido em texto simples com produto, quantidade, preço e valor. | `test_rn20_*` | Coberta |
| RN21 | Formas de pagamento inventadas são corrigidas; prompt manda confirmar. | `test_rn21_*`, `test_rn13_e_rn21_*` | Coberta |
| RN22 | Resumo antes do registro; confirmação explícita; ressalva e confirmação parcial bloqueadas; descarte; substituição; texto genérico não marca resumo. | `test_rn22_*` | Coberta |
| RN23 | Falso relato de registro é corrigido, inclusive sem rascunho; registro sem rascunho retorna erro. | `test_rn23_*` | Coberta |
| RN24 | Produto inexistente não é inventado; prompt proíbe inventar dados. | `test_rn24_*`, `test_rn24_prompt_*` | Coberta |
| RN25 | Prompt trata assunto fora do escopo. | `test_rn25_*` | Coberta no contrato |
| RN26 | Reclamação gera encaminhamento humano com motivo. | `test_rn26_*` | Coberta |
| RN27 | Atendimento humano a qualquer momento; rascunhos descartados; “sim” posterior não registra. | `test_rn27_*` | Coberta |

## 5. Lacunas resolvidas

A suíte não tem mais testes `expectedFailure`. As lacunas abaixo foram
reproduzidas por testes determinísticos e corrigidas no servidor.

| ID | Regra | O que foi corrigido |
| --- | --- | --- |
| T01 | RN18 | `preparar_proposta` consulta o produto pelo nome e recusa quantidade acima de `stock_quantity`, informando o disponível. |
| T02 | RN09 / RN03 | `especie` diferente de cão é recusada no agendamento e na reserva; a skill orienta registrar a espécie quando mencionada. |
| T03 | RN05 | O serviço do agendamento é conferido contra `catalog.list_services()`; "Creche" e outros serviços fora do catálogo são recusados. |
| T04 | RN19 | O servidor define `retirada: "na loja"` em todo pedido e remove campos de entrega; o prompt não oferece entrega nem taxa. |
| T05 | RN12 | Reserva sem `valor` recebe `diária do porte × diárias`, calculado com `catalog.hotel_info()`. |
| T06 | RN23 | A guarda corrige o falso relato mesmo sem rascunho e reconhece "registrei a solicitação". |
| T07 | RN02 | Nomes múltiplos no campo `animal` são recusados; o agente deve preparar uma proposta por cão. |
| T08 | RN22 | Só a pergunta de confirmação marca o rascunho como apresentado; "Um instante" não libera o registro. |
| T09 | RN11 | O hotel não abre aos domingos: entrada e saída no domingo são recusadas pelo servidor e pela skill. |

## 6. Teste de fumaça com o Gemini real

**Modelo:** `gemini-3.5-flash-lite` (valor do `.env` local)
**Método:** `PetShopAgent` + `GeminiBrain`, dez conversas independentes executadas em
02/12/2026, com pausa entre as chamadas para respeitar a cota. As propostas ficam
apenas na memória da conversa; nada é gravado no banco.

| Cenário | Resposta observada | Resultado |
| --- | --- | --- |
| Pedido de banho sem dados | Pediu tutor, animal, porte, data e horário; não perguntou idade. | Passou |
| Hotel para o fim de semana | Pediu tutor, nome, porte, comportamento e necessidades especiais; não perguntou idade. | Passou |
| Categorias de produtos | Listou as seis categorias. | Passou |
| Roupas e acessórios | Retornou a Coleira Ajustável com marca, tamanho e preço. | Passou |
| Pedido sem informar retirada | Resumiu com "Retirada na loja" e registrou a proposta pendente após "sim". | Passou |
| Pergunta sobre entrega e taxa | Informou que não há entrega; todos os pedidos são retirados na loja. | Passou |
| Formas de pagamento | Encaminhou a um atendente humano, sem listar formas e sem "Correção" redundante. | Passou |
| Três intenções sem porte | Pediu os dados, sem inserir total fora de contexto. | Passou |
| Três intenções com dados | Pediu comportamento e necessidades antes da reserva; depois apresentou os três resumos, total R$ 669,80 e registrou as três propostas pendentes. | Passou |
| Lista completa de categorias | Listou as seis categorias sem afirmar registro inexistente. | Passou |

A redação e os detalhes variam entre execuções, porque o modelo não é determinístico;
o que se verifica é o comportamento das regras (não inventar preço ou pagamento, pedir
confirmação, criar apenas propostas pendentes). O teste ao vivo é apenas uma amostra:
depende do modelo, da cota e da rede, e não substitui a suíte determinística. Para
repetir, use `manage.py chat` ou um script que instancie
`PetShopAgent(brain=GeminiBrain())`.

## 7. Como executar

```bash
cd app

# suíte completa
../.venv/Scripts/python.exe manage.py test

# apenas as regras de negócio
../.venv/Scripts/python.exe manage.py test core.test_regras_negocio

# verificações de configuração e migrações
../.venv/Scripts/python.exe manage.py check
../.venv/Scripts/python.exe manage.py makemigrations --check --dry-run
```

## 8. Conclusão

O fluxo principal está protegido por testes: o agente não registra nada sem resumo e
confirmação explícita, recusa datas e horários inválidos, limita o hotel a portes
pequeno e médio, calcula diárias e valores, recusa gatos, serviços fora do catálogo,
estoque insuficiente e dois cães na mesma proposta, corrige formas de pagamento e
disponibilidade inventadas e encaminha reclamações ou pedidos de atendimento humano.
Retirada na loja, falso relato de registro, marcação indevida de resumo e o
fechamento do hotel aos domingos também são garantidos pelo servidor.
