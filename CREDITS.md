# Créditos e licenças

Este projeto é uma **camada de integração independente**. Não é oficial, não é
mantido pela Receita Federal do Brasil nem pelo SERPRO, e não altera o código
das calculadoras.

## Código upstream (MIT — Receita Federal do Brasil)

| Repositório | Commit fixado | Licença |
|---|---|---|
| [ReceitaFederal/calculadora-rtc-regime-regular](https://github.com/ReceitaFederal/calculadora-rtc-regime-regular) | `0d4b073da96db8d015e50736d1552bbc7623224e` | MIT, Copyright (c) 2026 Receita Federal do Brasil |
| [ReceitaFederal/calculadora-rtc-simples-nacional](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional) | `a926d5a76095ac0295a6612a9a54db7ffead2396` | MIT, Copyright (c) 2026 Receita Federal do Brasil |
| [ReceitaFederal/calculadora-rtc-gerador-danfse](https://github.com/ReceitaFederal/calculadora-rtc-gerador-danfse) | `8d79e6b2f7fad6375340afcb51c85ed370c64a14` | MIT, Copyright (c) 2026 Receita Federal do Brasil |

Os textos completos das licenças estão nos arquivos `LICENSE` de cada repositório
oficial. O código deles **não é versionado aqui**: `scripts/fetch-upstream.sh` o
baixa em `upstream/` (ignorado pelo Git) nos commits acima.

## Código deste repositório

Dockerfiles, `docker-compose.yml`, servidor MCP, scripts e documentação são
distribuídos sob a licença MIT descrita em [`LICENSE`](LICENSE).

## Aviso importante

As calculadoras podem produzir resultados **simulados** para fatos geradores
posteriores a 2025-12-31. Este projeto apenas expõe as APIs oficiais; não
valida resultados nem substitui orientação tributária profissional.
