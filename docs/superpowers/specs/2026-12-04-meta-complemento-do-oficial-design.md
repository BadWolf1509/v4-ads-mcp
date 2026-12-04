# Meta como complemento do MCP oficial — design (04/12/2026, aguardando aprovação)

## Por quê

Em 04/12 a sessão de anúncios montou as campanhas da MDO JP e da Cabedelo pelo MCP oficial da Meta
(`mcp.facebook.com/ads`) e travou em três pontos que ele não cobre:

- **Chave de cidade:** os conjuntos ficaram com raio provisório de 1 km.
- **Número de WhatsApp por trás do botão:** não há como confirmar a qual número o anúncio leva.
- **Saldo da conta pré-paga.**

O oficial já cria e edita campanhas, faz upload e lê métricas, entidades, criativos, prévias e o
histórico. As nossas leituras Meta repetem a maior parte disso.

**Decisão do Wellington, 04/12:** a Meta do Fluxo Certo Ads passa a cobrir só o que o oficial não cobre.
Ele confirmou nesta sessão: as 3 tools novas, as 4 mantidas e as 11 descontinuadas, aceitando o que se
perde (seção "O que se perde").

## Escopo

| Tool | Ação | Edge Graph | Escopo do token (a medir) |
|---|---|---|---|
| `meta_search_geolocation` | **criar** | `GET /search?type=adgeolocation` | `ads_read` |
| `meta_get_page_whatsapp` | **criar** | `GET /{act}/promote_pages` com campo de WhatsApp (ver "Sondas") | `pages_show_list`, `pages_read_engagement` |
| `meta_get_ad_rules` | **criar** (só leitura) | `GET /{act}/adrules_library` | `ads_read` |
| `meta_get_account_balance` | manter | `GET /{act}` | `ads_read` |
| `meta_search_targeting` | manter | `GET /{act}/targetingsearch` | `ads_read` |
| `meta_get_delivery_estimate` | manter | `GET /{act}/delivery_estimate` | `ads_read` |
| `meta_list_my_ad_accounts` | manter | nenhuma (cadastro local) | — |

**Descontinuar**, conferindo cada par no oficial antes de remover:

| Tool nossa | Substituto no oficial |
|---|---|
| `meta_get_account_overview` | `ads_get_ad_entities` |
| `meta_get_campaign_performance` | `ads_get_ad_entities` |
| `meta_get_ad_set_performance` | `ads_get_ad_entities` |
| `meta_get_ad_performance` | `ads_get_ad_entities` |
| `meta_get_performance_breakdown` | `ads_get_ad_entities` (breakdowns) |
| `meta_get_budget_pacing` | `ads_get_ad_entities` (`budget_remaining`) |
| `meta_get_entities` | `ads_get_ad_entities` |
| `meta_get_creatives` | `ads_get_creatives` |
| `meta_get_ad_preview` | `ads_get_ad_preview` |
| `meta_get_change_history` | `ads_account_get_activity_logs` |
| `meta_get_pages` | `ads_get_ad_account_pages` / `ads_get_pages_for_business` |

**Fora deste desenho:** criar regra automatizada (mutação com dry-run e token de confirmação) fica num
desenho próprio, depois de a leitura das regras estar em produção.

## Desenho das tools novas

As três seguem o contrato das leituras Meta de hoje:
- **gate por conta** (`ad_account_id` obrigatório; o gestor precisa ter a conta liberada);
- **audit** da leitura;
- contagem de quota (BUC);
- `null` quando a Meta não informa, nunca zero.

### `meta_search_geolocation`
- **Entrada:**
  - `ad_account_id` (para o gate);
  - `q` (mínimo 2 caracteres);
  - `location_types`: subconjunto de `country`, `region`, `city`, `zip`; padrão `["city"]`;
  - `country_code`: padrão `BR`;
  - `limit`: padrão 25, máximo 100.
- **Saída:** por item, `key`, `nome`, `tipo`, `regiao`, `regiao_id`, `pais`, `codigo_pais`, `cidade_principal` (só em CEP), `suporta_regiao` e `suporta_cidade`.
- **A edge não é da conta.** O executor de hoje (`run_meta_graph_get`) exige que a edge contenha a conta gateada (guard do F190). Decisão: um executor irmão para **edges globais** de uma lista fechada, que só aceita `/search` com `type=adgeolocation` fixado pelo código. O gate continua rodando sobre a conta informada, e o audit grava a conta e a busca. Alternativa recusada: afrouxar o guard do F190 por padrão de string, que reabriria a classe de defeito que ele fechou.

