# 5. Publicação e contribuição de volta aos repos oficiais

## 5.1 Respondendo diretamente às perguntas

**"Criar um repo no meu GitHub e disponibilizar de forma aberta?"** — **Sim, essa é a melhor opção.**

**"Enviar sugestão ou PR no repo original?"** — **Sugestão/Issue/Discussion: sim. Pull Request: não.**

Os três `CONTRIBUTING.md` dizem, literalmente:

> **Pull Requests externos não são aceitos diretamente.** Contribuições externas devem ser encaminhadas exclusivamente pelos canais oficiais (Issues e Discussions).
> "Eventuais Pull Requests abertos por usuários externos serão encerrados sem mesclagem."

Abrir um PR seria trabalho perdido e fechado. As três licenças são **MIT**
(Copyright © 2026 Receita Federal do Brasil), então publicar uma camada de
integração separada é permitido, **desde que a atribuição e o aviso de licença
sejam mantidos** — já preparados em [`CREDITS.md`](../CREDITS.md) e [`LICENSE`](../LICENSE).

## 5.2 Como publicar

Este projeto foi publicado em
[github.com/valdecircarvalho/calculadora-rtc](https://github.com/valdecircarvalho/calculadora-rtc)
— nome que deixa claro que **não é o repo oficial**.

Comandos utilizados para a publicação (para referência):

```bash
cd calculadora-rtc

git init -b main
git add .
git status --short          # confirme que upstream/ e output/ NÃO aparecem
git commit -m "Docker e MCP para as calculadoras RTC da Receita Federal"
gh repo create valdecircarvalho/calculadora-rtc --public --source=. --remote=origin --push \
  --description "Docker e MCP para as calculadoras de tributos da Receita Federal..."
```

O `upstream/` e o `output/` ficaram de fora (`.gitignore`); apenas os 21 arquivos
da camada de integração foram versionados.

Checklist antes do `git add`:

- [x] `.gitignore` cobre `upstream/` (código clonado) e `output/` (PDFs gerados).
- [x] `CREDITS.md` lista os 3 repos oficiais, commits e licenças MIT.
- [x] `LICENSE` própria para o código de integração.
- [x] README diz explicitamente que o projeto **não é oficial/afiliado**.
- [ ] Ajustar o `Copyright` da `LICENSE` para seu nome completo, se desejar.
- [ ] Nenhum XML/PDF com CNPJ, CPF ou dado real de contribuinte no repo.
- [ ] Nenhum token/credencial (o `.env` já está ignorado).

> **Não versione `upstream/`.** Os 3 repos são baixados por `scripts/fetch-upstream.sh`
> em commits fixados. Isso mantém seu repo pequeno, evita duplicar código de
> terceiros e deixa claro o que é seu vs. o que é da RFB.

Se quiser que o projeto tenha releases versionadas, crie uma tag por versão do
banco (`V0074`) — por exemplo `v0.1.0-db-v0074` — para deixar explícita a
dependência do DB.

## 5.3 Como interagir com os repos oficiais

Todos os três têm **Issues e Discussions habilitados**. Use Issues para assuntos
concretos e Discussions para propostas maiores.

### `calculadora-rtc-simples-nacional` — não abra issue nova

Já existem duas issues que cobrem exatamente o nosso trabalho:

- [#13 — "Aplicação Dockerizada"](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/13) (aberta, sem comentários): alguém pedindo imagem Docker.
- [#5 — README aponta para `flyway/` que não existe](https://github.com/ReceitaFederal/calculadora-rtc-simples-nacional/issues/5) (aberta).

Modelo de comentário para a #13:

> Boa noite! Também tive essa necessidade (rodar no macOS sem JDK 25) e
> implementei uma camada de integração independente que dockeriza as três
> calculadoras e expõe uma tool MCP: `https://github.com/valdecircarvalho/calculadora-rtc`.
>
> A solução para o `simples-nacional` gera o SQLite uma vez a partir do
> `flyway/` do `calculadora-rtc-regime-regular` (imagem `rtc-db:local`) e copia
> o `.db` em modo somente leitura para a imagem da aplicação — isso também
> resolve a issue #5. Commits fixados: regime `0d4b073`, simples `a926d5a`,
> danfse `8d79e6b`. Validado com o golden `cAtivSN=07`, base `10000.00`,
> 2027-03-15 ⇒ `vCBSSN=222.00`, `vIBSSN=3.00`.
>
> Como o CONTRIBUTING não aceita PRs externos, deixo aqui como referência
> caso queiram incorporar internamente. Posso detalhar qualquer ponto.

### `calculadora-rtc-regime-regular` — sugestão de Dockerfile/DB

Não encontrei issue de Docker aberta nesse repo (há issues #14/#15 sobre
versão do banco, que são outro assunto). Sugestão de Issue:

**Título:** `Sugestão: Dockerfile oficial e documentação do banco para o perfil offline`

**Corpo:**

> Ao dockerizar a calculadora para uso local, o ponto que exigiu descoberta foi
> o banco SQLite: ele não é versionado e precisa ser gerado com
> `./mvnw flyway:migrate -Dflyway.configFiles=./flyway/flyway-pro.conf` antes do
> `package`; em runtime a URL usa `mode=ro` e o caminho é relativo à raiz.
>
> Sugiro publicar um Dockerfile oficial (ou documentar o procedimento no README)
> para evitar que cada integrador reinvente esse passo.
>
> Implementação de referência (não oficial): `https://github.com/valdecircarvalho/calculadora-rtc`. Build multi-stage com
> `eclipse-temurin:25-jdk` → `25-jre`, DB gerado em estágio separado, healthcheck
> em `9101/health`. Validado em `0d4b073`: 74 migrações até `V0074`,
> golden `vBC=200.00` / `vCBS=1.80`.

### `calculadora-rtc-gerador-danfse` — bug concreto no Dockerfile

Aqui há uma sugestão pequena e objetiva, com patch: o Dockerfile oficial fixa
`GOARCH=amd64`, o que impede build nativo em Apple Silicon (bobina emulação).

**Título:** `Dockerfile: permitir build multi-arch (GOARCH fixo em amd64)`

**Corpo:**

> O Dockerfile atual usa `CGO_ENABLED=0 GOOS=linux GOARCH=amd64`, o que impede
> build nativo em hosts arm64 (ex.: Mac Apple Silicon) sem emulação.
>
> Sugestão:
>
> ```dockerfile
> ARG TARGETOS=linux
> ARG TARGETARCH=amd64
> RUN CGO_ENABLED=0 GOOS=${TARGETOS} GOARCH=${TARGETARCH} \
>     go build -trimpath -ldflags="-s -w" -o danfse-service ./cmd/danfse
> ```
>
> Também útil: `USER` não-root e `HEALTHCHECK` em `/health/live`. Versão
> analisada: `8d79e6b`. Exemplo completo em `https://github.com/valdecircarvalho/calculadora-rtc`.

## 5.4 Se, no futuro, os PRs forem aceitos

Mesmo nesse cenário, **não envie um PR único juntando os três projetos**.
O correto seria três PRs pequenos e independentes, um em cada repo:

| Repo | PR mínimo aceitável |
|---|---|
| regime-regular | `Dockerfile` + 1 seção no README (geração do DB) |
| simples-nacional | `Dockerfile` + corrigir README (issue #5) |
| gerador-danfse | patch multi-arch + `USER`/`HEALTHCHECK` no Dockerfile existente |

O servidor MCP e o Compose **continuam no seu repo**, pois são integração entre
os três — não pertencem a nenhum deles individualmente.

## 5.5 Cuidados ao divulgar

- Não use nomes como "Calculadora RTC oficial", "da Receita Federal" no título do repo.
- Deixe visível o aviso de dados simulados (o MCP já faz isso via campo `aviso`).
- Não publique logs, XMLs ou PDFs com dados reais — o XML de exemplo do repos
  usa CNPJ fictício (`12345678000195`) eNome "Prestador".
- Se receber issue de usuário com XML real, peça versão redigida (o CONTRIBUTING
  do DANFSe pede explicitamente isso).
