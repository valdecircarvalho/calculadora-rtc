# 6. Análise de publicação, front-end e superfície de dados

> Documento de decisão — 2026-11-30. Consolida a análise sobre (a) levar o projeto para um servidor,
> (b) a existência (ou não) de front-end nos repos oficiais e o custo de criar um, e (c) quais dados
> trafegam pelas ferramentas. Todos os caminhos citados são relativos à raiz deste repositório.

> [!NOTE]
> **Decisão registrada em 2026-11-30:** não avançar com a publicação em produção nem com a criação de
> um front-end. O projeto permanece como está — uso local via Docker + página institucional no GitHub
> Pages. Este documento registra a análise para consulta futura; as recomendações abaixo **não** são
> um plano de trabalho em andamento.

## 6.1 Resumo executivo

| Pergunta | Resposta curta |
|---|---|
| Os repos oficiais têm front-end? | **Não.** São três APIs (duas Spring Boot, uma Go). A única "web UI" é o Swagger/OpenAPI servido por biblioteca. A documentação oficial cita um **frontend Angular externo** e um "portal da RTC", mas nenhum dos dois está versionado nos três clones. |
| Dá para criar uma versão com front-end? | **Sim, sem mexer nas regras tributárias.** Um MVP com 4 telas é da ordem de 3–10 dias; um "portal" completo, 3–5 semanas. O risco é reimplementar regras na UI — não fazer isso. |
| Posso publicar no meu servidor "sem compromisso"? | **Tecnicamente sim; operacionalmente não no sentido de "sem controles".** O modo de baixo compromisso é uma **demo privada** (HTTPS + Cloudflare Access/OAuth + rate limit) com aviso visível e sem SLA. |
| Tem dados sensíveis? | **Sim, principalmente no `gerar_danfse`**: o XML da NFS-e pode conter CNPJ/CPF, nome, endereço, valores e chave de acesso. Os exemplos do repo são fictícios (`CNPJ 12345678000195`, `NFS123`, `Prestador`). |
| Qual é o melhor caminho de produção? | **VPS pequena + Docker Compose + Caddy/Traefik na frente + imagens no GHCR.** Kubernetes/Fly.io/Cloud Run são sobreengenharia para quatro containers com duas JVMs e um volume de PDFs. |

---

## 6.2 Os repos oficiais têm front-end?

**Não.** Varredura dos três clones em `upstream/` não encontrou nenhum `.html`, `.js`, `.ts`, `.tsx`, `.jsx`, `.css`, `package.json`, `vite.config.*`, `angular.json`, diretório `static/` ou `templates/`, nem controllers MVC. Todos os controllers são REST.

| Repositório oficial | O que existe no lugar da UI | Evidência |
|---|---|---|
| `calculadora-rtc-regime-regular` | API REST Spring Boot + Swagger UI (`springdoc` 3.2.0) | `upstream/calculadora-rtc-regime-regular/README.md:5,19`; `pom.xml:62-65`; `src/main/resources/application-offline.yml:81-84,94-109`; `src/main/java/.../controller/CalculadoraTributoController.java:31-40` |
| `calculadora-rtc-simples-nacional` | API REST Spring Boot + Swagger UI | `upstream/calculadora-rtc-simples-nacional/README.md:5,19`; `pom.xml:60-63`; `src/main/resources/application-offline.yml:78-81,91-106` |
| `calculadora-rtc-gerador-danfse` | Serviço HTTP Go (Echo) que devolve PDF; Swagger UI via `echo-swagger` | `upstream/calculadora-rtc-gerador-danfse/README.md:1-3`; `internal/controller/router.go:88-105`; `internal/controller/danfse.go:46-47`; `go.mod:9` |

### O que existe "no lugar"

