# Cópia local verificada do catálogo

- `backup DESTINO` copia os bytes de um catálogo local existente depois de validar schema, registros, UTF-8 e tamanho com as mesmas regras da consulta. Um catálogo vazio válido pode ser copiado; origem ausente ou inválida não gera arquivo.
- Não escreve na origem, não cria backup automático e não restaura nem sobrescreve arquivos. O destino precisa estar em pasta existente; um destino já ocupado, inclusive a origem, é recusado. Também recusa nomes reservados `.<nome>.lock`.
- A cópia só fica visível no nome solicitado após a escrita completa. O volume de destino precisa suportar hard links; quando não suportar, o comando falha sem degradar para uma gravação parcial.
- A cópia é um catálogo independente e pode ser consultada com `--data`; não contém metadados de exportação, não é criptografada e deve ficar em local privado.

- A leitura verifica identidade, tamanho, número de links e metadados da origem antes da abertura, no descritor antes/depois e no caminho final. Alterações detectadas abortam consultas e backups antes da publicação; o desaparecimento após a inspeção inicial não é interpretado como catálogo vazio. Não há garantia de snapshot atômico contra escritores externos; repita com a origem estável.
- No Windows, a comparação entre o caminho e o descritor usa a data de criação comum (`st_birthtime_ns` quando disponível), pois os valores de `st_ctime_ns` podem ter semânticas distintas. Cada tipo de observação ainda compara seus metadados completos antes/depois. Veja a [documentação do Python 3.12](https://docs.python.org/3.12/library/os.html#os.stat_result).
