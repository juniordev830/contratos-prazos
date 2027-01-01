# Desenvolvimento e validação — Contratos e Prazos

## Estado implementado

CLI Python para controle local de contratos, vencimentos e renovação com JSON.

## Estrutura relevante

`src/contratos_prazos/records.py`, `core.py`, `storage.py`, `cli.py` e `tests/`.

## Como reproduzir verificações

`python -m pip install -e . pytest` e `pytest -q`; exemplos no README usam `python -m contratos_prazos.cli`.

Os exemplos devem usar entradas fictícias. Registrar explicitamente o que foi de fato executado no ambiente e comparar com o CI.

## Regressão prioritária

Validar prazo de renovação, vencimentos em ano bissexto, data invertida, número de centavos inválido, arquivo JSON truncado e duplicidade de ID. Testar também catálogos com
hard links (inclusive criados durante a transação), trava não vazia ou
com alias físico, nomes reservados e pacote fonte privado sem links.
Com dados fictícios, simular troca do catálogo antes da abertura, alteração
durante a leitura e desaparecimento após a inspeção: consulta, validação e
backup devem recusar inconsistências detectadas sem expor o caminho nem
criar saída parcial.
Verificar também as prévias de renovação e exclusão de um catálogo
compacto válido que excederia 1 MB após a serialização canônica: ambos
os comandos devem recusar sem gravar nem criar uma trava.
Verificar exportação CSV de observações fictícias com NUL, ESC, DEL, C1
e separadores Unicode: controles devem aparecer de forma visível, com
tabulação e CR/LF preservados. No relatório JSON, confirme a ausência
de controles de apresentação crus (DEL, C1, separadores e Bidi_Control),
com valores decodificados idênticos, inclusive escapes literais,
acentos e emojis. O catálogo deve conservar os mesmos bytes.
O teste do candidato fonte cobre o fluxo da CLI extraída.

## Próximos limites a resolver

O JSON é local e não criptografado. Planejar backup, auditoria e controle de acesso antes de armazenar contratos reais.

## Revisão de contribuição

- [ ] Mudança melhora uma regra, teste ou integração real.
- [ ] Cenários de entrada, saída e erro estão documentados.
- [ ] Nada de dados pessoais, credenciais ou arquivos gerados versionados.
- [ ] PR separado antes de alterar a principal.

### Recorte de início

Execute `summary --counts-only --begins-between 2027-01-01 2027-01-31` com um catálogo fictício. Confira os limites inclusivos, a interseção com vencimento e status, a rejeição de intervalo invertido sem saída e a igualdade dos bytes do catálogo antes e depois. O resumo representa os registros atuais, não um histórico.

### Recorte por sobreposição

Verifique contratos que terminam no primeiro dia, começam no último dia, atravessam o período inteiro ou ficam fora dele. O filtro `--overlaps` é inclusivo e combina os demais filtros em lista, exportação JSON/CSV e resumo. Compare os bytes do cadastro antes/depois; intervalos invertidos devem falhar mesmo sem registros. O recorte não reconstrói histórico jurídico.
