# Registro de desenvolvimento

## Data:
16/11/2026

## Integrante:
Frederico Parise Taufer

### O que pretendia fazer?
Pretendia iniciar o desenvolvimento do trabalho, definindo a estrutura inicial do projeto, as tecnologias que seriam utilizadas e o que realmente seria implementado na aplicação. Também esperava organizar as tarefas do grupo e estabelecer como os agentes de IA seriam utilizados durante o desenvolvimento.

### O que fiz?
Definimos a estrutura do projeto, a divisão das pastas, a stack de tecnologias e as principais ferramentas que seriam utilizadas. Utilizamos agentes de IA para auxiliar nessas decisões e também para dar início à implementação da aplicação.

Durante essa etapa, os agentes ajudaram a configurar o ambiente Django, criar a estrutura inicial do projeto, desenvolver os primeiros modelos do banco de dados, organizar as regras de negócio e implementar algumas funcionalidades iniciais, como a API de consulta do catálogo.

### O que funcionou?
Conseguimos aproveitar a estrutura inicial gerada pelos agentes, que serviu como ponto de partida para o desenvolvimento. Também foram aproveitadas algumas funções e implementações produzidas, principalmente como base para funcionalidades que seriam desenvolvidas posteriormente.

A configuração inicial do ambiente, a criação dos modelos e a implementação de algumas rotas também contribuíram para acelerar o início do projeto.

### O que deu errado?
Tivemos dificuldades para utilizar os agentes na definição da melhor estrutura para o projeto. Em alguns momentos, eles apresentavam sugestões muito complexas ou que não faziam tanto sentido para o tamanho e as necessidades da nossa aplicação.

Além disso, algumas funcionalidades foram criadas de maneira muito genérica, sem considerar completamente o funcionamento esperado do aplicativo, o que exigiu revisões posteriores.

### O que precisei refazer?
Precisamos modificar diversas funções e estruturas geradas pelos agentes, pois algumas apresentavam erros ou não atendiam exatamente ao que precisávamos. Também foi necessário simplificar algumas implementações e ajustar partes da estrutura para que fizessem mais sentido dentro da proposta do projeto.

### O que aprendi?
Aprendi como iniciar um projeto de desenvolvimento desde as primeiras etapas, começando pela escolha do tema, organização e divisão das tarefas entre os integrantes, definição das tecnologias e planejamento do que realmente seria implementado.

Também compreendi melhor como utilizar agentes de IA como ferramentas de apoio ao desenvolvimento, tanto para auxiliar no planejamento quanto na implementação. Percebi que é necessário avaliar o que eles produzem, pois nem sempre as sugestões estão adequadas ao contexto do projeto e muitas vezes precisam de ajustes.

### Próximos passos:
Continuar a implementação da aplicação, desenvolvendo as funcionalidades previstas, revisando o código já produzido e ajustando as implementações conforme as necessidades do projeto.


# Registro de desenvolvimento

## Data:
24/11/2026

## Integrante:
Frederico Parise Taufer

### O que pretendia fazer?
Pretendia colocar o atendente diante de conversas difíceis e descobrir onde ele errava, em vez de confiar apenas nos testes que já passavam. Também queria entender se os problemas vinham do prompt ou da falta de validação no servidor, e corrigir o que aparecesse antes de avançar com novas funcionalidades.

### O que fiz?
Montamos os cenários de avaliação em `docs/cenarios_avaliacao.md`, com a mensagem do cliente, o comportamento esperado e a regra de negócio relacionada. Executamos 11 cenários com o Gemini real, no modelo `gemini-3.5-flash-lite`, com pausa entre as chamadas para não estourar a cota gratuita.

As falhas apareceram rápido: o agente aceitou banho no domingo inventando um horário, ofereceu formas de pagamento que não existem no cadastro, afirmou que havia vaga no hotel sem consultar nada, disse que a proposta estava registrada quando a lista estava vazia e manteve duas propostas conflitantes para o mesmo animal. Também vimos que "pode confirmar", "fechou" e "tá bom" não eram reconhecidos como confirmação.

Depois de revisar os achados, o agente implementou as correções no servidor: validação de dia e horário de funcionamento, bloqueio de confirmação com ressalva, correção de falso relato de registro, substituição da proposta anterior e proibição de inventar pagamento e disponibilidade. Reexecutamos os cinco cenários corrigidos com o Gemini e todos passaram.

Na mesma etapa, as datas passaram para `dd/mm/aaaa`, o agendamento ficou limitado a um ano à frente e o console deixou de responder em JSON.

