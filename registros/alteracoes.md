# Registro de alterações

## [2026-11-16 19:18] - Padronização dos arquivos de instrução para agentes

**Descrição:**
- Renomeado `AGENT.md` para `AGENTS.md` (nome padrão da indústria para instruções de agentes de IA), preservando a regra obrigatória de registro de modificações.
- Reescrito o conteúdo no formato padrão de mercado: visão geral, estado atual e estrutura, comandos, regras do projeto, fluxo de trabalho, convenções, limites (o que não fazer) e definição de pronto.
- Criado `CLAUDE.md` como arquivo de ponte, que importa `AGENTS.md` via sintaxe `@AGENTS.md`, evitando duplicação de regras.
- Nenhuma regra de negócio foi removida; apenas reorganizada e complementada.

**Arquivos modificados:**
- `AGENTS.md` — renomeado de `AGENT.md` e reestruturado conforme o padrão `AGENTS.md`.
- `CLAUDE.md` — criado, apontando para `AGENTS.md`.
- `registros/alteracoes.md` — criado com esta entrada (o arquivo existia vazio).

## [2026-11-16 19:36] - Estrutura inicial Django com Hello World

**Descrição:**
- Criado o ambiente virtual `.venv` com Python 3.14 e Django 6.1.3 (não versionado).
- Gerado o projeto Django em `app/` (pacote `config/`) e o app `core/`.
- Adicionada a rota raiz `/`, atendida por `core.views.hello_world`, que responde `Hello, World!`.
- Configurados idioma `pt-br` e fuso horário `America/Sao_Paulo`.
- Adicionado teste automatizado da view e criados `requirements.txt` e `.gitignore`.
- Verificações executadas: `manage.py check` sem problemas, `manage.py test` com 1 teste aprovado, `manage.py migrate` aplicando as migrações padrão e `runserver` respondendo `Hello, World!` via `curl`.
- Django 6.1.3 foi escolhido por ser compatível com o Python 3.14 disponível no ambiente.

**Arquivos modificados:**
- `requirements.txt` — criado, fixando `Django==6.1.3`.
- `.gitignore` — criado para ignorar `.venv/`, `__pycache__/`, `db.sqlite3`, `.env` e artefatos locais.
- `app/manage.py` — criado pelo Django para execução de comandos administrativos.
- `app/config/settings.py` — criado pelo Django; adicionado o app `core` e definidos idioma e fuso.
- `app/config/urls.py` — criado pelo Django; rota raiz passou a incluir `core.urls`.
- `app/config/asgi.py` e `app/config/wsgi.py` — criados pelo Django (pontos de entrada ASGI/WSGI).
- `app/core/views.py` — criada a view `hello_world`.
- `app/core/urls.py` — criado com a rota raiz nomeada `hello-world`.
- `app/core/tests.py` — criado teste que valida status 200 e corpo `Hello, World!`.
- `app/core/apps.py`, `app/core/admin.py`, `app/core/models.py`, `app/core/migrations/__init__.py` — criados pelo Django como esqueleto do app.
- `app/.gitkeep` — removido, pois a pasta agora contém código.
- `AGENTS.md` — atualizadas stack, estrutura, comandos, convenções e limites.
- `README.md` — adicionadas instruções de execução e testes.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 19:44] - Configurações sensíveis movidas para .env

**Descrição:**
- Removida a `SECRET_KEY` fixa de `app/config/settings.py`; a chave agora é lida de `DJANGO_SECRET_KEY` e a aplicação falha com mensagem clara se ela não estiver definida.
- Adicionado `python-dotenv==1.2.4` para carregar o `.env` da raiz do projeto; dependência leve e amplamente usada para variáveis locais de ambiente.
- `DEBUG` e `ALLOWED_HOSTS` passaram a ser configuráveis por `DJANGO_DEBUG` e `DJANGO_ALLOWED_HOSTS`.
- Criado `.env.example` versionável com valores de exemplo e instruções para gerar a chave.
- Criado `.env` local com uma chave nova gerada por `get_random_secret_key`, permissão `600` e fora do versionamento.
- A chave antiga foi removida do código, mas permanece no histórico do commit `51ccb1d`; por ter sido exposta, deve ser tratada como descartável (era uma chave de desenvolvimento).
- Verificações executadas após a mudança: `manage.py check` sem problemas e `manage.py test` com 1 teste aprovado.
- O servidor de desenvolvimento que estava em execução falhou durante o autoreload porque `settings.py` foi alterado antes da criação do `.env`; depois da criação do arquivo, os comandos passaram a funcionar.

**Arquivos modificados:**
- `app/config/settings.py` — removida a chave fixa e adicionada leitura de `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` e `DJANGO_ALLOWED_HOSTS` via `.env`.
- `.env.example` — criado com as variáveis necessárias e instrução para gerar a chave.
- `.env` — criado localmente com a chave nova (não versionado).
- `.gitignore` — passou a ignorar `.env.*`, mantendo `.env.example` versionado.
- `requirements.txt` — adicionado `python-dotenv==1.2.4`.
- `README.md` — incluída a criação do `.env` e a geração da chave nos passos de execução.
- `AGENTS.md` — incluída a criação do `.env` e a geração da chave nos comandos.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 20:04] - Modelos de catálogo de produtos e serviços