- **APIs REST e documentação interativa:** Swagger UI em `/api/swagger-ui.html` (Java) e `/api/swagger-ui/index.html` (Go), com specs OpenAPI 3.1 / Swagger 2.0. É a única interface web servida, e vem de dependências de terceiros — não é código dos repos.
- **PDF gerado no servidor:** o gerador de DANFSe usa a biblioteca Folio diretamente. O ADR `docs/adr/ADR003-renderizacao-direta-de-pdf-com-folio.md:13-21` **rejeita explicitamente** gerar HTML e converter com navegador. O único asset embedado é `internal/renderer/assets/logo-nfse.png` (`internal/renderer/renderer.go:19-23`).
- **WASM, mas não UI:** `cmd/danfse-wasm/main.go:1,20-31` expõe `danfseWasm.gerarPdf` para JavaScript no navegador (`js.Global()`), sem HTML/CSS. É uma biblioteca a ser incorporada por uma página de terceiros.

### O frontend que existe, mas não está aqui

A documentação oficial deixa claro que há um consumidor externo:

- `upstream/calculadora-rtc-simples-nacional/docs/adr/ADR012-seguranca-e-cors.md:13`: "A API é consumida pelo **frontend da RTC Calculadora (Angular)** por URL absoluta, em origem diferente." A linha 33 cita `http://localhost:4200` como origem de desenvolvimento do frontend. A config correspondente está em `application-offline.yml:108-118` (`APP_CORS_ALLOWED_ORIGINS`).
- `upstream/calculadora-rtc-regime-regular/src/main/java/br/gov/serpro/rtc/config/security/WebSecurityConfig.java:33-34`: comentário literal — "necessario para colocar o Swagger dentro de um frame no **frontend do portal da RTC**".
- `upstream/calculadora-rtc-regime-regular/ROADMAP.md:10,37` e `upstream/calculadora-rtc-simples-nacional/ROADMAP.md:100` falam em "simulador online" como forma de acesso — descrição institucional, não código versionado aqui.

**Conclusão:** se queremos um front-end para este projeto, ele é **novo código nosso**, não algo que falta "ligar" nos repos oficiais.

---

## 6.3 Complexidade de uma versão com front-end

### 6.3.1 O que dá para fazer

A regra de ouro: **a UI apenas coleta inputs e exibe outputs**. Nenhuma alíquota, CST, `cClassTrib`, arredondamento ou regra de simulated data pode ser calculada no browser — isso continua nas APIs oficiais. O adaptador MCP já garante isso no backend (`mcp/server.py:15-16`, `docs/03-abordagem-mcp.md:5-12`).

Escopo proposto (MVP):

| Tela | O que faz | Backend usado |
|---|---|---|
| Início | Aviso de não-afiliação e dados simulados, cards para as três calculadoras, link para o repo e para o Pages | Estático |
| Regime geral | Formulário de operação + itens; modo "observabilidade" (padrão) ou "estrito"; tabela de resultado por item com `estadoItem`, `vBC`, `vCBS`, `vIBS`, avisos e erros estruturados; copiar/exportar JSON | `calcular_rtc_regime_geral_com_observabilidade`, `calcular_rtc_regime_geral` |
| Simples Nacional | Formulário com data, `tpDoc`, regime, alíquotas efetivas e itens; autocomplete de `cAtivSN` via tool de listagem; resultado com `resolucaoAliquotas`, estado por item e totais | `calcular_simples_nacional`, `listar_atividades_simples_nacional` |
| DANFSe | Textarea/colagem de XML, opções `stc` e `canhoto`, validação de tamanho, preview do PDF via `blob:`, download, SHA-256, botão opcional de base64 | `gerar_danfse` |

Fase 2 (se houver uso real): status das três APIs (`status_rtc`), catálogo de erros (`consultar_erro_rtc`), histórico local de simulações no `localStorage`, comparação entre duas simulações, exportação CSV.

### 6.3.2 O que **não** fazer

- Não calcular nada no cliente (nem "só um preview" de alíquota).
- Não transformar valores monetários em `number`: o contrato preserva strings como `"222.00"` (`docs/01-analise-dos-repositorios.md:104-110`). Use `inputmode="decimal"` e envie string.
- Não esconder o aviso de dados simulados: o header `x-warning-dados-simulados` precisa aparecer em destaque no resultado (`mcp/server.py:189-195`).
- Não aceitar XML/PDF com dados reais em demo pública; não persistir PDFs além do necessário.
- Não chamar o WASM do DANFSe no browser "para economizar servidor": ele exige a página que ainda não existe e duplicaria o pipeline de PDF.

