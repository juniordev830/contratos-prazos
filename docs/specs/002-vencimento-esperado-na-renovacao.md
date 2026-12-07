# Renovação com vencimento esperado

Uma simulação pode ficar desatualizada se outra operação renovar o mesmo contrato antes da confirmação. O operador pode dizer qual data de vencimento conferiu antes de gravar.

## Critérios de aceitação

- `renew ID --if-expires-on AAAA-MM-DD` só grava se a data atual do contrato corresponder à data informada. A comparação e a gravação usam a mesma operação protegida do catálogo.
- Se a data for inválida ou diferente, a operação termina com código 2, sem regravar o catálogo nem incrementar a contagem. Se divergir, o diagnóstico indica a data esperada e a atual.
- Também é possível usar a condição com `--dry-run` sem gravar. Sem a opção nova, o contrato e a saída dos comandos continuam iguais.
