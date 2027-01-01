# Contratos e Prazos

**Navegação** · [Funcionalidades implementadas](#funcionalidades-implementadas) · [Instalar e testar](#instalar-e-testar) · [Exemplo de uso no terminal](#exemplo-de-uso-no-terminal) · [Código e estudo](docs/ENGENHARIA_REVERSA.md)

Gerenciador local em **Python 3.10+**, com cadastro, renovação e alertas de vencimento. O núcleo antigo (`Contrato` e `proximos_vencimentos`) permanece compatível.

## Funcionalidades implementadas

- Cadastro e exclusão de contratos com identificação única.
- Validação de datas reais, valores em centavos, nomes e prazos.
- Registro de renovações, acrescentando dias ao vencimento anterior, com simulação prévia sem gravação.
- Consulta de contratos vencidos, prestes a vencer e ativos.
- Pesquisa por nome, contraparte ou identificador.
- Resumo com totais, valores, renovações e próximo vencimento.
- Armazenamento local em JSON versionado, com escrita atômica.
- Testes de regras de negócio, persistência e comandos de terminal.

**Limitações:** não há alertas automáticos, envio de mensagens, armazenamento de PDFs ou autenticação individual. Não é um gestor jurídico completo.

## Como os contratos são processados

<!-- mapa-arquitetura: referencia-2026-12-17 -->
```mermaid
flowchart TD
    subgraph MAPA["Fluxo do projeto"]
        subgraph interface ["TERMINAL"]
            cli("Comandos e opções<br/>cli.py")
            export("Consultas JSON/CSV e resumo<br/>filtros de início/vencimento/sobreposição e CSV protegido<br/>exporting.py · cli.py")
            cli -->|"exporta consultas"| export
        end
        subgraph domain ["REGRAS DOS CONTRATOS"]
            records("Validação e vencimentos<br/>records.py")
        end
        subgraph files ["PERSISTÊNCIA LOCAL"]
            storage("Leitura com conferência de identidade e escrita por caminho validado<br/>storage.py")
            lock("Trava exclusiva vazia<br/>_locking.py")
            filesCheck("Arquivos regulares e identidade<br/>_files.py")
            catalog[("Catálogo<br/>JSON")]
            storage -->|"bloqueia nas alterações"| lock
            storage -->|"abre com verificação"| filesCheck
            lock -->|"valida a trava"| filesCheck
            storage <-->|"lê ou substitui"| catalog
            lock ~~~ catalog
        end
        cli -->|"consulta ou atualiza"| storage
        cli -->|"filtra, simula ou altera"| records
        storage -->|"valida os registros"| records
    end

    classDef blue fill:#f0f4ff,stroke:#5975a2,color:#17243b
    classDef green fill:#effbf4,stroke:#537b66,color:#17243b
    classDef peach fill:#fff6eb,stroke:#95664c,color:#17243b
    class cli,export blue
    class records green
    class storage,lock,catalog,filesCheck peach
    style interface fill:#dce7fa,stroke:#5975a2,color:#17243b,rx:12px,ry:12px
    style domain fill:#dceee5,stroke:#537b66,color:#17243b,rx:12px,ry:12px
    style files fill:#f5e6d9,stroke:#95664c,color:#17243b,rx:12px,ry:12px
    style MAPA fill:#e4e8fb,stroke:#9b8cba,color:#232642,rx:14,ry:14
    linkStyle default stroke:#51466e,stroke-width:2px
```

A [CLI](src/contratos_prazos/cli.py) usa as [regras dos contratos](src/contratos_prazos/records.py)
para calcular vencimentos e operar sobre o catálogo. A [exportação](src/contratos_prazos/exporting.py)
formata as consultas, sem alterar o arquivo. Nas alterações efetivas, o
[armazenamento](src/contratos_prazos/storage.py) mantém a leitura, a validação e
a gravação sincronizadas. Uma prévia não reserva a operação: ao confirmar, as
condições são reavaliadas com os dados atuais.

## Instalar e testar

```bash
python -m pip install -e . pytest
pytest -q
```

## Exemplo de uso no terminal

Com dados **fictícios**, use um catálogo novo em uma pasta temporária para
não tocar nos contratos da sua conta. Em um terminal Bash (Linux, macOS ou
Git Bash):

```bash
demo_dir="$(mktemp -d)"
demo_db="$demo_dir/contratos.json"
python -m contratos_prazos.cli --data "$demo_db" add DEMO-001 "Contrato de suporte" "Empresa Fictícia" 2026-11-01 2027-11-01 120000 --renewal-days 30
python -m contratos_prazos.cli --data "$demo_db" list --status due --days 90 --as-of 2027-10-01
python -m contratos_prazos.cli --data "$demo_db" summary --as-of 2027-10-01 --days 90
python -m contratos_prazos.cli --data "$demo_db" renew DEMO-001 --dry-run
python -m contratos_prazos.cli --data "$demo_db" renew DEMO-001 --if-expires-on 2027-11-01
python -m contratos_prazos.cli --data "$demo_db" remove DEMO-001 --if-expires-on 2027-12-01 --dry-run
python -m contratos_prazos.cli --data "$demo_db" remove DEMO-001 --if-expires-on 2027-12-01
```

A consulta lista `DEMO-001` e o resumo mostra `A vencer: 1`. A prévia indica
`2027-12-01`; a renovação seguinte confirma essa data, e o último comando
remove somente o registro fictício do catálogo de teste. Em outro terminal,
crie uma pasta temporária nova e substitua `"$demo_db"` pelo caminho
completo de um novo arquivo `contratos.json` dentro dela.

Com `remove ID --dry-run`, confira a exclusão e a quantidade de contratos
restantes sem gravar. A prévia aceita a mesma proteção de vencimento do
comando real, mas não reserva a operação. Ambas as prévias (`renew` e
`remove`) validam também o limite de 1 MB do JSON que seria gravado,
usando a mesma serialização da escrita efetiva. Isso evita confirmar uma
simulação cujo catálogo compacto de entrada cabe no limite, mas cujo
formato completo de saída não cabe. A prévia não testa permissões de
escrita e não substitui a validação sob trava.

Para excluir somente se o vencimento não mudou desde sua consulta, use
`remove ID --if-expires-on AAAA-MM-DD`. Se a data atual for diferente,
o comando recusa a exclusão sem gravar alterações. Sem a opção, a exclusão
continua funcionando como antes.

A busca em `list` e `export` ignora maiúsculas e minúsculas e trata como iguais as formas Unicode equivalentes do mesmo acento, sem remover acentos nem alterar os dados salvos.


O valor `120000` significa **R$ 1.200,00** em centavos. Datas usam `AAAA-MM-DD`. Os comandos `list` e `summary` aceitam `--as-of AAAA-MM-DD` para reproduzir a situação em uma data de referência, sem depender do relógio do computador. Sem `--as-of`, utilizam a data local do sistema. Em `list`, `export` e `summary`, a janela de alerta `--days` vai de 0 a 3650 (padrão: 30). Com a mesma data e janela, o total “A vencer” do resumo corresponde à listagem `--status due` sem filtro de busca. Renovar adiciona o prazo informado ao vencimento anterior, independentemente da data de execução. Use `renew ID --dry-run` para conferir a data futura e a contagem de renovações **sem modificar o arquivo**. O cálculo respeita `--days N` quando informado; sem esse parâmetro, utiliza o prazo cadastrado. Confirme a mudança executando `renew ID` sem `--dry-run`. Um contrato inexistente ou prazo inválido gera erro sem gravação.

Para confirmar uma prévia sem renovar duas vezes após outra gravação, informe o
vencimento que você conferiu: `renew ID --if-expires-on 2026-12-31`. Se o
vencimento atual for diferente, o comando informa as duas datas e não grava.
A opção também funciona com `--dry-run`. Veja a
[especificação da condição](docs/specs/002-vencimento-esperado-na-renovacao.md).

Em terminais com codificação limitada, as mensagens exibem os caracteres
não representáveis como sequências de escape. A alteração é só na exibição;
as exportações JSON e CSV continuam em UTF-8.

Para uma consulta retrospectiva, acrescente `--only-started` a `list`,
`export` ou `summary`. Só entram contratos cujo início é igual ou anterior à
data de referência. Os vencidos já iniciados continuam aparecendo; o filtro
não é uma avaliação de vigência jurídica. Veja a
[especificação](docs/specs/003-consultar-contratos-ja-iniciados.md).

Use `list --sort-by amount-desc` ou `export --sort-by amount-desc` (JSON e CSV) para priorizar os contratos de maior valor dentro dos filtros. Empates mantêm a ordem padrão por vencimento; sem a opção, a ordem não muda.

Para planejar por mês ou trimestre, use `--expires-between INÍCIO FIM` em
`list`, `export` ou `summary`, com datas em `AAAA-MM-DD` e os dois dias
incluídos. Por exemplo, `list --expires-between 2027-01-01 2027-01-31` só
mostra vencimentos em janeiro. A situação continua sendo calculada com
`--as-of` e `--days`; o intervalo apenas restringe quais contratos entram
na consulta, junto com os demais filtros. Datas invertidas são recusadas.
A exportação JSON informa o intervalo quando selecionado; o CSV mantém
as mesmas colunas. Nenhum dos três comandos altera o catálogo.

Para consultar contratos iniciados em determinado período, use
`--begins-between INÍCIO FIM` nos mesmos três comandos. Ambos os limites
são inclusivos; o início registrado não muda ao renovar. O filtro combina
por interseção com `--expires-between`, `--only-started`, busca e status.
Datas invertidas são recusadas mesmo com catálogo vazio. JSON de exportação
inclui `started_between` quando solicitado; o formato CSV não muda.

```bash
python -m contratos_prazos.cli summary --counts-only --begins-between 2027-01-01 2027-03-31 --as-of 2027-04-01
```

O relatório usa os vencimentos e estados atuais do catálogo, não reconstrói
o histórico jurídico do período. A consulta não modifica o arquivo.

Para planejar sem compartilhar detalhes dos contratos, use:

```bash
python -m contratos_prazos.cli summary --by-month-json --expires-between 2027-01-01 2027-03-31
```

A saída contém apenas mês e quantidade (por exemplo,
`[{"month": "2027-01", "count": 2}]`). Os meses aparecem em ordem
cronológica, sem incluir meses sem vencimentos; sem resultados, a saída é
`[]`. A contagem usa os mesmos filtros do resumo, inclui vencimentos
passados se estiverem na seleção e não modifica o catálogo. Sem
`--by-month-json`, o resumo continua em texto.
Para consultar contratos cujo intervalo cadastrado toca ou cruza um período,
use `--overlaps INÍCIO FIM` em `list`, `export` ou `summary`. Ambos os
limites são inclusivos: um contrato que termina no primeiro dia, começa no
último dia ou abrange o período inteiro entra na seleção. O filtro pode ser
combinado com os recortes de início, vencimento, situação e busca; todos
precisam corresponder. O JSON detalhado acrescenta `overlaps` somente quando
informado; colunas CSV e os demais formatos de resumo não mudam.

```bash
python -m contratos_prazos.cli --data "$demo_db" summary --counts-only --overlaps 2027-01-01 2027-03-31 --as-of 2027-01-01
```

O recorte usa apenas as datas atualmente cadastradas. Não recupera versões
anteriores, contratos excluídos nem determina vigência jurídica. A consulta
não grava ou altera registros. Um intervalo invertido é rejeitado, inclusive
com o catálogo vazio.

Para integrar o resumo com outro programa, use `summary --json`. Ele retorna
apenas contagens, total em centavos e próximo vencimento (ou `null`), sem
identificadores, nomes ou anotações. Os filtros do resumo continuam valendo.
Para compartilhar apenas contagens por situação e o total de renovações, use
`summary --counts-only`. A saída JSON contém somente `total`, `active`,
`due`, `expired` e `renewals`, sem valores monetários, datas ou campos
individuais. Com uma seleção vazia, todas as contagens são zero. Os filtros
continuam valendo e o catálogo não muda. Contagens ainda podem revelar atividade.
As opções `--json`, `--by-month-json` e `--counts-only` são mutuamente exclusivas.

Em todos os modos, `summary --query suporte` restringe a agregação aos contratos
que correspondem ao mesmo filtro de título, contraparte ou ID de `list` e
`export`. O filtro pode ser combinado com o intervalo de vencimento.
O resumo também aceita `--status all|expired|due|active` (padrão: `all`),
aplicando o mesmo recorte de `list` e `export` antes de calcular todas as
contagens, valores, próxima data e agrupamento mensal. Exemplo: `summary
--status due --as-of 2027-01-01 --days 30 --counts-only` contabiliza
exclusivamente os vencimentos de hoje até 30 dias, inclusive, sem dados individuais.

## Onde o registro fica

Por padrão, os dados são gravados em:

```text
~/.gx-contratos/contratos.json
```

Para escolher um caminho diferente, use a opção global `--data` **antes** do comando, ou a variável de ambiente `GX_CONTRACTS_FILE`. Exemplos:

```bash
python -m contratos_prazos.cli --data /tmp/contratos-demo.json summary
GX_CONTRACTS_FILE=/tmp/contratos-demo.json python -m contratos_prazos.cli list
```

Evite publicar arquivos JSON reais no GitHub: podem conter dados confidenciais de empresas ou clientes. O programa não criptografa os dados nem mantém backup automático.

O formato do catálogo aceita apenas `version` e `contracts` na raiz.
Se houver campos adicionais, o programa recusa o arquivo sem regravá-lo,
para não apagar informações de outra ferramenta silenciosamente. Chaves JSON
duplicadas também são recusadas; o diagnóstico não repete o nome da chave
nem seus possíveis caracteres de controle.
Títulos e contrapartes são campos de uma única linha: caracteres de controle
C0/C1, DEL e separadores Unicode de linha/parágrafo (U+2028/U+2029)
são recusados. Catálogos antigos com esses caracteres exigem correção
manual em uma cópia; nenhuma regravação automática é feita. Observações
multilinha continuam permitidas. Identificadores inválidos em renovação
ou exclusão são recusados sem repetir o texto digitado no diagnóstico.

Para verificar um catálogo ou backup existente antes de usá-lo, execute
`python -m contratos_prazos.cli --data copia.json validate`. O comando
confere formato e registros sem gravar ou copiar o arquivo, exibe só a
quantidade de contratos e retorna código 2 se o arquivo estiver ausente
ou inválido. Um catálogo válido com zero contratos passa normalmente.

Para criar um backup manual, use um destino novo em pasta privada já existente.
O comando valida o catálogo e copia seus bytes sem escrever na origem nem
substituir o destino. Consultas, validações e backups recusam mudanças
detectadas durante a leitura (incluindo substituição antes da abertura e
desaparecimento após a inspeção inicial), sem publicar cópia parcial. Consulte a cópia com `--data`, sem restaurá-la sobre
o catálogo ativo:

```bash
python -m contratos_prazos.cli --data /tmp/contratos-demo.json backup /tmp/contratos-demo-copia.json
python -m contratos_prazos.cli --data /tmp/contratos-demo-copia.json list
```

O sistema de arquivos do destino precisa suportar hard links para publicar a
cópia completa sem sobrescrever. Veja os
[critérios do backup](docs/specs/004-backup-local.md).

## API para outros aplicativos

```python
from datetime import date
from contratos_prazos.records import ContractRecord, add_contract, registry_summary

item = ContractRecord(
    id="suporte-01",
    title="Suporte técnico",
    counterparty="Empresa fictícia",
    started_on=date(2026, 1, 1),
    expires_on=date(2026, 12, 31),
    amount_cents=25000,
)
registry = add_contract([], item)
print(registry_summary(registry, date(2026, 11, 7)))
```

As operações de cadastro e renovação retornam novas listas, sem modificar as anteriores.

## Licença

Ainda não definida.

## Exportar consultas

`export` usa os mesmos filtros de `list`, preserva o JSON original e escreve somente o relatório na saída padrão:

```bash
python -m contratos_prazos.cli export --format json --as-of 2026-11-11
python -m contratos_prazos.cli export --format csv --status due --days 90 --query suporte --as-of 2026-11-11 > consulta.csv
```

Os relatórios JSON e CSV são exportados em UTF-8, independentemente da codificação do terminal. O JSON informa a data de referência, janela de alerta e situação de cada contrato. O CSV usa ponto e vírgula, valores inteiros em centavos e cabeçalho mesmo quando não há resultados. Textos que poderiam ser interpretados como fórmulas recebem apóstrofo no CSV, inclusive quando o sinal inicial é precedido de espaços ou BOM Unicode (U+FEFF); os valores armazenados e a exportação JSON permanecem originais. Na listagem em terminal e no CSV, controles direcionais Unicode (Bidi_Control) aparecem como sequências visíveis `\uXXXX`, sem alterar outras letras, acentos, emojis ou o cadastro. O CSV também torna visíveis caracteres de controle C0/C1, DEL e separadores Unicode de linha/parágrafo, preservando tabulação, CR e LF em células multilineares. Assim observações legadas com NUL ou ESC não entram como controles do relatório. O relatório JSON também representa os controles de apresentação (DEL, C1, separadores de linha/parágrafo e Bidi_Control) por escapes Unicode válidos, sem alterar o valor que seu leitor JSON decodifica. Acentos, emojis e sequências de escape literais são preservados. Use o valor decodificado quando precisar do texto original; trate-o como dado não confiável ao renderizar. A gravação do catálogo e as cópias de segurança permanecem inalteradas.

Para exportar sem as anotações, use `export --omit-notes` com JSON ou CSV.
Use também `--omit-counterparty` para remover o campo ou a coluna da contraparte.
A busca ainda pode filtrar pela contraparte; confirme que título, ID e outros
campos não identificam quem você pretende omitir. Isso não anonimiza a exportação.
Use `--omit-amount` para retirar o valor individual do JSON/CSV; combine com
`--omit-notes --omit-counterparty` conforme necessário. O resumo
`summary --omit-amount` (texto ou `--json`) também omite o total monetário.
A ordenação por valor ainda pode revelar a posição relativa dos contratos.
Em uma pasta temporária nova, por exemplo:

```bash
demo_db="$(mktemp -d)/contratos.json"
python -m contratos_prazos.cli --data "$demo_db" add DEMO-002 "Contrato de teste" "Empresa fictícia" 2026-11-01 2027-11-01 120000
python -m contratos_prazos.cli --data "$demo_db" export --format json --omit-notes --omit-counterparty --omit-amount --as-of 2027-10-01
python -m contratos_prazos.cli --data "$demo_db" summary --json --omit-amount --as-of 2027-10-01
```

Os filtros não mudam e o arquivo original é preservado. ID, título e datas
continuam no relatório; confira antes de compartilhar. O redirecionamento
`> consulta.csv` é executado pelo shell e pode substituir o arquivo de destino.

## Documentação para manutenção

O [guia de validação](docs/GUIA_DE_VALIDACAO.md) contém testes de regressão, pontos críticos e critérios para revisar a próxima alteração.

A API legada `Contrato(nome, vencimento)` agora exige uma data `date` real e um nome válido de até 160 caracteres, removendo espaços nas extremidades. A consulta de próximos vencimentos rejeita janelas não inteiras e desempata prazos iguais pelo nome do contrato.

Assim como o registro completo, a consulta legada limita sua entrada a 3.000 contratos e rejeita coleções maiores antes da ordenação dos vencimentos.

## Código e roteiro de estudo

Como imporia que uma renovação preserve o histórico e avance a data corretamente? O [guia de engenharia reversa](docs/ENGENHARIA_REVERSA.md) reúne o mapa dos módulos e uma pergunta técnica baseada no projeto.

Mantido por [João Junior](https://github.com/juniordev830).

### Gravação do catálogo

Em disco local, `add`, `renew` (sem `--dry-run`) e `remove` (sem `--dry-run`) usam uma
trava por catálogo para evitar que dois comandos sobrescrevam o trabalho
um do outro. Se estiver ocupado por mais de três segundos, o comando
retorna erro sem gravar; basta tentar de novo. O arquivo vazio
`.contratos.json.lock` (nome derivado do catálogo) é normal: não o apague
durante o uso. Consultas e simulações não o criam. A trava precisa continuar
vazia e com um único link físico. Nomes no formato `.<nome>.lock` são
reservados: operações de escrita e destinos de backup não podem usá-los.
As mutações também recusam catálogos com múltiplos hard links, inclusive
se detectados antes da substituição final: cada nome poderia permanecer com
uma versão divergente, incluindo contratos já excluídos no outro nome.
Consultas e backups independentes continuam permitidos; para editar, crie
uma cópia validada em destino novo. Antes de substituir o JSON, a atualização
compara seus bytes com os que leu sob a trava. Se outro programa já tiver
modificado, criado ou removido o arquivo, a operação recusa a gravação;
confira o catálogo antes de tentar novamente. Essa conferência não é atômica
com a substituição: a trava não coordena editores externos, versões antigas
ou pastas sincronizadas pela rede. A API de baixo nível `save_contracts`
continua substituindo deliberadamente o arquivo; para editar um catálogo
compartilhado entre CLI e biblioteca, use `update_contracts`.
Veja a [especificação](docs/specs/001-gravacoes-concorrentes.md).

### Candidato versionado e proteção dos arquivos

Veja o [guia de distribuição interna 0.1.1](docs/DISTRIBUICAO.md) para construir
um ZIP somente de fontes com manifest verificável, testar em diretório limpo e reverter.
O catálogo e a trava precisam ser arquivos regulares, não links simbólicos ou FIFOs.
Antes de normalizar o destino de gravação ou criar seus diretórios, são
verificados os componentes intermediários anteriores a `..`. Um arquivo comum
ou diretório inexistente não pode ser eliminado pela normalização e direcionar
uma alteração a outro catálogo. Diretórios existentes continuam navegáveis;
novos diretórios sem esse prefixo inválido continuam permitidos.
A leitura compara identidade, tamanho, número de links e metadados de
modificação antes da abertura, no descritor antes/depois e no caminho final.
Erros detectados permitem nova tentativa com a origem estável; isso não
constitui snapshot atômico contra escritores externos nem oferece isolamento
contra pastas hostis. Em POSIX, novos
catálogos, travas, backups e ZIPs são privados (modo 0600 ou mais restrito);
no Windows, configure permissões da pasta. O empacotador recusa arquivos
fonte ligados simbolicamente ou por hard link. O JSON continua sem criptografia e a licença autoral
continua indefinida. O candidato não constitui autorização para distribuição comercial.