### 6.3.3 Arquitetura: três opções

| Opção | Como funciona | Vantagem | Desvantagem |
|---|---|---|---|
| **A. BFF (recomendada)** | Browser chama REST simples num backend nosso; o BFF chama as APIs internas da rede Compose e mantém token/OAuth | Browser limpo, segredos fora do cliente, tratamento de erro e aviso centralizados | Mais um serviço para manter |
| B. Cliente MCP no browser | SPA usa o SDK MCP em TypeScript contra `https://.../mcp` | Demo fiel ao protocolo; menos código server-side | Precisa tratar headers/sessão do Streamable HTTP, CORS e auth no cliente; expõe o MCP diretamente |
| C. Chamada direta às APIs Java/Go | SPA chama as URLs internas | Menos camadas | Perde o vocabulário único e tem que reimplementar metadados/avisos/erros — duplica trabalho do adaptador |

Mesmo na opção A, o BFF pode chamar o `rtc-mcp` por HTTP em vez das APIs: mantém um único contrato (as 7 tools). Isso é preferível a espelhar quatro endpoints diferentes.

### 6.3.4 Layout de telas (wireframes)

**Regime geral**

```
┌──────────────────────────────────────────────────────────────────────────┐
│ calculadora-rtc   Regime geral | Simples | DANFSe | Status    [GitHub ↗] │
├──────────────────────────────────────────────────────────────────────────┤
│ ⚠ Independente, não oficial · resultados simulados após 2025-12-31      │
├──────────────────────────────────────────────────────────────────────────┤
│ Dados da operação                                                        │
│  ID [op-1]   Versão [1]   Fato gerador [2027-03-15]   Município [3550308]│
│  Tipo doc [55 ▾]   UF [SP ▾]   Modo (•) observabilidade ( ) estrito      │
│ Itens  [+ Adicionar item]                                                │
│ ┌────┬───────┬──────────┬──────────────┬──────────┬─────────────────────┐│
│ │ #  │ CST   │cClassTrib│ baseCalculo  │ qtd/unid │ NCM / NBS (opcional)││
│ ├────┼───────┼──────────┼──────────────┼──────────┼─────────────────────┤│
│ │ 1  │ [000] │ [000001] │ [200.00]     │ [1/UN]   │ [        ]          ││
│ └────┴───────┴──────────┴──────────────┴──────────┴─────────────────────┘│
│                                                       [ Calcular ]       │
├──────────────────────────────────────────────────────────────────────────┤
│ Resultado        app 1.7.3 · DB V0074        [ Copiar JSON ] [ Exportar ]│
│ ┌────┬────────────────┬─────────┬──────────┬──────────┬────────────────┐ │
│ │ #  │ estadoItem     │ vBC     │ vCBS     │ vIBS     │ aviso / erro   │ │
│ ├────┼────────────────┼─────────┼──────────┼──────────┼────────────────┤ │
│ │ 1  │ CALCULADO      │ 200.00  │ 1.80     │ ...      │ —              │ │
│ └────┴────────────────┴─────────┴──────────┴──────────┴────────────────┘ │
│ ⓘ Dados simulados. Não apresentar como valor tributário definitivo.     │
└──────────────────────────────────────────────────────────────────────────┘
```