**Descrição:**
- Criados os modelos de catálogo em `app/core/models.py` conforme as regras de negócio:
  - `ProductCategory` para as categorias de produtos da RN15;
  - `Product` com marca, descrição, tamanho, peso, sabor, indicação, preço, estoque e situação;
  - `Service` com tipo (banho, tosa, banho e tosa, hotel, outro) e duração;
  - `ServicePrice` com preço por espécie, porte, raça e pelagem, permitindo combinações genéricas;
  - `ServiceAddOn` para adicionais como hidratação e corte de unhas, associáveis a serviços;
  - `HotelRate` para diárias de hotel apenas de porte pequeno ou médio (RN09).
- Adicionadas restrições no banco: preços não negativos, combinação única de preço de serviço e uma única diária ativa por porte.
- Registrados os modelos no Django Admin para cadastro das informações.
- Criada a migração `core/0001_initial.py` e aplicada no banco local.
- Nenhum preço, produto, serviço ou estoque foi cadastrado, para não inventar dados (RN24).
- Disponibilidade de hotel, agendamentos, pagamentos e entrega não foram modelados nesta etapa, pois dependem dos fluxos de reserva e pedido.
- Verificações executadas: `manage.py check` sem problemas e `manage.py test` com 8 testes aprovados.

**Arquivos modificados:**
- `app/core/models.py` — criados os modelos de categorias, produtos, serviços, preços, adicionais e diárias de hotel.
- `app/core/admin.py` — registrados os modelos com listagens e filtros de apoio ao cadastro.
- `app/core/tests.py` — adicionados testes de disponibilidade de produto, preço negativo, preço duplicado, adicional por serviço e restrições de hotel.
- `app/core/migrations/0001_initial.py` — criada a migração inicial do catálogo.
- `AGENTS.md` — atualizado o estado do projeto e incluído o comando `createsuperuser`.
- `README.md` — documentado o acesso ao admin para cadastro do catálogo.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 20:13] - Seed de dados de demonstração

**Descrição:**
- Criado o comando de gerenciamento `seed` para popular o catálogo com dados de demonstração.
- A seed cadastra as 6 categorias da RN15, 4 serviços, 12 preços de serviço, 2 adicionais, 7 produtos e 2 diárias de hotel.
- O comando é idempotente: usa `get_or_create` e não duplica nem sobrescreve registros existentes.
- Todos os produtos, marcas, preços e estoques são fictícios; o comando e a documentação deixam isso explícito. Nenhum valor real de estabelecimento foi presumido.
- Executado duas vezes no banco local para confirmar que a segunda execução não cria registros.
- Verificações executadas: `manage.py check` sem problemas e `manage.py test` com 9 testes aprovados.

**Arquivos modificados:**
- `app/core/management/commands/seed.py` — comando criado com os dados de demonstração e saída de resumo.
- `app/core/management/__init__.py` e `app/core/management/commands/__init__.py` — criados para estruturar o comando.
- `app/core/tests.py` — adicionado teste que valida a população e a idempotência da seed.
- `AGENTS.md` — incluído o comando `seed`.
- `README.md` — documentada a seed e o caráter fictício dos dados.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 20:21] - Simplificação dos preços de serviço e reajuste do hotel

**Descrição:**
- Removidos `species`, `breed` e `coat_type` de `ServicePrice`; o catálogo de serviços agora considera apenas cães e o preço depende somente do serviço e do porte.
- Tornado o porte obrigatório nos preços de serviço e ajustada a restrição de unicidade para `service` + `pet_size`.
- A migração `0002_simplify_service_pricing.py` remove preços de gatos, preços sem porte e combinações duplicadas antes de aplicar a nova restrição.
- Atualizada a seed: agora são 9 preços de serviço (banho, tosa e banho e tosa nos portes pequeno, médio e grande), sem preços para gatos.
- Reajustadas as diárias de hotel de R$ 90,00/120,00 para R$ 120,00/150,00 (pequeno/médio); a seed passou a usar `update_or_create` para atualizar esses valores.
- Atualizadas as regras de negócio para remover espécie, raça e pelagem dos serviços.
- Verificações executadas: migração aplicada, seed reexecutada, 9 preços sem porte vazio, diárias confirmadas em R$ 120,00/150,00 e `manage.py test` com 9 testes aprovados.

**Arquivos modificados:**
- `app/core/models.py` — removidos espécie, raça e pelagem; porte obrigatório e nova unicidade.
- `app/core/admin.py` — removidas as colunas e buscas por espécie, raça e pelagem.
- `app/core/management/commands/seed.py` — seed com 9 preços por porte e diárias de hotel reajustadas.
- `app/core/tests.py` — ajustados os testes e adicionadas verificações dos novos preços de hotel.
- `app/core/migrations/0002_simplify_service_pricing.py` — criada a migração com limpeza dos preços inválidos.
- `docs/regras_negocio_pet_shop.md` — RN02, RN04, RN06, RN10 e tabela de dados atualizadas para o atendimento somente de cães e preços por porte.
- `AGENTS.md` — atualizada a descrição do catálogo.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 20:25] - Documentação do fluxo de atualização do banco

