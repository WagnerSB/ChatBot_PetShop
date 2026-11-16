# Instruções para agentes de IA — Projeto Pet Shop

## Regra obrigatória: registro de modificações

Toda vez que realizar qualquer modificação no projeto, o agente deve obrigatoriamente registrar o que foi feito no arquivo `registros/alteracoes.md`.

Essa regra se aplica a qualquer tipo de alteração, incluindo:
- Criação, edição ou exclusão de arquivos.
- Alterações no código-fonte e nas ferramentas.
- Criação ou modificação de Skills.
- Alterações na estrutura ou no esquema do banco de dados PostgreSQL.
- Modificações em consultas SQL, configurações e documentação.
- Correções de erros e melhorias no funcionamento do sistema.

### Como registrar

Após realizar as modificações, o agente deve adicionar uma nova entrada ao final de `registros/alteracoes.md`, seguindo o modelo:

```markdown
## [AAAA-MM-DD HH:MM] - Título da modificação

**Descrição:**
- Descrever o que foi realizado.
- Explicar quais funcionalidades foram criadas, alteradas ou corrigidas.

**Arquivos modificados:**
- `caminho/do/arquivo.py` — descrição da alteração.

**Motivo:**
- Explicar por que a modificação foi necessária.

**Validação:**
- Informar quais testes ou verificações foram realizados.
- Caso não tenham sido realizados, informar isso explicitamente.

**Observações:**
- Registrar problemas encontrados, limitações ou pontos que precisam de atenção.
```

### Regras que devem ser respeitadas

1. **Nunca realizar modificações sem gerar o respectivo registro.**
2. Sempre adicionar novas entradas ao final do arquivo, sem apagar ou sobrescrever registros anteriores.
3. Utilizar a data e o horário reais da realização da alteração.
4. Ser objetivo, mas fornecer detalhes suficientes para que outra pessoa consiga entender o que foi modificado.
5. Registrar também alterações que não funcionaram como esperado, explicando o problema.
6. Se uma tarefa envolver várias modificações relacionadas, elas podem ser agrupadas em uma única entrada, desde que todas sejam descritas.
7. Não afirmar que testes foram executados quando isso não aconteceu.
8. Caso não seja possível atualizar o arquivo de registro, informar explicitamente essa situação ao usuário e não considerar a tarefa concluída.

### Importante

O registro de modificações é obrigatório e faz parte do fluxo de trabalho do projeto. Antes de finalizar qualquer tarefa, o agente deve verificar se todas as alterações realizadas foram documentadas em `registros/alteracoes.md`.

O agente também deve preservar os registros anteriores e não modificar o histórico para ocultar alterações realizadas.