**Simples Nacional**

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Simples Nacional                                                         │
│ Data [2027-03-15]  TpDoc [55 ▾]  CRT [01 ▾]  Regime apuração [  ▾]       │
│ Alíquotas efetivas [+ adicionar par chave/valor]  (string, até 34 casas) │
│ Itens                                                                    │
│ ┌────┬─────────────┬──────────┬──────────────┬──────────┬─────────────┐  │
│ │ #  │ cAtivSN 🔎  │cClassTrib│ baseCalculo  │ tribISSQN│ tpRetISSQN  │  │
│ │ 1  │ [07 ──────] │ [000001] │ [10000.00]   │ [1 ▾]    │ [0 ▾]       │  │
│ └────┴─────────────┴──────────┴──────────────┴──────────┴─────────────┘  │
│                                                       [ Calcular ]       │
│ Resultado: resolução de alíquotas · estado por item · totais (strings)  │
└──────────────────────────────────────────────────────────────────────────┘
```

**DANFSe**

```
┌──────────────────────────────────────────────────────────────────────────┐
│ DANFSe — XML de NFS-e → PDF                                              │
│ ┌── XML (máx. 5 MiB) ─────────────────────────────────────────────────┐  │
│ │ <NFSe><infNFSe Id="NFS123"> ...                                     │  │
│ └──────────────────────────────────────────────────────────────────────┘  │
│ Situação [0 - válida ▾]   Canhoto [x]   Incluir base64 [ ]               │
│ [ Gerar PDF ]                                                            │
│ Pré-visualização (blob)          SHA-256: 9f2a...  1 página · 78.143 B  │
│ [ Baixar PDF ] [ Copiar base64 ]  ⚠ Não usar XML com dados reais         │
└──────────────────────────────────────────────────────────────────────────┘
```

**Status**

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Status do ambiente            [ Atualizar ]                              │
│ ┌──────────────┬────────────┬────────────────────────────────────────┐   │
│ │ rtc-regime   │ ● healthy  │ app 1.7.3 · DB V0074                   │   │
│ │ rtc-simples  │ ● healthy  │ app ... · DB V0074                     │   │
│ │ rtc-danfse   │ ● healthy  │ uptime / ready                         │   │
│ └──────────────┴────────────┴────────────────────────────────────────┘   │
│ Catálogo de erros: [ REG-001 | VSN-039 | ... ] → título + detalhe        │
└──────────────────────────────────────────────────────────────────────────┘
```

### 6.3.5 Stack e estimativa

Stack sugerida: **Vite + React + TypeScript + Tailwind + shadcn/ui**, `react-hook-form` + `zod` para os formulários (os schemas Zod espelham os modelos Pydantic do MCP), preview de PDF via `URL.createObjectURL`. Se precisarmos de SSR/SEO para a página institucional, Next.js com as mesmas peças.

| Escopo | Estimativa grosseira | O que entra |
|---|---|---|
| MVP estático (4 telas, BFF simples) | 3–5 dias | Formulários, tabelas de resultado, preview/download de PDF, avisos, responsivo |
| MVP "publicável" | 7–10 dias | + auth no proxy, BFF com tratamento de erro estruturado, CORS/rate limit, testes e2e |
| Versão "portal" | 3–5 semanas | + histórico, comparação, exportação CSV, i18n, acessibilidade, observabilidade, pipeline de deploy |

Não entram nessas estimativas: mudanças nas regras tributárias, certificação, assinatura digital e integração com sistemas do contribuinte.

### 6.3.6 Decisões em aberto

1. BFF chama o MCP (um contrato) ou as APIs diretamente (menos hop)? Recomendação: **MCP**.
2. PDF volta para o browser como `blob` do BFF, base64 ou URL assinada em Object Storage? Recomendação: **blob via BFF**, sem persistir em disco público.
3. A UI é pública ou atrás de Cloudflare Access? Recomendação: **privada por padrão** (ver 6.4).
4. Os inputs ficam no `localStorage`? Só se forem dados sintéticos; nunca XML com CNPJ/CPF real.

---

## 6.4 Posso publicar no meu servidor "sem compromisso"?

**Sim, desde que "sem compromisso" signifique "sem SLA e sem endosso" — não "sem controles".**

O que você pode abrir mão: disponibilidade garantida, suporte a usuários, atualização imediata quando o upstream muda (o workflow semanal `upstream-watch.yml` já avisa; você pode escolher quando aplicar).

O que você **não** pode abrir mão:

1. **HTTPS + autenticação.** O endpoint MCP roda em `0.0.0.0:8000` (`mcp/server.py:497-502`) e o Compose publica a `18000` (`compose/docker-compose.yml:56-57`) sem auth. O próprio README alerta: "não exponha a `18000` na internet" (`README.md:130-131`). Sem proxy, qualquer pessoa usa as 7 tools, inclusive para gerar PDFs com XML de terceiros.
2. **Rate limit e cotas.** Payloads de até 500 KB (JSON) e 5 MiB (XML), timeout de 120 s por PDF (`mcp/server.py:53-54,293-297`), sem limite de CPU/memória no `rtc-mcp` e no `rtc-danfse` (`compose/docker-compose.yml:36-47,49-66`). Geração de PDF é CPU-intensiva.
3. **Aviso visível.** Não oficial, dados simulados após 2025-12-31, sem validade tributária (`README.md:9-10`, `CREDITS.md:24-28`).
4. **Aviso de privacidade / LGPD.** Se um visitante enviar CPF/CNPJ reais, você passa a tratar dados pessoais. A regra adotada pelo projeto é pedir versão redigida (`docs/05-publicacao-e-contribuicao.md:101-104`) — deixe isso explícito na página de login/termos e **não persista XMLs**.

### Modo de baixo compromisso recomendado

- Servidor pequeno (2 vCPU / 4 GB), Compose com `127.0.0.1:` em todas as portas, Caddy (ou Traefik) publicando 80/443.
- **Cloudflare Access** (email OTP) ou OAuth2-proxy na frente: você decide quem entra, sem gerenciar usuários.
- `robots.txt` com `Disallow: /` e `noindex` — é uma demo, não um serviço público indexável.
- Swagger das APIs e actuator desabilitados/isolados na rede interna; CORS do Go restrito (`upstream/.../internal/controller/router.go:82-85`).
- PDFs entregues por `blob`/base64 e apagados após o download; sem volume compartilhado `0777` (hoje `docker/Dockerfile.mcp:14` usa `chmod 0777 /output`).
- Desligar telemetria OTLP (já é o default: `OTEL_SDK_DISABLED` desligado por padrão em `upstream/.../internal/telemetry/telemetry.go:80-101`).
- Etiqueta no repo/página: **"demonstração independente, sem SLA, não oficial"**.

### Caminho de produção "de verdade" (quando faz sentido)

Se a intenção virar serviço estável: **VPS + Compose + Caddy + imagens publicadas no GHCR pela CI**. A CI já faz o build e os smoke tests (`.github/workflows/ci.yml:26-41`); falta publicar as cinco imagens e fazer o servidor só dar `docker compose pull && up -d`. Deploy via Action SSH com pin por SHA, rollback trocando a tag. State é quase zero (SQLite read-only embutido na imagem + PDFs descartáveis), então não há backup de banco.

| Alternativa | Quando vale | Por que não agora |
|---|---|---|
| Cloudflare Tunnel + Access | Se você quer **zero portas abertas** | É um complemento barato da VPS; vale considerar junto |
| Fly.io / Cloud Run / Render | Managed HTTPS e scale-to-zero | Volume compartilhado e duas JVMs dificultam; exige PDF em base64 |
| Kubernetes / ECS | Multi-replica, autoscaling, muitos tenants | Sobreengenharia para 4 containers; ingress + PVC + segredos por nada |

---

## 6.5 Dados sensíveis, entradas e saídas

### 6.5.1 Contratos das 7 tools

Regras comuns: modelos Pydantic com `extra="allow"` (`mcp/server.py:66-67`), valores monetários como **string**, metadados `X-CALC-APP-VERSION` / `X-CALC-DB-VERSION`, aviso de dados simulados repassado no campo `aviso` (`:184-196`), erros estruturados preservados com `code`/`pointer`/`detail` (`:143-163`).

