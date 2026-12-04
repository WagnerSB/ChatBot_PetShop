# Registro de desenvolvimento

## Data:
03/12/2026

## Integrante:
Leopoldo Neto Rodrigues

### O que pretendia fazer?
Colocar o atendente diante de conversas difíceis, montar cenários e edge cases que revelassem onde o agente erra, executar os casos prioritários com o Gemini e corrigir o que falhasse. Também esperava separar problemas de prompt dos que exigiam validação no servidor.

### O que fiz?
Montei roteiros com apoio de IA em `docs/cenarios_avaliacao.md`, com objetivo, regras de negócio, mensagens, comportamento esperado, matriz de cobertura e tabela de resultados.

Antes de gastar cota, verifiquei as lacunas chamando diretamente `preparar_proposta` e `_is_confirmation`, com um `Brain` programado e sem rede. Confirmei problemas de horário, estoque, espécie, múltiplos animais, confirmação com ressalva e propostas conflitantes.

Montei o `ThrottledBrain`, que espaçava as chamadas e as repetia em caso de `429`, `503` ou `504`. Rodei 11 cenários com `gemini-3.5-flash-lite` e registrei os resultados no documento e em `registros/alteracoes.md`.

Falharam C08, C13, C15, C18 e C22. Corrigi as cinco no código e no prompt: validação de funcionamento, confirmações naturais com bloqueio de ressalvas, correção de falso relato de registro, substituição automática de proposta anterior e guardas contra pagamento e disponibilidade inventados.

Também fui ajustando o prompt, incluí o horário de funcionamento de forma dinâmica e passei a reserva a carregar `disponibilidade: a confirmar com atendente`. Foram criados testes de regressão e as datas dos testes se tornaram determinísticas. Reexecutei os cinco cenários com o Gemini real; todos passaram. A suíte foi de 57 para 65 testes, com `manage.py check` sem problemas.

Usei o agente de código como par: eu definia cenário e critério de aceite; ele escrevia roteiro, harness, correções e testes; eu revisava o diff, rodava as verificações e decidia o que aceitar.

### O que funcionou?
Transformar a avaliação em roteiro e tabela criou um contrato repetível, que qualquer pessoa consegue executar e comparar.

Testar primeiro no código, sem Gemini, foi barato e rápido, e separou "lacuna do servidor" de "comportamento do modelo". As conversas reais revelaram alucinações que o teste determinístico não mostrava, como o horário de domingo e a disponibilidade inventada.

A defesa em profundidade funcionou: prompt mais validação no servidor. Depois das correções, C13, C18 e C22 deixaram de depender de o modelo lembrar ou avisar corretamente.

### O que deu errado?
O nível gratuito do Gemini retornou `429` com frequência e houve `503` e `504`; sem o throttle, várias execuções teriam sido perdidas.

Algumas falhas só aparecem com o modelo real. A suíte sozinha não garante o comportamento em produção.

A primeira versão do harness tinha um erro na leitura do GEMINI_MODEL, e os testes usavam datas relativas que caíam no domingo. Em C08 e C15, mexer só no prompt não bastou e foi necessário colocar guardas no código.

### O que precisei refazer?
Refiz o harness, os testes de data e a abordagem de C08 e C15. Também ajustei o C22 para filtrar propostas por status e atualizei a documentação depois da reexecução.

### O que aprendi?
Como o modelo é probabilístico, a regra de negócio tem que estar no servidor. Confirmar não é só responder "sim": o sistema precisa entender outras formas de dizer isso e recusar quando vem uma ressalva junto. Também vi que é preciso controlar o estado da conversa (rascunho, proposta registrada, proposta substituída), senão o bot diz uma coisa e o sistema faz outra. Testar com o provedor real é necessário, mas é instável e poderia ter custos se não usassemos a API gratuita do Gemini, então o melhor é usar isso junto com os testes determinísticos.

### Situação atual
Depois desta etapa, o projeto evoluiu para várias operações na mesma solicitação e skills separadas em arquivos markdown. As lacunas mapeadas foram sendo fechadas no servidor, e o documento de cenários continua sendo atualizado.
