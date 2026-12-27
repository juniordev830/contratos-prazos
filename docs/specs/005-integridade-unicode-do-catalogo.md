# Recusar texto que não pode voltar a UTF-8

- Título, contraparte e observações devem ser representáveis em UTF-8.
  Um escape JSON isolado que vire caractere incompleto não é um texto válido.
- A validação pertence ao registro para que exportar, renovar e validar
  backups rejeitem o mesmo catálogo, sem saída parcial ou cópia publicada.
- O diagnóstico indica apenas o campo afetado, sem o valor; a origem não
  muda. Acentos, caracteres suplementares e quebras de linha nas observações
  continuam aceitos. Datas, prazos e formato JSON não mudam.

- Título e contraparte, exibidos em uma linha por registro, recusam C0, DEL,
  C1 e U+2028/U+2029 antes de qualquer normalização. Catálogos anteriores com
  esses caracteres são rejeitados sem alteração. Observações ainda podem
  conter quebras de linha.
- Um identificador de consulta inválido em renovação ou exclusão recebe
  diagnóstico genérico antes da busca, sem reproduzir o valor digitado.

## Visualização de texto

A listagem no terminal e o CSV devem representar caracteres Unicode Bidi_Control como sequências visíveis `\uXXXX`, preservando o conteúdo restante. O CSV continua protegendo fórmulas. O relatório JSON representa DEL/C1, separadores de linha/parágrafo e Bidi_Control por escapes Unicode válidos, preservando inclusive sequências de escape literais. O catálogo, backups e valores JSON decodificados preservam o original; esta proteção não é anonimização nem substitui a validação do consumidor JSON.