| Tool | Inputs principais | Output | Limites / efeito |
|---|---|---|---|
| `calcular_rtc_regime_geral_com_observabilidade` | `operacao{id, versao, dhFatoGerador, municipio, uf?, tpDoc?, itens[]}`; item com `numero`, `cst` (3), `cClassTrib` (6), `baseCalculo`, `quantidade`, `unidade`, `ncm` **ou** `nbs` | `resultado` com `estadoItem` por item, erros estruturados, metadados e aviso | JSON ≤ 500 KB; timeout 60 s; erro em um item não aborta o lote (`:202-216`) |
| `calcular_rtc_regime_geral` | Mesmo `operacao` | JSON oficial com `vBC`, `vCBS`, `vIBS` etc. + metadados/aviso | Validação estrita: qualquer erro aborta o lote (`:219-229`) |
| `calcular_simples_nacional` | `operacao{id, versao, data, tpDoc, CRT, regime, aliquotasEfetivas, itens[]}`; item com `cAtivSN`, `cClassTrib`, `baseCalculo`, `tribISSQN`, `tpRetISSQN`, `tpBM` | `oper`, `resolucaoAliquotas`, `objetos` com `estadoItem`/`motivoEstado`, `total` | NFS-e exige 1 item (`VSN-034`); alíquotas efetivas obrigatórias salvo `SOMENTE_RECEITA` (`VSN-039`); `fatorR` para atividade 09 (`VSN-040`) (`:232-245`) |
| `listar_atividades_simples_nacional` | `data` no formato `YYYY-MM-DD` (regex) | Array de atividades `{código, descrição}` | Não passa por `_resultado` — sem metadados/aviso (`:248-258`) |
| `gerar_danfse` | `xml`, `stc` ∈ {0,1,2}, `canhoto` (default `true`), `nome_arquivo`, `incluir_base64` (default `false`) | `arquivo`, `size_bytes`, `sha256`, `content_type`, `request_id`, `observacao`; `pdf_base64` **só** com `incluir_base64=true` | XML ≤ 5 MiB; timeout 120 s; valida `%PDF-`; nome sanitizado (`:269-320`) |
| `consultar_erro_rtc` | `codigo` `(REG|VSN)-\d{3}`, `origem` ∈ {`regime_geral`, `simples_nacional`} | Código, título, detalhe, `errors[]` | Catálogo REG-* e VSN-000…VSN-051 + VSN-999 (`:323-340`) |
| `status_rtc` | Nenhum | `{serviço: {http_status, corpo}}`; em falha só `type(exc).__name__` | 3 GETs em paralelo, timeout 5 s; sem input do usuário (`:343-360`) |

Resources: `rtc://regime-geral/exemplo`, `rtc://simples-nacional/exemplo`, `rtc://danfse/exemplo-xml`, `rtc://notas-importantes` (`:429-456`).

### 6.5.2 Mapa de dados sensíveis

| Dado | Onde entra | Onde aparece |
|---|---|---|
| **CNPJ / CPF** de emitente, tomador, intermediário, destinatário | Argumento `xml` de `gerar_danfse` (`:270-284`) | Modelos Go `Emitente.CNPJ/CPF`, `Tomador`, `Interm`, `Destinatario` (`upstream/.../internal/domain/models/models.go:64-134`) e no PDF final |
| **XML NFS-e completo** | Body `application/xml` do MCP → Go (`:292-297`) | Fica no container; **não é logado** pelo Go (`internal/controller/logging.go:16-17,103-105`) |
| **Nome, fantasia, fone, e-mail, logradouro, número, complemento, bairro, UF, CEP** | Mesmo XML (`models.go:64-134`) | Renderizados no DANFSe; fora dos logs Go |
| **Chave de acesso / `Id` da NFS-e** | `infNFSe/@Id` no XML | Impressa no PDF e usada para montar a URL do QR code `https://www.nfse.gov.br/ConsultaPublica/?tpc=1&chave=...` — **string no PDF, não chamada HTTP** (`internal/service/danfse_preparation.go:25-28,97-103`; `internal/renderer/renderer.go:109,316-317`) |
| **Valores monetários e alíquotas** | `baseCalculo`, `quantidade`, `aliquotasEfetivas`, `vServ` | `resultado` como strings; nunca convertidas para float (`:184-196`) |
| **Município/IBGE e UF** | `municipio` (regime), `cMun`/`CEP` (XML) | Resolução de localidade no DANFSe (`danfse_preparation.go:42-43,145-155`) |
| **Certificados / PFX / keystore** | — | **Não existem** no projeto. O DANFSe não assina XML; só converte XML → PDF (`docs/01-analise-dos-repositorios.md:215`) |
| **Tokens** | `GH_TOKEN` só na CI (`.github/workflows/upstream-watch.yml:37-41`); `OTEL_EXPORTER_OTLP_HEADERS` se telemetria ligada | Nenhum é enviado às calculadoras; o MCP não tem auth própria |