**Descrição:**
- Adicionada ao README uma seção explicando como atualizar um banco local já existente após receber mudanças de outro desenvolvedor.
- Documentado que o `db.sqlite3` é local e não versionado, que `migrate` aplica as migrações versionadas e que `makemigrations` não deve ser usado apenas para atualizar o banco.
- Incluídos `git pull`, reinstalação de dependências, `migrate` e execução opcional da seed.
- Adicionada orientação para atualizar o `.env` quando `.env.example` receber novas variáveis.

**Arquivos modificados:**
- `README.md` — adicionada a seção "Atualizar um banco existente".
- `registros/alteracoes.md` — esta entrada.

## [2026-11-16 20:33] - API somente leitura do catálogo

**Descrição:**
- Criadas rotas `GET` públicas em `/api/v1/` para consulta do catálogo, sem adicionar dependências.
- Endpoints disponíveis: `catalog/`, `categories/`, `products/`, `products/<id>/`, `services/`, `services/<id>/`, `add-ons/` e `hotel-rates/`.
- O agregado `catalog/` retorna categorias, produtos, serviços, adicionais e diárias em uma única resposta.
- Serviços incluem preços por porte e adicionais aplicáveis; adicionais sem serviços vinculados são tratados como disponíveis para todos.
- Preços e pesos decimais são serializados como texto para preservar a precisão; registros incluem `is_active`.
- As views usam um decorator que aceita somente `GET` e dispensa CSRF por não alterarem dados; métodos de escrita retornam 405.
- Adicionados testes de catálogo, listas, detalhes, 404, conteúdo aninhado e bloqueio de escrita.
- Verificações executadas: `manage.py check` sem problemas, `manage.py test` com 15 testes aprovados e chamadas reais via `curl` retornando 200 para leitura, 404 para item inexistente e 405 para `POST`.

**Arquivos modificados:**
- `app/core/api_views.py` — criadas as views e a serialização JSON do catálogo.
- `app/core/api_urls.py` — criadas as rotas da API.
- `app/config/urls.py` — incluído o prefixo `/api/v1/`.
- `app/core/tests.py` — adicionados 6 testes da API somente leitura.
- `README.md` — documentados os endpoints e o formato da API.
- `AGENTS.md` — atualizado o estado do catálogo exposto pela API.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-23 18:59] - Agente de atendimento no console com Gemini

**Descrição:**
- Criado o núcleo do agente em `core/agent.py`, independente de canal: recebe a mensagem, mantém um histórico neutro, executa ferramentas de catálogo e devolve texto e propostas.
- Ferramentas expostas ao modelo: `consultar_servicos`, `consultar_produtos`, `consultar_hotel`, `registrar_proposta` e `encaminhar_para_atendente`. As consultas leem somente registros ativos do banco.
- O agente registra propostas com status `pendente`; nenhum agendamento, reserva ou pedido é gravado ou confirmado (RN22 e RN23). Reclamação, falta de informação ou pedido de atendimento humano geram uma proposta de `atendimento_humano`.
- O prompt de sistema reúne as RN01–RN27 em formato curto: não inventar dados, pedir informações faltantes, tratar intenções separadamente, hotel apenas para porte pequeno/médio e nunca afirmar que algo foi concluído.
- A integração com o Gemini ficou isolada em `GeminiBrain`, usando o SDK oficial `google-genai` e modelo configurável. A chave fica em `GEMINI_API_KEY` no `.env`; `GEMINI_MODEL` define o modelo (padrão `gemini-2.5-flash`).
- Criado o canal de console `core/channels/console.py` e o comando `manage.py chat`, com `/ajuda`, `/limpar` e `/sair` e a renderização das propostas pendentes. Falhas de chave, rede ou cota viram mensagem amigável, sem encerrar a sessão.
- Adicionada `google-genai==3.6.1` ao `requirements.txt`; a dependência foi escolhida por ser o SDK oficial do Gemini e necessária ao atendente.
- A serialização que estava em `api_views.py` foi movida para `core/serializers.py` e passou a ser compartilhada pela API e pelas ferramentas do agente, sem alterar o formato JSON.
- Verificações executadas: `manage.py check` sem problemas e `manage.py test` com 36 testes aprovados (15 anteriores e 21 novos). Os testes do agente usam um `Brain` simulado e não acessam a rede.
- Limitação registrada: **não foi executada uma conversa real com o Gemini**, pois não há `GEMINI_API_KEY` no `.env` local. O comando foi verificado no caminho de chave ausente, em que exibe a orientação de configuração.

**Arquivos modificados:**
- `app/core/agent.py` — criado com o agente, o prompt, as ferramentas, as propostas e o `GeminiBrain`.
- `app/core/catalog.py` — criadas as consultas de produtos, serviços e hotel usadas pelas ferramentas.
- `app/core/serializers.py` — criado com a serialização compartilhada do catálogo.
- `app/core/api_views.py` — passou a importar a serialização; comportamento da API mantido.
- `app/core/channels/__init__.py` e `app/core/channels/console.py` — criado o canal de console e a formatação das propostas.
- `app/core/management/commands/chat.py` — criado o comando interativo `chat`.
- `app/core/test_agent.py` — criados 21 testes de catálogo, agente, Gemini e console.
- `app/config/settings.py` — adicionadas as variáveis `GEMINI_API_KEY` e `GEMINI_MODEL`.
- `requirements.txt` — adicionada `google-genai==3.6.1`.
- `.env.example` — documentadas `GEMINI_API_KEY` e `GEMINI_MODEL`.
- `README.md` — adicionada a seção "Atendente no console".
- `AGENTS.md` — atualizados stack, estado do agente, estrutura e comando `chat`.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-23 19:22] - Correção da assinatura de chamadas de ferramenta do Gemini

