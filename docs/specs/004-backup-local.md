# Cópia local verificada do catálogo

- `backup DESTINO` copia os bytes de um catálogo local existente depois de validar schema, registros, UTF-8 e tamanho com as mesmas regras da consulta. Um catálogo vazio válido pode ser copiado; origem ausente ou inválida não gera arquivo.
- Não escreve na origem, não cria backup automático e não restaura nem sobrescreve arquivos. O destino precisa estar em pasta existente; um destino já ocupado, inclusive a origem, é recusado. Também recusa nomes reservados `.<nome>.lock`.
- A cópia só fica visível no nome solicitado após a escrita completa. O volume de destino precisa suportar hard links; quando não suportar, o comando falha sem degradar para uma gravação parcial.
- A cópia é um catálogo independente e pode ser consultada com `--data`; não contém metadados de exportação, não é criptografada e deve ficar em local privado.