**Os exemplos são fictícios, e isso está documentado:** `docs/05-publicacao-e-contribuicao.md:101-102` diz textualmente que o XML de exemplo usa CNPJ fictício `12345678000195` e nome "Prestador". Os mesmos valores aparecem em `mcp/server.py:410-426`, `scripts/smoke-tests.sh:43` e `scripts/mcp-tests.sh:29` (`Id="NFS123"`, `xDescServ=Servico de Teste`, `cMun=3550308`, `CEP=01001000`). Os JSONs de teste usam `id="smoke-001"`, datas futuras e bases `200.00`/`10000.00`. Não há CPF em nenhum exemplo — o campo só existe no modelo Go para aceitar XML real do usuário.

> Nuance: `12345678000195` tem dígitos verificadores matematicamente válidos. A prova de que é fictício é a **rotulagem documental** e o padrão sequencial `12345678/0001-95`, não um DV inválido.

### 6.5.3 Logs e telemetria

- **MCP:** política explícita de não logar argumentos nem resultados (`mcp/server.py:15-16`); o módulo não importa `logging` e não chama `print`. `status_rtc` devolve só o nome da classe da exceção (`:352-353`).
- **Go:** logger estruturado, uma linha por request, request ID gerado pelo servidor, e proibição explícita de logar corpo XML, PDF, query string, identificadores fiscais e headers de auth (`internal/controller/logging.go:1-17,78-105`). Exceção: `log.Printf` com código IBGE em `internal/service/danfse_preparation.go:163-176` — localidade, não CPF/CNPJ, mas fora do logger central.
- **Java:** `INFO` nos profiles offline; logs DEBUG com ID da operação/ROC, não payload completo. **Ponto mais frágil:** handlers logam `ex.getMessage()` em 4xx/DEBUG e stacktrace em 5xx (`ApiExceptionHandler.java:47-58,86-94,136,154-160` no regime; equivalente no Simples `:58-69,129-144,159-168`), o que pode ecoar trechos do body.
- **OTLP (Go):** SDK desligado por padrão (`internal/telemetry/telemetry.go:80-101`). Quando ligado, exporta traces/metrics via HTTP/protobuf e usa allowlist de atributos — `http.request.method`, `http.route`, `http.response.status_code`, `url.scheme`, `network.protocol.version`, `error.type` — justamente para manter `url.path` (que pode conter chave de acesso), query, user-agent e IPs fora (`telemetry.go:219-243`).

### 6.5.4 Rede externa

A única chamada intencional para a internet é o comparador de versão das APIs Java:

```
https://piloto-cbs.tributos.gov.br/servico/calculadora-consumo/api/calculadora/dados-abertos/versao
```

É um **GET sem corpo** (`VersaoOfflineService.java:114-115` no regime e `:101-103` no Simples), configurado em `compose/docker-compose.yml:19,33` via `VERSAO_OFFLINE_URL` / `VERSAO_URL`. **Nenhum dado fiscal é enviado**; só se lê a versão pública. Timeouts 5 s/10 s e falha tolerada (até 3 tentativas na subida; `/versao/status` absorve `RestClientException`). A URL do QR code do DANFSe é apenas texto embutido no PDF, não request.

### 6.5.5 Disco e limites

- PDFs gravados em `/output` com `mkdir(parents=True, exist_ok=True)` + `write_bytes` (`:306-308`). Nome sanitizado por `Path(nome).name` + regex `[^A-Za-z0-9._-]` + extensão forçada `.pdf` (`:261-266`) — bloqueia path traversal.
- Escrita **não atômica** e sem subdiretório por request: dois chamadores com o mesmo nome se sobrescrevem. O SHA-256 no retorno permite detectar.
- `/output` é criado com `chmod 0777` (`docker/Dockerfile.mcp:14`) e montado de `../output` (`compose/docker-compose.yml:65-66`). Em servidor compartilhado, trocar por UID/GID dedicado e `0750`, com cota de disco.
- SQLite das APIs é **read-only** (`mode=ro`, `application-offline.yml:20-24` e `:29-33`) e copiado para dentro da imagem (`docker/Dockerfile.regime-regular:22`, `...simples-nacional:22`). `DB_DOWNLOAD_URL` deve continuar vazio em produção.
- Limites: JSON 500.000 bytes no MCP e 500 KB no Java; XML 5 MiB no MCP/default e teto duro 32 MiB no Go, com `DOCTYPE`/`ENTITY` rejeitados (`internal/service/xml_security.go:9-45`).
- As imagens Java **não definem `USER`** — rodam como root — enquanto o Go usa `USER rtc` (`docker/Dockerfile.danfse:22-29`).