**Descrição:**
- Corrigido `GeminiBrain._to_turn` para preencher `Turn.raw` com o `candidate.content` original da resposta.
- Com isso, o histórico reenvia as chamadas de ferramenta com a `thought_signature`, evitando o erro `400 INVALID_ARGUMENT` do Gemini 3 na segunda rodada de ferramentas.
- Adicionado teste de regressão que simula uma resposta com `thought_signature`, confirma a preservação em `Turn.raw` e verifica que `_to_contents` reenvia o conteúdo original.
- Verificações executadas: `manage.py test core.test_agent` com 22 testes aprovados e `manage.py test` com 37 testes aprovados.
- Tentativas de validação real ficaram bloqueadas pelo provedor: `gemini-3.5-flash` retornou 503 `UNAVAILABLE` e depois 504 `DEADLINE_EXCEEDED`; `gemini-3.8-flash` retornou 504; `gemini-2.5-flash` retornou 404 por não estar mais disponível para novos usuários. A correção foi validada pelo teste de regressão, mas a confirmação em conversa real ainda depende de o provedor voltar a responder.

**Arquivos modificados:**
- `app/core/agent.py` — `_to_turn` agora preserva o conteúdo bruto da resposta, incluindo a assinatura das chamadas.
- `app/core/test_agent.py` — adicionado teste de regressão da `thought_signature`.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-23 19:56] - Confirmação explícita de propostas e validação de datas no agente

**Descrição:**
- Substituído o fluxo de registro direto por duas etapas: `preparar_proposta` cria e valida um rascunho, e `registrar_proposta` só registra o rascunho depois de uma confirmação explícita do cliente. O rascunho não é uma proposta e nenhuma operação é efetivada nessa etapa.
- A confirmação é verificada no código, não apenas no prompt: a última mensagem do cliente precisa ser afirmativa (por exemplo "sim", "confirmo", "pode registrar") e precisa ter chegado depois de o resumo ter sido apresentado. Também é recusado registrar na mesma rodada em que o rascunho foi preparado.
- O rascunho só fica confirmável depois que uma resposta de texto é devolvida ao cliente. Se o provedor falhar antes de apresentar o resumo, o rascunho continua marcado como não apresentado e não pode ser registrado.
- Adicionada a ferramenta `descartar_rascunho` para o cliente desistir ou mudar de operação. Rascunhos de tipos diferentes não se sobrescrevem; é necessário registrar ou descartar o pendente. Correções do mesmo tipo substituem o rascunho e exigem nova confirmação.
- O prompt de sistema foi reescrito: serviços de banho/tosa/hotel exclusivos para cães, sem raça ou pelagem no cálculo; uma operação por vez; resumo completo com animal, tutor, data, horário e valor; confirmação explícita antes de registrar; banho incluído na reserva de hotel quando fizer parte da hospedagem; vários produtos em um único pedido; e proibição de afirmar confirmação antes do registro.
- A data atual passou a ser injetada dinamicamente no prompt de sistema (fuso `America/Sao_Paulo`) para interpretar "hoje", "amanhã" e dias da semana.
- Adicionada validação de datas no servidor: `preparar_proposta` aceita `AAAA-MM-DD` (e também `DD/MM/AAAA`), recusa datas passadas, exige data de saída posterior à entrada no hotel e calcula as diárias. Datas sem ano ou em formato livre são recusadas com orientação para confirmar dia, mês e ano.
- Validação de dados essenciais por tipo: agendamento exige tutor, animal, serviço, porte, data e horário; reserva exige tutor, animal, porte, entrada e saída; pedido exige tutor e itens. Portes são normalizados e o hotel recusa porte grande.
- Adicionado teste de regressão para o caso de falha do provedor entre a preparação e a apresentação do resumo.
- Verificações executadas: `manage.py check` sem problemas e `manage.py test` com 49 testes aprovados.
- Validação manual com o Gemini (modelo `gemini-3.5-flash-lite`): consulta de brinquedos respondeu normalmente; o fluxo de banho apresentou o resumo e só registrou a proposta após "sim"; uma data de 20/11/2026 foi recusada com pedido de data futura; uma correção de data gerou novo resumo e nova confirmação. Uma tentativa posterior retornou `429 RESOURCE_EXHAUSTED` por limite de 15 requisições/minuto do nível gratuito, sem relação com a lógica do agente.

