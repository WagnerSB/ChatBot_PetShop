# Registro individual de Wagner Schröer Bagatini

**Data:** 03/12/2026

**Projeto:** ChatBot Pet Shop

## O projeto em poucas linhas

O agente atende pelo terminal, interpreta pedidos em linguagem natural e separa as intenções de banho e tosa, hotel e produtos. Consulta o catálogo, aponta os dados que faltam e monta propostas com resumo e valor. Nada é agendado, reservado ou vendido pelo bot. A proposta fica pendente até a aprovação de um atendente.

A aplicação usa Django com SQLite. O núcleo `PetShopAgent` não depende do canal. Hoje existe o canal de console, e o mesmo núcleo pode ser ligado a outra interface. O Gemini é acessado pelo SDK `google-genai`, com oito ferramentas para consultar o catálogo e controlar rascunhos. As regras de comportamento ficam em `skills/*.md` e as validações de negócio ficam no código.

## Minha participação

**Base do atendente.** Montei a primeira versão da conversa pelo console, com `agent.py`, consultas do catálogo, serializers compartilhados com a API, canal de console, comando `manage.py chat` e os primeiros testes.

**Regras de negócio.** Escrevi `docs/regras_negocio_pet_shop.md` com as RN01 a RN27 que orientam o atendimento e serviram de base para as validações e para os testes de aceitação.

**Datas e formato.** Limitei agendamentos e reservas a um ano à frente e passei as respostas para texto simples, com um item por linha, em `formatting.py`. Incluí testes para os limites de data e para a renderização.

**Horário de funcionamento e guardrails.** Implementei a recusa de horários fora do expediente e as correções para quando o modelo afirma um registro que não aconteceu ou informação sem base no catálogo. Também com testes.

**Skills.** Separei as regras de comportamento em arquivos markdown por assunto, carregados em `skills.py`. Isso permitiu ajustar o prompt sem mexer no núcleo.

**Total estimado.** Fiz o servidor somar os valores quando há duas ou mais propostas e incluir a linha "Total estimado" no resumo, sem depender de conta feita pelo modelo.

**Modelo e documentação.** Atualizei o modelo padrão do Gemini e registrei as alterações em `registros/alteracoes.md`. Também ajustei instruções de ambiente virtual e a estrutura inicial dos registros.

**Correção de erros.** Corrigi erros de regra de negócio/ prompt para casos não pensados e edge cases.

## Situação atual

A suíte tem 229 testes. Três deles usam datas calculadas a partir do dia da execução e falham quando a saída do hotel cai em domingo. O comportamento da aplicação está correto nesse caso, a falha está na fixture.

O agente cobre catálogo, propostas e encaminhamento humano. Disponibilidade de agenda, pagamento, entrega e efetivação das propostas não estão implementados.

## Pontos que costumo destacar

- O agente propõe e o atendente decide.
- As regras importantes estão no código, então não dependem de o modelo lembrar.
- O catálogo é a única fonte de preço e estoque.
- O núcleo separado do canal permite trocar o console por outra interface.