---

## 6.6 Hardening mínimo antes de publicar

1. Publicar só `127.0.0.1:18000:8000` (e o mesmo para 18080/19101/18082/19103/18090) — hoje `ports: "18000:8000"` escuta em todas as interfaces (`compose/docker-compose.yml:14-19,29-34,43-47,56-57`).
2. Caddy/Traefik com HTTPS, autenticação (OAuth2-proxy/Cloudflare Access), allowlist e rate limit na frente do MCP.
3. Desabilitar Swagger e proteger actuator nas APIs; restringir CORS do Go (`internal/controller/router.go:82-104`).
4. `/output` com permissão `0750`, subdiretório por `request_id` e escrita atômica; limpeza periódica.
5. `USER` não-root nos Dockerfiles Java; `mem_limit`/`cpus` também em `rtc-mcp` e `rtc-danfse`.
6. Evitar `ex.getMessage()`/stacktrace em logs Java com dados do request; redigir mensagens.
7. Manter `OTEL_SDK_DISABLED` ligado (default) ou configurar collector com allowlist e segredo fora do repo.
8. Fechar o checklist pendente em `docs/05-publicacao-e-contribuicao.md:47-49` (Copyright completo, nenhum XML/PDF real, nenhum token versionado).
9. Manter o aviso de não-afiliação e dados simulados visível em **toda** superfície pública (Pages, UI, README, respostas).

---

## 6.7 Aspectos legais

- Camada de integração: **MIT**, `Copyright (c) 2026 Valdecir` (`LICENSE:1-28`), cobrindo Dockerfiles, Compose, servidor MCP, scripts e documentação.
- Upstream: **MIT © 2026 Receita Federal do Brasil**, nos três SHAs fixados (`CREDITS.md:7-17`); código não versionado aqui.
- Não afiliação e não endosso explícitos (`README.md:9-10`, `CREDITS.md:3-5`); as issues nos repos oficiais não pedem endosso (`docs/05-publicacao-e-contribuicao.md:79-81`).
- Resultados simulados para fatos após 2025-12-31 (`CREDITS.md:24-28`); o MCP repassa o header `x-warning-dados-simulados` no campo `aviso` (`mcp/server.py:189-195`). **Não substitui orientação tributária profissional.**
- Publicar em repo próprio é permitido pela MIT e recomendado; **PR externo não é aceito** nos repos oficiais — apenas Issues/Discussions (`docs/05-publicacao-e-contribuicao.md:5-17,59-82`).
- Não publicar logs/XML/PDF com dados reais; se um usuário enviar XML real, pedir versão redigida (`docs/05-publicacao-e-contribuicao.md:101-104`, `CONTRIBUTING.md:99`).

---

## 6.8 Conclusão e próximos passos

1. **Não há front-end para reaproveitar.** Qualquer UI será código novo, com as regras fiscais permanecendo nas APIs oficiais.
2. **Publicar é viável, mas comece privado.** Demo com Cloudflare Access + HTTPS + rate limit, aviso visível, sem persistir dados de contribuinte.
3. **O maior risco de dados é o `gerar_danfse`** (XML com CNPJ/CPF); as tools de cálculo recebem dados sintéticos por natureza.
4. **Antes de qualquer exposição**, aplicar os itens de 6.6 — especialmente trocar os binds `0.0.0.0`/portas públicas e o `chmod 0777`.
5. **Decisão tomada: não implementar.** Não há plano de trabalho para `deploy/`, proxy, GHCR, BFF ou front-end. As seções 6.3–6.6 permanecem como referência caso a decisão seja revisitada; o estado atual do projeto (Docker local + Pages) é o definitivo por ora.
