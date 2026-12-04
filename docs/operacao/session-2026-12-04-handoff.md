# Sessão 04/12/2026 — handoff: Meta como complemento do MCP oficial (parte 1 em produção)

> Anterior: [`session-2026-11-30-handoff.md`](session-2026-11-30-handoff.md).

## Decisões do Wellington (04/12)

1. **O BM `619664032237208` ("V4 Lima Soares & Co") é dele.** A Meta volta com o system user e o
   token que o MCP já usava, não com um portfólio novo. Ainda não confirmado: se o app `1522411803012799`
   é o mesmo desse system user.
2. **O escopo de um cliente se mantém limpando a parceria do BM**, e não por código.
   - **Por quê:** ligar o token reativa toda conta da parceria. O `upsert_many` grava `is_active = true`, e o
     cadastro tem 36 contas inativas, muitas de clientes que saíram.
   - **Antes de ligar:** tirar essas contas do BM e incluir a Cabedelo.
3. **A Meta do Fluxo Certo Ads complementa o MCP oficial** (`mcp.facebook.com/ads`) e não repete o que
   ele já faz. Desenho aprovado nesta sessão (menu + frase "aprovo o desenho Meta"):
   [`2026-12-04-meta-complemento-do-oficial-design.md`](../superpowers/specs/2026-12-04-meta-complemento-do-oficial-design.md).
   - **criar:**
     - `meta_search_geolocation` (feita);
     - `meta_get_ad_rules` (só leitura);
     - `meta_get_page_whatsapp`.
   - **manter:** saldo, busca de interesses, estimativa de entrega, lista de contas.
   - **descontinuar 11** leituras, cada uma depois de conferir no oficial o par equivalente.

O pedido nasceu na sessão "Anúncios Meta", que monta as campanhas da JP e da Cabedelo pelo MCP oficial.
O aval repassado por ela foi confirmado aqui, em menu, antes de qualquer código.

## Entregue

- **#294** — `meta_search_geolocation` (`GET /search?type=adgeolocation`): chaves de cidade, região, CEP e país.
  - **Executor:** lista fechada `EDGES_GLOBAIS = {("/search", "adgeolocation")}` como única exceção ao guard F190. O gate por conta roda antes do HTTP, provado com sabotagem.
  - **Revisão final** por revisor novo: 0 críticos; 1 importante corrigido, e 2 menores promovidos a importante e corrigidos.
  - **Produção:** revisão `v4-ads-mcp-00005-fbz`, `/health?deep=1` ok com **84 tools**.
- **Plano da parte 1:** [`2026-12-04-meta-search-geolocation.md`](../superpowers/plans/2026-12-04-meta-search-geolocation.md).

## Medido nesta sessão

- **Meta pelo nosso MCP:** listar contas funciona (é cadastro local, só a JP); toda leitura pela Graph para em "Token do system user Meta não configurado".
- **Configuração Meta:** os 3 secrets Meta existem com o valor vazio `" "`, e `vars.META_BUSINESS_ID` não existe.
- **Conta da Cabedelo** (BM WJX Locações) nunca entrou no cadastro: com token, o gate negaria acesso a ela.
- **Conector oficial da Meta (Facebook do Wellington):** enxerga 27 contas, inclusive de ex-clientes da V4.
  - A remoção desses acessos é com quem administra cada BM.

## Não medido

- A resposta real de `adgeolocation` nesta conta (sonda 1 do spec, depois do token).
- O campo que traz o WhatsApp da Página (sonda 2). Se nenhuma fonte provar, `meta_get_page_whatsapp` não entra.
- Escopos exatos do token além de `ads_read`.

## Menores adiados (#294)

- Acento sem teste na camada da tool (só no domínio).
- O teste de cidades homônimas não confere `regiao_id`.
- Nenhum teste impede uma regressão para aceitar qualquer edge que comece com `/search`.
- `str(type)` faz coerção; `isinstance` seria mais explícito.
- Com `maxItems=4`, uma lista com repetidos acima de 4 é recusada, em vez de deduplicada.

## Candidatos a finding (só o Wellington cataloga)

Numeração continua a dos handoffs anteriores.

- **13. O httpx normaliza `..` no caminho.** `/act_1/../search` passa no guard F190 (a conta aparece no texto) e a requisição sai para `/search` com qualquer `type`. Hoje não é explorável, porque toda edge é montada no código. Família: guard mais estreito que a invariante.
- **14. Teste de "não chamou" que compara uma lista vazia consigo mesma.** A atribuição dentro de `pytest.raises` nunca acontece. Pego pelo revisor e corrigido antes do merge. Família: asserção adjacente.

## Próxima sessão

1. **Pré-requisitos do Wellington,** cada passo com aval nominal:
   1. Limpar a parceria do BM e incluir a Cabedelo.
   2. Subir o token e os 3 secrets (`meta-system-user-token`, `meta-app-id`, `meta-app-secret`), sem colar no chat.
   3. Criar `vars.META_BUSINESS_ID=619664032237208`.
2. **Resync sem aplicar,** para medir o plano. Só então `META_HABILITADA=true` e deploy.
3. **Cabedelo:** cadastrar e liberar no painel.
4. **Provar a busca,** numa sessão nova: sonda 1 com "João Pessoa" na JP. Entregar as chaves de João Pessoa, Bayeux, Santa Rita e Cabedelo à sessão "Anúncios Meta".
5. **Planos das partes 2 a 4,** nesta ordem: `meta_get_ad_rules`; `meta_get_page_whatsapp`, depois da sonda 2; remoção das 11, depois da sonda 4.
6. **Pendências de 30/11,** no [`estado-atual.md`](estado-atual.md). OAuth em Produção antes de ~07/12, ou a credencial Data Manager do n8n cai.
