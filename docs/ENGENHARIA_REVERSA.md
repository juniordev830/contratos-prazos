# Engenharia reversa e estudo — Contratos e Prazos

## Objetivo e fluxo

Controle de contratos, renovação e alertas de vencimento. core.py guarda a consulta básica. records.py valida alterações nos registros, storage.py persiste e cli.py define como as operações são expostas. exporting.py torna visíveis controles de apresentação no terminal e CSV; o relatório JSON aplica escapes válidos após serializar, sem alterar os valores decodificados.

**Tecnologias identificadas** · Python.

**Revisão de referência** · `0dc5f7a4cdf1`.

## Mapa do código

| Caminho | Papel de leitura | Símbolos selecionados |
| --- | --- | --- |
| [src/contratos_prazos/__init__.py](../src/contratos_prazos/__init__.py) | Implementação | — |
| [src/contratos_prazos/cli.py](../src/contratos_prazos/cli.py) | Ponto de leitura para entrada ou composição | `parser`, `main` |
| [src/contratos_prazos/core.py](../src/contratos_prazos/core.py) | Implementação | `Contrato`, `Contrato.__post_init__`, `proximos_vencimentos` |
| [src/contratos_prazos/exporting.py](../src/contratos_prazos/exporting.py) | Implementação | `export_contracts`, `visible_text` |
| [src/contratos_prazos/records.py](../src/contratos_prazos/records.py) | Implementação | `parse_date`, `ContractRecord`, `ContractRecord.__post_init__`, `ContractRecord.to_dict`, `ContractRecord.from_dict`, `validate_registry`, `add_contract`, `remove_contract`, `renew_contract` |
| [src/contratos_prazos/_files.py](../src/contratos_prazos/_files.py) | Validação de arquivo regular, links e identidade | `check_regular`, `open_regular` |
| [src/contratos_prazos/_locking.py](../src/contratos_prazos/_locking.py) | Trava vazia de link físico único para transações cooperativas | `exclusive_catalog` |
| [src/contratos_prazos/storage.py](../src/contratos_prazos/storage.py) | Implementação | `default_path`, `_reject_duplicate_keys`, `_reject_nonfinite_number`, `load_contracts`, `save_contracts`, `update_contracts`, `backup_contracts` |

## Configuração e referências

Ambiente e dependências: [pyproject.toml](../pyproject.toml).

Referências existentes: [docs/GUIA_DE_VALIDACAO.md](GUIA_DE_VALIDACAO.md).

## Roteiro de estudo e desenvolvimento

1. Comece pelo fluxo descrito acima e localize seus pontos de entrada no mapa. Acompanhe uma entrada válida até a transformação ou a resposta.
2. Abra um teste relacionado ao fluxo e descreva qual regra ele protege. Compare o tratamento esperado para entradas válidas, inválidas e nos limites.
3. Ao adicionar uma regra, determine qual módulo controla o dado e cubra o caso nesse nível. Em seguida, confira o efeito no comando, na API ou na interface de entrada.

**Pergunta de entrevista**

Como imporia que uma renovação preserve o histórico e avance a data corretamente?

## Testes versionados

Arquivos para começar a leitura dos cenários de teste: [tests/test_cli.py](../tests/test_cli.py), [tests/test_core.py](../tests/test_core.py), [tests/test_exporting.py](../tests/test_exporting.py), [tests/test_records.py](../tests/test_records.py), [tests/test_renew_preview.py](../tests/test_renew_preview.py), [tests/test_storage.py](../tests/test_storage.py).

Os comandos e versões de runtime usados no CI ficam em [.github/workflows/ci.yml](../.github/workflows/ci.yml).

[Voltar ao README](../README.md).