### `meta_get_page_whatsapp`
- **Entrada:** `ad_account_id`.
- **Saída:** por Página promovível da conta, `page_id`, `nome`, `whatsapp` e `fonte`.
  - `whatsapp` vem `null` quando a Meta não informa.
  - `fonte` diz de qual campo o número saiu.
- **Fonte:** a edge da conta `promote_pages`. Assim a Página só aparece se a conta gateada puder promovê-la, sem leitura direta de Página sem dono. Qual campo traz o número depende da sonda 2.

### `meta_get_ad_rules`
- **Entrada:** `ad_account_id`, e `status` opcional (`ENABLED`, `DISABLED`, `HAS_ISSUES`).
- **Saída:** por regra, `id`, `nome`, `status`, `avaliacao` (`evaluation_spec`), `execucao` (`execution_spec`), `agenda` (`schedule_spec`), `criada_em` e `atualizada_em`.
  - Os specs voltam como a Meta devolve.
  - Valores monetários nos filtros **não** são convertidos: a unidade varia por campo, e converter seria afirmar o que não foi medido.

## Sondas (antes do código, com controle)

O token ainda não existe; as sondas rodam assim que ele subir, na conta JP.

1. **Geo:** buscar `q="João Pessoa"` com `["city"]` e `BR`. O controle é `type=adgeolocation_bogus`, que precisa ser recusado. Registrar a forma exata da chamada ao lado do resultado.
2. **WhatsApp na Página:** pedir em `promote_pages` o campo `whatsapp_number` (candidato a medir). Se a Meta recusar o campo ou devolver vazio para a JP (o número esperado está com o Wellington), testar as alternativas:
   - `promoted_object.whatsapp_phone_number` dos conjuntos;
   - `object_story_spec.whats_app_business_phone_number` dos criativos.
   A tool sai com a fonte que a sonda provar. Se nenhuma provar, a tool não entra.
3. **Regras:** ler `adrules_library` da JP. Zero regras é resposta legítima, então o controle positivo é o campo inválido `fields=nome_bogus`, que precisa ser recusado.
4. **Equivalência das 11:** para cada par da tabela de descontinuar, uma chamada no oficial que devolva o que a nossa devolvia na JP (por exemplo, `messaging_conversations_started` por anúncio). Par sem equivalente medido não é removido; volta ao Wellington.

## O que se perde ao descontinuar (aceito pelo Wellington)

- Trilha das leituras de desempenho no `audit_log`.
- `null` em vez de zero quando a Meta não informa.
- Comparação com o período anterior (overview e pacing) e valores já em BRL.
- Gate por gestor nessas leituras: pesa pouco com um único usuário.

## Remoção

- Remover o arquivo da tool e o registro dela.
- Remover módulos que ficarem sem leitor, só depois de procurar todos os leitores. `src/janelas.py` e `src/meta_ads/alcance.py` ainda importam partes de `meta_ads`.
- Ajustar os testes que fixam a lista de tools (`tests/unit/test_tools_schemas.py`) e os testes das tools removidas.
- O catálogo muda no handshake. Tool removida só some para sessão nova (F140), e o mesmo vale para as novas.

## Pré-requisitos (do Wellington, cada passo de produção com aval)

1. Limpar a parceria do BM `619664032237208` (ele confirmou que é dele): tirar as contas dos clientes que saíram e incluir a conta Meta da Cabedelo.
2. Token do system user desse BM com os escopos da tabela, nos 3 secrets do `fluxo-certo-ads` (`meta-system-user-token`, `meta-app-id`, `meta-app-secret`).
3. `vars.META_BUSINESS_ID=619664032237208`. Depois, resync **sem aplicar** para medir o plano, e só então `META_HABILITADA=true`.
4. Cadastrar e liberar a Cabedelo no painel.

As tools novas podem ser escritas e testadas antes do token, com respostas gravadas. As sondas 1–4 ficam para depois do token, antes do deploy.

## Riscos

- **Campo de WhatsApp sem garantia:** se nenhuma fonte provar o número, a tool não entra.
- **Escopos de Página:** o token pode não alcançar `promote_pages` com o campo novo. Isso é medido na sonda 2.
- **Ordem de deploy:** remover as 11 antes de o oficial ter sido conferido par a par deixa um buraco de leitura. A remoção é a última parte.

## Ordem de entrega

1. `meta_search_geolocation` (destrava os conjuntos).
2. `meta_get_ad_rules`.
3. `meta_get_page_whatsapp`, depois da sonda 2.
4. Remoção das 11, depois da sonda 4.

Cada parte em PR próprio, com gate e full sweep. Merge e deploy de cada uma com aval nominal.