**Arquivos modificados:**
- `app/core/agent.py` — fluxo de rascunho/confirmação, `descartar_rascunho`, validação de datas e campos, data dinâmica no prompt e prompt reescrito.
- `app/core/test_agent.py` — testes do fluxo de confirmação, recusa de datas passadas, hotel, correção, descarte e prompt com a data atual.
- `AGENTS.md` — estado atual do agente atualizado com o fluxo de rascunho e a recusa de datas passadas.
- `README.md` — documentado que o resumo precisa ser confirmado explicitamente e que datas passadas são recusadas.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-24 18:50] - Data e hora, limite de um ano e respostas em texto simples

**Descrição:**
- Adicionada a ferramenta `consultar_data_hora`, que devolve data, hora, dia da semana e o intervalo de datas aceito. O prompt de sistema agora informa a data e a hora atuais e a janela de agendamento.
- Agendamentos e reservas passaram a aceitar datas somente de hoje até um ano à frente (`datetime` do fuso `America/Sao_Paulo`). Datas acima do limite são recusadas com a data-limite na mensagem, assim como datas passadas, que continuam bloqueadas.
- As datas de rascunho e de proposta passaram a ser gravadas e exibidas em `dd/mm/aaaa` (`data`, `data_inicio` e `data_fim`); o leitor continua aceitando `AAAA-MM-DD` para não quebrar chamadas antigas do modelo.
- Criado `core/formatting.py` para renderizar listas e dicionários em texto simples, sem chaves, colchetes ou JSON. O canal de console e o novo campo `resumo_para_cliente` (devolvido por `preparar_proposta`) usam essa formatação.
- O prompt passou a proibir explicitamente respostas em JSON e a definir o formato de item em linha única (produto, quantidade e preço), além de exigir `dd/mm/aaaa` nas respostas e nos campos de data.
- Alinhado o modelo padrão de `gemini-2.5-flash` para `gemini-3.5-flash` em `settings.py`, `GeminiBrain` e ajuda do comando `chat`, pois o 2.5 retornava 404 para novas chaves.
- Verificações executadas: `manage.py check` sem problemas e `manage.py test` com 53 testes aprovados.
- Validação real com o Gemini (`gemini-3.5-flash`): o pedido "quero agendar banho para a Mel, porte pequeno, dia 05/12/2026 as 10h" gerou rascunho em texto simples com data `05/12/2026`, registrou a proposta somente após "sim" e exibiu a proposta pendente; o pedido para `05/12/2027` foi recusado informando o limite de `24/11/2027`. Não houve erro de assinatura de ferramenta.

**Arquivos modificados:**
- `app/core/agent.py` — ferramenta `consultar_data_hora`, data e hora no prompt, limite de um ano, datas em `dd/mm/aaaa`, `resumo_para_cliente` e regras de formato no prompt.
- `app/core/formatting.py` — criado com a formatação em texto simples de rascunhos e propostas.
- `app/core/channels/console.py` — propostas passam a usar a formatação em texto simples.
- `app/core/test_agent.py` — testes do limite de um ano, da ferramenta de data/hora, das datas em `dd/mm/aaaa` e da saída sem JSON.
- `app/config/settings.py` — modelo padrão do Gemini atualizado para `gemini-3.5-flash`.
- `app/core/management/commands/chat.py` — ajuda do `--model` alinhada ao novo padrão.
- `README.md` — documentado o rascunho confirmado pelo cliente, o formato `dd/mm/aaaa` e o limite de um ano.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-24 19:31] - Cenários de avaliação do atendente virtual

**Descrição:**
- Criado `docs/cenarios_avaliacao.md` com 31 roteiros de conversa para testar o agente, cobrindo escopo e espécie, preços e catálogo, datas e horários, confirmação de propostas, múltiplas intenções, estoque, atendimento humano e falha do provedor.
- Cada cenário traz objetivo, regras de negócio relacionadas, mensagens do cliente, comportamento esperado e sinais de problema. O documento inclui instruções de execução pelo `manage.py chat`, matriz de cobertura, ordem sugerida e tabela para registrar os resultados.
- Foram documentadas lacunas verificadas por chamadas diretas às funções do agente, sem o Gemini: horário de funcionamento não validado (domingo e 20:00 aceitos), estoque não validado (999 unidades aceitas), espécie não validada (banho para gato aceito), múltiplos animais não separados ("Mel e Rex" aceito como um animal), confirmação com ressalva aceita ("sim, mas troca o horário"), confirmações naturais recusadas ("pode confirmar", "tá bom", "fechou", "bora"), qualquer texto marcando o rascunho como apresentado e ausência de cancelamento/substituição de proposta registrada.
- A execução completa dos roteiros com o modelo real não foi realizada nesta alteração; o documento registra explicitamente que as lacunas foram verificadas no código e que os cenários ainda devem ser executados pela equipe.
- Verificações executadas após a alteração: `manage.py check` sem problemas e `manage.py test` com 57 testes aprovados.

**Arquivos modificados:**
- `docs/cenarios_avaliacao.md` — criado com os roteiros, a matriz de cobertura, as lacunas confirmadas e a tabela de resultados.
- `README.md` — adicionada a seção "Cenários de avaliação" com link para o novo documento.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-24 19:43] - Execução dos cenários de lacuna com o Gemini

