# 001: gravações concorrentes do catálogo local

A troca atômica do JSON evita arquivos incompletos, mas dois comandos
podem ler a mesma versão antes de gravar e um deles perder a alteração do
outro. Em disco local, serializar leitura, alteração e gravação por catálogo.

## Aceitação

- Dois cadastros concorrentes de IDs diferentes permanecem no JSON.
  Duas renovações do mesmo contrato acumulam as duas datas e contagens.
- Uma gravação ocupada espera por tempo limitado; ao expirar, retorna
  erro legível sem alterar o registro. Uma falha de processo libera a trava.
- A trava é regular, vazia e de link físico único. Seu padrão de nome
  `.<nome>.lock` é reservado nas gravações e nos destinos de backup.
- Gravações recusam catálogos com múltiplos links físicos antes de iniciar
  a transação e novamente antes da substituição; consultas e simulações
  permanecem sem gravação. Uma cópia independente validada pode ser editada.
- Antes da substituição final, `update_contracts` compara os bytes do
  catálogo com os lidos sob a trava, distinguindo ausência de arquivo de
  catálogo vazio. Alterações externas já visíveis causam erro, preservando
  os bytes atuais e removendo o arquivo temporário. A verificação não é
  atômica com a troca de nome e não substitui a cooperação dos escritores.
- Consultas e simulações não criam trava. Formato e comandos existentes
  permanecem compatíveis. Não é coordenação para rede ou editor externo.
- Testes iniciam processos reais do CLI e a CI verifica Linux e Windows.