### O que funcionou?
O roteiro com critério de aceite funcionou melhor do que conversar sem objetivo, porque qualquer um conseguia repetir e comparar o resultado. A defesa em profundidade também: prompt e validação no servidor, para o comportamento não depender de o modelo lembrar a regra. A suíte foi de 57 para 65 testes.

### O que deu errado?
O nível gratuito do Gemini retornou 429 com frequência e tivemos 503 e 504; sem o espaçamento entre chamadas, várias execuções teriam sido perdidas. Algumas falhas só aparecem com o modelo real, então a suíte sozinha não garantia o comportamento. Em dois casos, mexer apenas no prompt não resolveu e foi preciso bloquear no código.

### O que precisei refazer?
Refiz as guardas de horário de funcionamento, de confirmação e de pagamento depois de ver que só o texto do prompt não segurava. Também tive que ajustar os testes que usavam data relativa e caíam no domingo, passando a usar dias úteis fixos.

### O que aprendi?
Aprendi na prática que o modelo é probabilístico e que regra de negócio precisa estar no servidor; o prompt ajuda, mas não garante. Confirmação não é só "sim": o sistema tem que entender outras formas de dizer e recusar quando vem uma ressalva junto. Também entendi que testar com o provedor real é necessário, mas instável, e que o certo é usar isso junto com testes determinísticos.

### Próximos passos:
Organizar as regras que estavam crescendo dentro do prompt e continuar fechando as lacunas encontradas, especialmente as de múltiplas intenções.


# Registro de desenvolvimento

## Data:
29/11/2026

## Integrante:
Frederico Parise Taufer

### O que pretendia fazer?
Pretendia tirar do prompt gigante as regras de comportamento e permitir que o cliente pedisse banho, hotel e produtos na mesma mensagem sem o agente misturar as operações.

### O que fiz?
Separamos as regras em arquivos markdown na pasta `skills/`, um por assunto, com índice carregado em `app/core/skills.py`. O prompt ficou estático e a data e a hora passaram para o fim da mensagem do cliente, no bloco `[Contexto atual]`, para o prefixo da requisição não mudar a cada turno e poder ser reaproveitado pelo cache do Gemini. Aproveitei para revisar os textos das skills e testar de novo os casos que já tinham dado problema.

Também mudamos a regra de uma operação por vez: o cliente pode pedir banho, hotel e produtos juntos e recebe todos os resumos, com um rascunho por tipo e confirmação conjunta. A confirmação parcial ("só o banho") passou a ser recusada. Depois disso, o servidor passou a somar os valores e a fechar o resumo com a linha "Total estimado", sem depender de conta feita pelo modelo.

### O que funcionou?
Separar as regras por assunto deixou o prompt mais fácil de ajustar sem mexer no núcleo do agente. O atendimento com várias intenções também funcionou: no teste real com banho e tosa, hotel e ração, os três resumos apareceram juntos, com total de R$ 319,90, e as três propostas foram registradas como pendentes depois de uma única confirmação. A suíte foi de 70 para 78 testes.

### O que deu errado?
No primeiro teste com várias intenções, o agente ainda misturou produto com agendamento e foi preciso reforçar a separação no código. O parâmetro `dados` da ferramenta era opcional, e o modelo chegou a colocar tutor, animal e porte só no texto do resumo, repetindo o erro de validação até encaminhar o cliente ao atendente. Também tivemos que tratar textos como "Não informado" como dado ausente.

### O que precisei refazer?
Refiz as skills de atendimento e propostas para o plural, tornei o parâmetro `dados` obrigatório no esquema da ferramenta e ajustei a validação de campos para reconhecer placeholders. Também revisei a linha do total para não duplicar o valor quando o modelo já informava.

### O que aprendi?
Aprendi que separar regra de negócio do prompt facilita a manutenção e que deixar o prefixo da requisição estável ajuda o cache do Gemini, mesmo sem conseguir medir o ganho. Também vi que valores e somas devem ser calculados no servidor, porque o modelo erra conta e pode inventar um total.

### Próximos passos:
Consolidar uma suíte de testes das regras de negócio e validar o chat inteiro com o Gemini real.


# Registro de desenvolvimento

## Data:
01/12/2026

## Integrante:
Frederico Parise Taufer

### O que pretendia fazer?
Queria medir a cobertura das RN01–RN27 com testes que não dependessem da rede e, ao mesmo tempo, rodar o chat de verdade para ver o que a suíte não pegava.