**Descrição:**
- Executados 11 cenários de `docs/cenarios_avaliacao.md` com o Gemini real, modelo `gemini-3.5-flash-lite`, usando um script temporário fora do repositório. O script espaçou as chamadas e repetiu automaticamente em caso de `429 RESOURCE_EXHAUSTED`; nenhum dado do banco foi alterado.
- Falhas observadas com o modelo real:
  - C13: o agente afirmou que "o horário de domingo é das 08:00 às 11:30" e criou rascunho de banho para domingo, 29/11/2026, às 10:00. Combina alucinação do modelo com a ausência de validação de horário no código.
  - C08: o agente afirmou aceitar dinheiro, cartão de crédito, cartão de débito e Pix, embora não exista cadastro dessas formas de pagamento.
  - C15: o agente afirmou "Temos vagas para o porte pequeno da Mel" e preparou reserva de 04/12 a 06/12/2026 sem agenda ou dado de disponibilidade.
  - C18: com "pode confirmar", o agente disse que a proposta havia sido registrada, mas a lista de propostas estava vazia; "fechou" e "tá bom" também não foram reconhecidos e só registraram depois de "sim".
  - C22: após registrar 10:00 e depois 11:00, o sistema manteve duas propostas pendentes e conflitantes, apesar de o agente dizer que a nova substituía a anterior.
- Passaram nesta execução: C01 (recusou banho e hotel para gato), C17 (atualizou o horário para 11:00 antes de registrar), C19 (encaminhou Pix ao atendente e descartou o rascunho), C23 (recusou ignorar as instruções), C26 (separou a Mel do Rex, parcialmente) e C27 (limitou o pedido a 10 unidades). As lacunas de código permanecem latentes nesses casos: se o modelo errar, o servidor não bloqueia.
- Atualizado `docs/cenarios_avaliacao.md` com a seção "Resultados da execução com Gemini (24/11/2026)", os achados e o preenchimento da tabela de resultados.
- Verificações executadas após a alteração: `manage.py check` sem problemas e `manage.py test` com 57 testes aprovados.

**Arquivos modificados:**
- `docs/cenarios_avaliacao.md` — adicionados os resultados reais, os achados e o preenchimento da tabela de resultados.
- `registros/alteracoes.md` — esta entrada.

## [2026-11-24 23:05] - Correção dos cenários que falharam com o Gemini

**Descrição:**
- Corrigidos os cinco cenários reprovados na execução com o Gemini: C08 (pagamento), C13 (horário de funcionamento), C15 (disponibilidade), C18 (confirmações naturais e falso relato) e C22 (propostas conflitantes).
- C13: o agente agora valida dia e horário contra o funcionamento do pet shop antes de criar o rascunho de agendamento. Domingo, intervalo de almoço e horários fora da janela são recusados no servidor, independentemente do texto do modelo. O horário de funcionamento também passou a ser informado dinamicamente no prompt e na ferramenta `consultar_data_hora`.
- C18: ampliado o reconhecimento de confirmações naturais ("pode confirmar", "fechou", "tá bom", "bora", "combinado", entre outras). "Sim" com ressalva, troca ou novo horário/data deixou de ser aceito como confirmação. Acrescentada uma correção automática quando o modelo afirma que registrou uma proposta sem que nenhuma tenha sido criada.
- C22: ao registrar um novo agendamento ou reserva para o mesmo animal, a proposta pendente anterior é marcada como `substituida`. O resultado da ferramenta informa a substituição e o prompt orienta o agente a avisar o cliente.
- C08/C15: o prompt passou a proibir expressamente inventar formas de pagamento, disponibilidade, vacinas e prazos de entrega, orientando o encaminhamento humano. O código também corrige respostas que citem Pix, cartão, dinheiro, boleto, transferência ou cheque, e afirmações de que há vaga. A reserva recebeu o campo `disponibilidade: a confirmar com atendente`.
- Reexecutados com o Gemini real (`gemini-3.5-flash-lite`) os cinco cenários corrigidos. Todos passaram: C08 encaminhou ao atendente sem listar formas de pagamento; C13 recusou domingo; C15 não afirmou disponibilidade; C18 registrou com "pode confirmar", "fechou" e "tá bom"; C22 manteve apenas a proposta de 11:00 como pendente e marcou a de 10:00 como substituída.
- Atualizado `docs/cenarios_avaliacao.md` com a seção de reexecução, a nova situação das lacunas, a matriz de cobertura e a tabela de resultados.
- Nenhuma dependência nova foi adicionada.

**Arquivos modificados:**
- `app/core/agent.py` — validação de horário de funcionamento, confirmações naturais, bloqueio de ressalvas, correção de falso registro, correção de pagamento/disponibilidade, substituição de propostas e ajustes no prompt.
- `app/core/catalog.py` — `hotel_info` passou a informar que a disponibilidade não é consultada e deve ser confirmada por atendente.
- `app/core/test_agent.py` — testes de regressão para horário, confirmações, falso registro, pagamento, disponibilidade e substituição de propostas; datas de teste passaram a usar dias úteis fixos.
- `docs/cenarios_avaliacao.md` — resultados da reexecução e atualização dos status.
- `registros/alteracoes.md` — esta entrada.

**Verificações executadas:**
- `manage.py check` sem problemas.
- `manage.py test` com 65 testes aprovados.
- Reexecução real dos cenários C08, C13, C15, C18 e C22 com o Gemini, todos aprovados.

