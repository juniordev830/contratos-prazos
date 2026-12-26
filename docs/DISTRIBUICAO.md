# Candidato local 0.1.1

A CLI requer CPython 3.10+ e usa apenas a biblioteca padrão em execução.
O empacotador usa CPython 3.11+ (tomllib), não instala dependências, não consulta a rede
nem inclui dados, caches, binários ou catálogos. Para avaliação interna, não para revenda:

```bash
python tools/package_candidate.py /tmp/contratos-candidato.zip
python -m zipfile -e /tmp/contratos-candidato.zip /tmp/contratos-candidato
cd /tmp/contratos-candidato
PYTHONPATH=src python -m contratos_prazos.cli --help
```

No PowerShell, use `$env:PYTHONPATH = 'src'` antes do último comando.
O destino do ZIP deve ser novo e é aberto com modo 0600 (ou mais restrito)
em POSIX. Fontes com links simbólicos ou físicos são recusadas; não faça
o empacotamento em checkout ou diretório de destino controlado por terceiros.
O manifest contém SHA-256 de cada arquivo.
Dois pacotes no mesmo ambiente, com fontes idênticas, devem ter SHA-256 igual.
Não se afirma identidade entre versões distintas da biblioteca de compressão.

Licença autoral ainda não declarada; o candidato não autoriza redistribuição.
`setuptools` é dependência de build, `pytest` de desenvolvimento; nenhum deles é distribuído.
Para reverter a versão, guarde a pasta anterior e uma cópia validada do JSON;
esta atualização mantém o esquema 1. Não sobrescreva o catálogo ativo durante a reversão.

## Proteção operacional

O catálogo e seu arquivo de trava devem ser arquivos regulares, não links simbólicos,
FIFOs ou dispositivos. Para gravações, o catálogo e a trava devem possuir
um único link físico; a trava deve estar vazia. Nomes no formato
`.<nome>.lock` não podem receber catálogos ou backups. Links físicos para
catálogos ainda permitem consultas/backup independente, mas não edição.
Os novos catálogos, backups, travas e ZIPs têm modo 0600 em POSIX (ou
mais restrito); não há garantia equivalente de ACL no Windows. Use pastas locais privadas cujo conteúdo não
possa ser alterado por outras contas; não confie nos caminhos de terceiros.
Diretórios ancestrais, permissões já existentes, editores externos, rede/sincronização,
substituição concorrente hostil (a verificação de identidade não é uma operação
atômica com a abertura ou troca do nome) e criptografia estão fora desta garantia.
A atualização verifica os bytes atuais antes de publicar; mudanças externas
já observáveis nesse momento interrompem a escrita. Ainda pode ocorrer uma
troca externa entre a verificação e a substituição, por isso use a trava
cooperativa em todos os escritores. Falhas do sistema de arquivos não
reproduzem caminhos no diagnóstico da CLI.

O ZIP contém somente fontes de execução e documentação. A suíte de testes e o
empacotador ficam no repositório original; execute `pytest -q` a partir do clone.

### Medição local

No clone, execute `PYTHONPATH=src python tools/benchmark.py` (PowerShell: defina
`$env:PYTHONPATH = 'src'`). Em Linux/CPython 3.12.16, cinco execuções por tamanho:
medianas do fluxo completo de gravação atômica, leitura, resumo e backup de
100, 1.000 e 3.000 contratos fictícios foram 4,53 ms, 28,26 ms e 86,62 ms,
respectivamente (arquivos de 28.030, 280.930 e 844.930 bytes). A carga e o
sistema de arquivos influenciam o resultado; não é um SLA.
