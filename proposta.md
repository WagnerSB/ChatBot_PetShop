# Proposta — Agente de IA para atendimento em um pet shop

**Data:** 13/11/2026

**Integrantes:** Frederico Parise Taufer, Leopoldo Neto Rodrigues e Wagner Schröer Bagatini

---

## Curiosidade

Investigar como um agente de IA pode interpretar solicitações de clientes de um pet shop, identificar diferentes intenções em uma mesma mensagem e verificar se os pedidos podem ser atendidos considerando as regras, os dados e os recursos disponíveis.

## Pergunta de pesquisa

Um agente de IA consegue realizar a triagem de solicitações e propor agendamentos corretamente, sem ignorar partes do pedido ou assumir disponibilidades que não existem?

## Hipótese

Acreditamos que o agente apresentará dificuldades principalmente quando uma mensagem envolver diferentes serviços, como hotel, banho e compra de produtos, ou quando um agendamento depender de regras específicas, duração dos serviços e disponibilidade de recursos. Também esperamos que a separação entre instruções (skills), dados e funções de código contribua para respostas mais consistentes.

Acreditamos que o mais provável de falhar sejam casos ambíguos ou do futuro (falta de passado), por exemplo marcar algo para a "Mel" — quem é Mel? Como buscar isso, tem como buscar isso? Acreditamos que a parte de vender produtos será a que menos terá problemas, já que depende apenas de estoque (depois do item escolhido).

## Cenário

Um cliente envia a seguinte solicitação:

> "Quero deixar a Mel por 5 dias, dar banho antes de buscar e levar um saco de ração."

O agente deverá identificar que a mensagem envolve três setores: hotel, agenda de banho e estoque. Além disso, precisará considerar informações como cadastro do animal, vacinas, disponibilidade de horários, recursos necessários e produtos disponíveis.

## O que pretendemos construir

Um agente de IA utilizando skills e ferramentas em código, capaz de interpretar as solicitações, separar as intenções, identificar informações pendentes e consultar os dados de cada setor. Para os agendamentos, o agente deverá apenas apresentar propostas, dependendo de aprovação humana para efetivar qualquer alteração.

## Como pretendemos observar

Registraremos:

- os testes realizados;
- os erros encontrados;
- as alterações feitas nas skills, nos dados e no código;
- as situações em que foi necessário conferir ou corrigir manualmente as respostas;
- o registro individual de cada integrante sobre sua própria experiência durante o desenvolvimento, permitindo comparar dificuldades, decisões e resultados.