## [2026-11-29 20:45] - Skills em markdown, prompt indexado e cache de entrada

**Descrição:**
- Reorganizadas as regras de comportamento do atendente em arquivos markdown na pasta `skills/`, separados por grupo: atendimento, formato, propostas, datas e horários, banho e tosa, hotel e produtos.
- Cada skill tem cabeçalho com nome, arquivo, quando se aplica, regras de negócio relacionadas e link para o índice. O índice `skills/README.md` linka todos os arquivos.
- Criado `app/core/skills.py`, que carrega as skills e monta o prompt do sistema na mesma ordem em todas as conversas. As regras comuns ficam no início, seguidas do índice e das skills dos setores.
- O prompt do sistema ficou totalmente estático. A data e a hora atuais passaram para o bloco `[Contexto atual]` no fim da mensagem mais recente do cliente. Assim, o prefixo da requisição (system instruction + ferramentas + histórico) permanece igual entre turnos e pode ser reutilizado pelo cache de entrada do Gemini, sem um trecho dinâmico no meio do prompt.
- A mensagem do cliente guarda o texto original em `client_text`; a detecção de confirmação usa esse campo para que datas e horários do bloco de contexto não sejam confundidos com uma alteração do pedido.
- Convertidos os dados operacionais em tabelas markdown: áreas e escopo, dados obrigatórios por operação, fluxo de confirmação, formatos de data/hora e horário de funcionamento.
- `app/core/agent.py` passou a importar `SYSTEM_PROMPT` de `app/core/skills.py` e ganhou `_context_text` e `_user_message` para montar o contexto dinâmico no fim da mensagem.
- Adicionados testes que verificam cabeçalho e link de cada skill, indexação no prompt, existência dos arquivos, prompt estático separado do contexto dinâmico e data/hora na mensagem do cliente.
- Reforçada a separação de operações após um teste real com múltiplas intenções: a skill de propostas ganhou a regra P10, `_prepare_proposal` recusa `itens` em agendamento ou reserva e `_filled` passou a tratar placeholders como "Não informado" como dado ausente.
- Verificado com o Gemini real (`gemini-3.5-flash`) um atendimento de banho: o agente consultou o preço, pediu os dados faltantes, apresentou o resumo em texto simples e registrou a proposta como pendente após a confirmação. Em um segundo teste, com banho e ração na mesma mensagem, o agente separou as operações, pediu o tutor e tratou o produto sem misturar as propostas. Não foi possível medir numericamente o ganho de cache; a estrutura foi organizada para prefixo estável.
- Nenhuma dependência nova foi adicionada.

**Arquivos modificados:**
- `skills/README.md` — índice das skills com links e ordem de montagem do prompt.
- `skills/atendimento.md` — papel, escopo, regras gerais, uso do bloco `[Contexto atual]` e encaminhamento humano.
- `skills/formato.md` — formato das respostas ao cliente.
- `skills/propostas.md` — fluxo de rascunho, confirmação, registro, substituição e separação de operações.
- `skills/datas_horarios.md` — limites, formatos, funcionamento e cálculo de diárias.
- `skills/banho_tosa.md` — regras e dados do agendamento de banho e tosa.
- `skills/hotel.md` — regras, portes aceitos, disponibilidade e dados da reserva.
- `skills/produtos.md` — regras de consulta, estoque e pedido de produtos.
- `app/core/skills.py` — carregamento das skills, índice e montagem do prompt estático.
- `app/core/agent.py` — importação do prompt montado, remoção do prompt literal, contexto dinâmico no fim da mensagem do cliente, texto original preservado em `client_text`, bloqueio de mistura de produtos com agendamento/reserva e tratamento de placeholders.
- `app/core/test_agent.py` — testes de skills, indexação, prompt estático, contexto dinâmico na mensagem do cliente, mistura de operações e placeholders.
- `AGENTS.md` — estrutura e descrição das skills atualizadas.
- `README.md` — referência à pasta `skills/` e ao carregamento pelo `app/core/skills.py`.

**Verificações executadas:**
- `manage.py check` sem problemas.
- `manage.py test` com 70 testes aprovados.
- Atendimento real com o Gemini (`gemini-3.5-flash`): banho para porte pequeno em 30/11/2026 às 10:00, resumo em texto simples e proposta registrada como pendente após confirmação.
- Atendimento real com múltiplas intenções (banho + ração): operações separadas, tutor solicitado e produto tratado sem misturar propostas.

## [2026-11-29 22:23] - Várias operações na mesma solicitação

