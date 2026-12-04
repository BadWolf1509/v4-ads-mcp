# Estado atual — Fluxo Certo Ads (repositório `v4-ads-mcp`)

> **Volátil por natureza** — o `CLAUDE.md` mantém um resumo de poucas linhas e aponta para cá.
> **Ao terminar uma sessão, atualize ESTE arquivo** e mantenha-o curto (teto prático: ~10 KB).
> **Trabalho que fechou sai daqui:** o defeito vai para o catálogo, a narrativa para o handoff ou o
> `_archive/`, e aqui fica uma linha. O recorte de 11 a 24/11 (projeto antigo) está em
> [`_archive/estado-atual-2026-11-11-a-11-24.md`](../_archive/estado-atual-2026-11-11-a-11-24.md).

> **Última sessão:** [`session-2026-12-04-handoff.md`](session-2026-12-04-handoff.md) — 04/12: Meta passa a
> complementar o MCP oficial; `meta_search_geolocation` em produção (#294), à espera do token.
>
> Antes: [`session-2026-11-30-handoff.md`](session-2026-11-30-handoff.md) — 26–30/11: resync conferido
> e conversões offline da MDO (n8n → Data Manager) tiradas do projeto antigo e do MCC da V4.
>
> Antes: [`session-2026-11-24-25-handoff.md`](session-2026-11-24-25-handoff.md) — 24–25/11:
> desligamento da V4, **migração para o projeto `fluxo-certo-ads`** (#283, #284), rebrand para
> **Fluxo Certo Ads**, Google Ads API no nível **Básico**. Na parte 2, ainda em 25/11:
> - backup corrigido (#286);
> - alertas recriados e versionados (#288);
> - resync com escopo de um cliente (#289), com inventário só da MDO e resync ligado.

## Direção (desde 24/11)

- **O Wellington saiu da V4 Lima Soares & Co.** O projeto segue com ele, atendendo **um único cliente**:
  Mestre da Obra João Pessoa + Cabedelo (Google `7862230676`, Meta `act_27798855556414269`, BM
  `3771852976434166`). Não há mais clientes nem gestores da V4 como usuários.
- **Produto renomeado para "Fluxo Certo Ads"** (nome num global Jinja, `src/web/templating.py`). O
  repositório, os service accounts, os jobs e a chave de protocolo `com.v4company/bucket` mantêm o nome
  `v4-ads-mcp` de propósito (contrato com clientes MCP e com o `deploy.yml`).
- **Acesso:** a tabela `managers` é a única allowlist — sem trava de domínio desde #283.
- **Meta (decisão de 04/12):** o BM `619664032237208` ("V4 Lima Soares & Co") é do Wellington; a Meta
  volta com o system user e o token que já usava. Ela **complementa o MCP oficial** da Meta e não
  repete o que ele faz ([desenho](../superpowers/specs/2026-12-04-meta-complemento-do-oficial-design.md)).
  Até o token subir, segue desligada (secrets com `" "`, que o `Settings` lê como vazio).
- O "teste de 30 dias até 02/12" e a Fase 2B (soak de gestores) perderam o objeto com a saída dos
  gestores; ficam no arquivo.

## Produção — medido em 25/11

| | |
|---|---|
| Projeto GCP | **`fluxo-certo-ads`** (número `505452482961`), sem organização, owner e faturamento do Gmail |
| URL | **`https://v4-ads-mcp-505452482961.southamerica-east1.run.app`** — a única cadastrada no OAuth; o endereço alternativo `v4-ads-mcp-nbuw3bjhpq-rj.a.run.app` também responde, mas o login falha por ele |
| Revisão | `v4-ads-mcp-00005-fbz`, 100% (#294, run `47404363538`, commit `4588174`) |
| Saúde | `/health?deep=1` ok (`db: ok`, 84 tools, medido em 04/12); `/mcp` sem token → 401 |
| Google Ads API | nível **Básico** (15.000 ops/dia) no projeto; medido com `plan_keyword_ideas` real |
| Login-customer-id | **`7862230676`** (a própria MDO, acesso direto do Gmail) — **provisório**, sem MCC próprio |
| Admin | `wellington.ribeiro.eng@gmail.com` (`bootstrap-admin`, audit `cli_bootstrap_admin`) |
| OAuth | cliente web do projeto novo; marca **não verificada**; publicação em Produção pedida ao Wellington (em Teste, o token expira em 7 dias) — **não conferido** |
| Agendamentos | **os dois ligados**: `v4-ads-mcp-backup-weekly` (25/11, backup manual provado: 13 tabelas, audit 12853) e `v4-ads-mcp-resync-daily` (25/11, depois de uma rodada sem aplicar com exit 0: audits 12931–12935). Primeira rodada agendada aplicando, em 26/11 às 06:00 BRT (`v4-ads-mcp-resync-rz4c4`, audits 12936–12940): sucesso, 1 conta Google, nada adicionado, removido ou com `bumped`, Meta `{desligada: true}` e `conexoes_a_revogar=0` |
| Escopo | **1 conta Google** (`7862230676`) e **1 Meta** (`act_27798855556414269`) ativas; 23 + 25 descomissionadas em 25/11 (`cli_decommission`, 48 linhas `*_access_cleanup`); 1 grant vivo por plataforma e 1 conexão OAuth viva, todos do Gmail |
| Meta | **desligada explícita**: var `META_HABILITADA=false` (a etapa grava `meta_reconcile` `{desligada: true}` e não derruba o job); os 3 secrets Meta com `" "`; `vars.META_BUSINESS_ID` ausente (medido em 04/12). A conta da Cabedelo nunca entrou no cadastro |
| Alertas | canal do Gmail + uptime + 2 métricas + **5 policies** (IDs no `infra-setup.md`), versionados em `scripts/infra/monitoramento_defs/`; e-mail do job falho forçado **chegou** (confirmado pelo Wellington em 25/11) |
| Conversões offline | fora deste repo: n8n `LW6C5uJNEytDfp07` (Casador, versão `ca23ac9a`) → Data Manager API, login `7862230676`. Acesso provado com `validateOnly` em 30/11; **importação e upload agendado não medidos** ([handoff](session-2026-11-30-handoff.md)) |
| Banco | o mesmo Supabase (Session Pooler `:5432`), 11 migrations, `audit_log` íntegro |
| Catálogo | até **F215** (~6.400 linhas, 631 KB); 14 candidatos sem catalogar: 10 no handoff de 24–25/11, 2 no de 30/11 e 2 no de 04/12 |

**Projeto antigo `v4-ads-mcp` (`299432068772`):** dentro da organização `v4company.com`, faturamento
**desligado em 24/11 às 21:30 BRT** pela própria conta `@v4company.com` (log de auditoria), serviço 503.
Os backups de `gs://v4-ads-mcp-backups` e o Secret Manager de lá ficaram inacessíveis.

## Decision gates abertos

Nenhum. Os quatro de 25/11 fecharam no mesmo dia:

1. **Reconciliação com login-customer-id de conta:** o inventário passou a ser só a MDO, por
   descomissionamento explícito (#289, `admin descomissionar`), em vez de subir o teto de segurança.
   Uma conta que voltar ao alcance é reativada pelo resync, e os grants voltam pelo botão de restaurar
   churn do painel. O resync roda com as três travas ligadas.
2. **Backup:** corrigido (#286) e ligado.
3. **Grants do Gmail:** só a MDO, nos dois lados.
4. **Gestores `@v4company`:** os 6 inativos. As 5 conexões OAuth vivas foram revogadas
   (`cli_revoke_inactive_connections`). Desde #289:
   - desativar no painel revoga também as conexões;
   - a convergência diária revoga as que sobrarem;
   - o fallback de credencial do job ignora gestor desativado.

## Próximo trabalho (em ordem)

1. **Conversões offline:** conferir a `loc-22737` na ação `7628619509` (a partir de 02/12) e a primeira
   linha nova que o Casador gravar.
2. **Meta** (ordem no [handoff de 04/12](session-2026-12-04-handoff.md)):
   1. Pré-requisitos do Wellington.
   2. Resync sem aplicar e, só então, `META_HABILITADA=true`.
   3. Sonda 1 da busca de localização.
   4. Planos das partes 2 a 4: regras, WhatsApp da Página e remoção das 11 leituras duplicadas.
3. **Domínio próprio** na frente do Cloud Run (F67) — pré-requisito da verificação de marca do OAuth
   com redirect em domínio autorizado; o Básico já saiu sem ele.
4. Pendências menores da migração: M1/M5/M6 do bootstrap; logo definitivo no lugar da marca "FC";
   revisar privacidade e termos (rascunho; a verificação de marca usa as páginas da Vercel em
   `www.fluxocerto.dev.br`).

## Pendências que dependem do Wellington

- Publicar o OAuth em Produção e entrar de novo (token emitido em Teste expira em 7 dias). Se estiver em
  Teste, a credencial Data Manager do n8n, conectada em 30/11, **cai por volta de 07/12**.
- n8n: ver se `MO-TEMP-OCI-validateOnly-login` e `MO-Casador-DataManager-TEST` estão inativos; se a
  credencial `Google Ads MDO JP` usa o cliente `299432068772`; e se a instância Evolution `Wellington
  Ribeiro V4`, por onde saem os alertas, continua sua.
- Search Console: verificar `fluxocerto.dev.br` com o Gmail (TXT no Registro.br) — a verificação de
  marca recusou por isso em 25/11.
- **Meta:**
  - limpar a parceria do BM `619664032237208`: tirar os ex-clientes e incluir a Cabedelo;
  - subir o token do system user e os 3 secrets;
  - aval para `vars.META_BUSINESS_ID`;
  - dizer se o app `1522411803012799` é o desse system user.
- MCC próprio; pedir à V4 que desvincule a MDO do MCC `6436352492` **depois** de o acesso próprio
  valer (o Google já vale, direto).
- O que fazer com o projeto antigo `v4-ads-mcp` (parado) e com o app Meta "V4 MDO Stories"
  (`4419481288293195`).
- Assinatura do Google AI Pro do Gmail (plano da Jio, terminou em 24/11) — fora do projeto.

## Findings abertos

| ID | o que é |
|---|---|
| **F180** | em parte, provavelmente para sempre — o Google aceita operação impossível em vez de errar: leia `efeito` e `changed_count` |
| **F185** | `recommendation_subscription`: 4 de 11 opacos — limitação da API |
| **F187** | resumo no topo × detalhe embaixo — 4 instâncias |
| **F214** | log `conversion_upload_executed` diz `success` num upload 100% recusado quando o audit não pega conexão |
| **F186** | smoke autenticado do `/mcp` desarmado no pipeline (`SMOKE_MCP_BEARER`) |
| — | candidatos a finding desta sessão (só o Wellington cataloga, `/findings-add`): ver os handoffs de [24–25/11](session-2026-11-24-25-handoff.md) , de [30/11](session-2026-11-30-handoff.md) e de [04/12](session-2026-12-04-handoff.md) |

O defeito de cada finding está no [catálogo](findings-catalog.md). 🔑 A lição que atravessa todos:
**existia a regra e não existia o mecanismo**.
