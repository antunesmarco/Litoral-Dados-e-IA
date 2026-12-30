# ADR-0005 Contratos de dados como fonte única de qualidade, catálogo e acesso

Status: aceito · Data: 2026-12-30

## Contexto
Regras de qualidade, documentação do catálogo e classificação de PII costumam divergir quando vivem em lugares diferentes.

## Decisão
Um YAML por camada (`contracts/`) descreve esquema, dono, regras, volumetria, atraso e PII. Dele saem as regras
de qualidade (`quality.py`), o catálogo (`catalog.py`) e o bloqueio de colunas pessoais (`access.py`).
Nomes de tabela e coluna no SQL vêm só desses contratos; valores sempre por parâmetro (por isso o B608 do bandit
está desligado com justificativa).

## Consequências
- Mudar o esquema exige mudar o contrato no mesmo PR, e o CI pega a divergência.
- O formato é próprio; dá para migrar para o padrão Open Data Contract Standard sem mudar o conceito.