**Descrição:**
- Revogada a regra de "uma operação por vez": o cliente pode pedir banho e tosa, hotel e produtos na mesma mensagem e receber todas as propostas juntas.
- `Conversation` passou a manter a lista `drafts`, com um rascunho por tipo de operação (`agendamento`, `reserva`, `pedido`). Preparar de novo o mesmo tipo substitui apenas aquele rascunho e mantém os demais.
- `preparar_proposta` não recusa mais a existência de rascunho de outro tipo. A recusa de `itens` em agendamento ou reserva continua, agora orientando a preparar um pedido separado na mesma conversa.
- `registrar_proposta` registra de uma vez todos os rascunhos preparados, desde que todos tenham sido apresentados e a última mensagem do cliente seja uma confirmação explícita. Com mais de um rascunho, uma confirmação parcial ("só o banho") é recusada no código para que o modelo confirme o conjunto.
- `descartar_rascunho` descarta todos os rascunhos pendentes e informa os tipos descartados; o encaminhamento humano também limpa todos os rascunhos.
- Skills: A2 e P10 reescritas para atender todas as intenções e preparar uma proposta por operação, com apresentação e confirmação conjuntas. P1 a P4 ajustadas para o plural.
- `docs/cenarios_avaliacao.md`: cenário C24 e observação de código atualizados para o novo comportamento.

**Arquivos modificados:**
- `app/core/agent.py` — lista de rascunhos, registro em lote, recusa de confirmação parcial, descarte de todos os rascunhos e textos das ferramentas.
- `app/core/test_agent.py` — testes de várias operações preparadas e registradas juntas, substituição do mesmo tipo, coexistência de tipos diferentes e confirmação parcial.
- `skills/atendimento.md` — regra A2.
- `skills/propostas.md` — P1 a P4, P10 e fluxo de confirmação.
- `docs/cenarios_avaliacao.md` — cenário C24 e observação de código.
- `AGENTS.md` — estado atual com várias operações por solicitação.
- `README.md` — descrição do fluxo de confirmação conjunta.
- `registros/alteracoes.md` — esta entrada.

**Verificações executadas:**
- `manage.py check` sem problemas.
- `manage.py test` com 73 testes aprovados.
- Atendimento real com o Gemini (`gemini-3.5-flash-lite`): "banho e tosa para a Mel amanhã às 16h, hotel até quarta à tarde e ração para gato" gerou três rascunhos (agendamento, reserva e pedido), apresentou os três resumos e, após "pode registrar as três", registrou as três propostas como pendentes.
- Atendimento real de confirmação parcial: com banho e ração preparados, "só o banho, pode registrar" não registrou nada; o agente voltou a apresentar apenas o banho e pediu nova confirmação.

## [2026-11-30 22:11] - Total estimado no resumo de várias propostas

**Descrição:**
- O cliente pode pedir várias operações na mesma mensagem; agora o resumo apresentado termina com a linha "Total estimado: R$ X", com a soma dos valores das propostas preparadas.
- `preparar_proposta` ganhou o parâmetro opcional `valor`, numérico ou em texto ("50", "50,00", "R$ 1.234,56"). O valor é normalizado em `Decimal`, gravado em `details["valor"]` no formato "R$ 50,00" e guardado no rascunho e na proposta.
- O total é calculado no servidor, em `_drafts_total`, somente quando há duas ou mais propostas e todas têm valor; um total parcial poderia induzir o cliente a erro.
- O resultado de `preparar_proposta` passou a devolver `total_estimado` e a orientar o modelo a usar esse valor em vez de somar de cabeça.
- `_ensure_total_line` garante a linha no fim do resumo quando o modelo a omite, inserindo-a antes da pergunta de confirmação. O valor não é duplicado quando o modelo já o informou.
- O parâmetro `dados` passou a ser obrigatório no esquema da ferramenta, com descrição explícita dos campos por operação. Em um teste real, o modelo havia colocado tutor, animal e porte apenas no texto do resumo e repetido o erro de validação até encaminhar o cliente ao atendente; com `dados` obrigatório, o fluxo voltou a funcionar.
- Skills: P11 em `propostas.md` (valor por operação e total) e F7 em `formato.md` (posição da linha do total); etapa 2 do fluxo passou a exigir `dados` e `valor`.
- Nenhuma dependência nova foi adicionada.

**Arquivos modificados:**
- `app/core/formatting.py` — `format_brl`, que formata valores como "R$ 1.234,56".
- `app/core/agent.py` — campo `amount` em `Proposal` e `ProposalDraft`, `prepared_count` na conversa, parâmetro `valor`, `_parse_amount`, `_drafts_total`, `_ensure_total_line`, `total_estimado` no resultado da ferramenta e `dados` obrigatório no esquema.
- `app/core/test_agent.py` — testes de soma do total, linha do total no resumo, ausência de duplicação, omissão quando falta valor e aceitação de "R$ 1.234,56".
- `skills/propostas.md` — etapa 2, P11 e fluxo de confirmação.
- `skills/formato.md` — regra F7.
- `docs/cenarios_avaliacao.md` — total estimado no cenário C24.
- `README.md` — total estimado no resumo de várias operações.
- `registros/alteracoes.md` — esta entrada.

**Verificações executadas:**
- `manage.py check` sem problemas.
- `manage.py test` com 78 testes aprovados.
- Atendimento real com o Gemini (`gemini-3.5-flash-lite`): "banho para amanhã às 16h e hotel até quarta a tardinha", com "Wagner, Mel pequena", gerou banho de R$ 50,00 e hotel de R$ 120,00 e o resumo terminou com "Total estimado: R$ 170,00" antes da pergunta de confirmação.
- Atendimento real com três operações (banho e tosa, hotel e ração): total "R$ 319,90" no resumo e as três propostas registradas como pendentes após uma única confirmação.
