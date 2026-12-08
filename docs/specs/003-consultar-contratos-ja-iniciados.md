# Consultar contratos já iniciados na data de referência

`list`, `export` e `summary` aceitam `--only-started`. Quando informado,
exclui da seleção contratos com início posterior a `--as-of` (ou à data local
de referência se não informada). Um contrato que começa na data entra. Contratos
já iniciados e vencidos continuam disponíveis; o filtro não altera como os
status são calculados. Não é uma avaliação de vigência jurídica.

O filtro combina com busca e status em listagem/exportação. O resumo calcula
contagem, valores, renovações e próximo vencimento somente sobre a seleção.
O JSON de exportação indica `started_only: true` quando o filtro está ativo;
as colunas CSV e as saídas sem a opção permanecem iguais. Nenhuma consulta
cria trava, altera o arquivo ou registra alertas.