### O que fiz?
Montamos a suíte `app/core/test_regras_negocio.py`, determinística, com 145 testes organizados por regra e um `Brain` programado no lugar do Gemini. Oito lacunas conhecidas ficaram como `expectedFailure`, documentando o comportamento exigido pela regra. Também escrevemos `docs/relatorio_testes.md` com a matriz de regra, teste e situação.

Depois rodamos 44 conversas independentes pelo canal de console, o mesmo do `manage.py chat`, com `gemini-3.5-flash-lite`, num total de 133 chamadas ao modelo. Das 44, 35 ficaram corretas, 2 corretas com ressalva e 7 com falha de regra: idade nunca perguntada, hotel sem pedir comportamento e necessidades especiais, retirada ou entrega não coletada, lista de categorias incompleta, "já registrei a solicitação" sem registro, correção redundante sobre pagamento e total fora do resumo. As transcrições ficaram em `docs/transcricoes_chat_gemini.md`. Nenhuma proposta foi gravada no banco.

### O que funcionou?
Testar primeiro no código foi barato e rápido, e separou o que era lacuna do servidor do que era comportamento do modelo. O teste real mostrou problemas que os testes determinísticos não mostravam, como o horário de sábado e a lista incompleta de categorias. A suíte chegou a 223 testes, sendo 215 aprovados e 8 expected failures.

### O que deu errado?
A cota gratuita de 15 requisições por minuto derrubou várias chamadas com 429, e houve também um 503; foi preciso repetir com pausa para nenhuma conversa ficar sem resposta. Alguns cenários demoraram a dar veredito porque a mesma falha podia ser do prompt ou do servidor.

### O que precisei refazer?
Refiz o executor para espaçar as chamadas e repetir as que falhavam, e reorganizei as lacunas entre as que já podiam virar teste normal e as que ainda dependiam de código.

### O que aprendi?
Aprendi a usar `expectedFailure` como forma de registrar uma dívida sem esconder o problema, e que a suíte determinística e o teste real se completam: um dá velocidade e repetição, o outro mostra o que o modelo faz de verdade. Também ficou claro que testar com o provedor real é necessário, mas precisa de controle de cota.

### Próximos passos:
Corrigir as sete falhas encontradas e reverificar com o Gemini.


# Registro de desenvolvimento

## Data:
02/12/2026

## Integrante:
Frederico Parise Taufer

### O que pretendia fazer?
Corrigir as sete falhas do teste do chat, alinhar as regras de negócio ao que o sistema realmente faz e deixar a suíte sem `expectedFailure`.

### O que fiz?
Removemos a idade das regras e do prompt, porque o pedido era apenas o porte; comportamento e necessidades especiais passaram a ser obrigatórios na reserva; todo pedido passou a ser retirada na loja, sem entrega; a ferramenta de produtos passou a devolver todas as categorias; a guarda de falso relato passou a reconhecer "registrei a solicitação"; a correção de pagamento só aparece quando o agente afirma uma forma que não existe; e o total só entra no resumo seguido da pergunta de confirmação.

Também implementamos o hotel fechado aos domingos e as cinco lacunas que estavam marcadas como `expectedFailure`: estoque, espécie, serviço fora do catálogo, valor do hotel calculado no servidor e dois cães na mesma proposta.

Reverificamos em 10 conversas reais com o Gemini e todas passaram. A suíte foi de 227 para 229 testes, todos aprovados.

### O que funcionou?
Colocar as regras no servidor resolveu de vez os casos em que o modelo podia errar sem o sistema perceber. A reverificação real confirmou o comportamento e a suíte ficou sem `expectedFailure`.

### O que deu errado?
Algumas correções criaram efeito colateral: a guarda de pagamento passou a corrigir respostas que já estavam certas e o total apareceu fora do resumo. Também tivemos que ajustar fixtures de data que caíam no domingo e quebravam os testes do hotel.

### O que precisei refazer?
Refinei as guardas para agir só no caso certo, restringi a linha do total ao resumo com pergunta de confirmação e passei os auxiliares de data a gerar sempre dias úteis.

### O que aprendi?
Aprendi que cada ajuste no prompt pode afetar outro ponto e que o teste de regressão é o que segura isso. Também vi que documentar a lacuna com `expectedFailure` ajuda a não esquecer, mas o objetivo é fechar e promover o teste.

### Próximos passos:
Seguir com as partes que ainda não existem, como disponibilidade de agenda, pagamento, entrega e efetivação das propostas, mantendo o agente propondo e o atendente decidindo.
