# `meta_search_geolocation` — plano de implementação (parte 1 do complemento Meta)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** uma tool de leitura que devolve as chaves de localização da Meta (cidade, região, CEP, país) para montar o targeting dos conjuntos.

**Architecture:** o executor Meta (`run_meta_graph_get`) passa a aceitar uma lista fechada de edges globais. A lista tem só `/search` com `type=adgeolocation` fixado no código, e o gate continua rodando sobre a conta informada. Um módulo de domínio monta a chamada e normaliza as linhas. A tool valida a entrada e devolve o envelope.

**Tech Stack:** Python 3.13, httpx, pytest (+ `httpx.MockTransport`), registro de tools por `register_tool`.

**Spec:** [`docs/superpowers/specs/2026-12-04-meta-complemento-do-oficial-design.md`](../specs/2026-12-04-meta-complemento-do-oficial-design.md)

## Global Constraints

- O gate é por conta: `ad_account_id` é obrigatório, e o gestor precisa ter a conta liberada.
- A leitura é auditada no sucesso (`audit_this_call=True`) e conta quota (BUC), como as outras leituras Meta.
- `null` quando a Meta não informa, nunca zero nem string vazia.
- O guard do F190 continua valendo para toda edge fora da lista fechada. A lista não aceita padrão, só pares exatos `(edge, type)`.
- O fixture `tests/unit/fixtures/schemas_das_tools.json` vai num repositório público: nenhum dado de cliente na description.
- Tudo em PT-BR (descrição, mensagens, commits). Verificação: `D:/v4-ads-mcp/.venv/Scripts/python.exe scripts/check_pre_push.py`, rodado mudo, com `$?` lido.

## Ruling do plano sobre o spec

O spec fala em "executor irmão para edges globais". O plano entrega isso como um **ramo do mesmo executor**, com a lista fechada `EDGES_GLOBAIS`. Copiar o executor duplicaria gate, audit, BUC e mapeamento de erro: duas fontes da mesma regra. Se a decisão estiver errada, o custo é extrair uma função depois, sem mudança de contrato.

## Review Focus

1. **Cidades de mesmo nome em estados diferentes** (Santa Rita existe na PB e em MG): cada linha precisa trazer `regiao` e `regiao_id`, sem deduplicar por nome.
2. **Acento no texto** ("João Pessoa"): `q` vai à Meta como veio, sem normalização.
3. **`key` numérica** (a Meta devolve string, mas pode vir número): sai sempre como string.
4. **`country_code` minúsculo** ("br"): é normalizado para maiúsculas. Código que não tenha 2 letras é recusado sem chamar a Graph.
5. **`location_types` vazio, repetido ou desconhecido:** o vazio e o desconhecido são recusados sem chamar a Graph. O repetido é deduplicado, mantendo a ordem.

---

### Task 1: lista fechada de edges globais no executor

**Files:**
- Modify: `src/meta_ads/reports.py` (o bloco F190, em torno das linhas 309–322)
- Test: `tests/unit/test_meta_transporte_httpx.py`

**Interfaces:**
- Produces: `EDGES_GLOBAIS: frozenset[tuple[str, str]] = frozenset({("/search", "adgeolocation")})` em `src/meta_ads/reports.py`. A regra fica: a edge passa se contiver a conta gateada (como hoje) **ou** se `(edge, str((params or {}).get("type")))` estiver em `EDGES_GLOBAIS`. Fora disso, o mesmo `ValueError` de hoje.

- [ ] **Step 1: escrever os testes que falham**, no padrão de `test_edge_divergente_do_ad_account_gateado_e_recusado` (mesmos patches de httpx, gate, pool e audit):
  - `test_edge_global_permitida_passa_e_vai_para_search`: `edge="/search"`, `params={"type": "adgeolocation", "q": "x"}`. Assert: sem exceção, e o handler viu uma URL que termina em `/search`.
  - `test_search_com_outro_type_e_recusado`: `params={"type": "adinterest"}`, `pytest.raises(ValueError, match="act_1")`.
  - `test_search_sem_type_e_recusado`: `params={}`, `pytest.raises(ValueError)`.
  - `test_edge_global_fora_da_lista_e_recusada`: `edge="/me/adaccounts"`, `params={"type": "adgeolocation"}`, `pytest.raises(ValueError)`.
  - `test_gate_continua_negando_na_edge_global`: `can_manager_access` → `False` e `edge="/search"`. Assert: `MetaAccessDeniedError`, e o handler **não** foi chamado.

- [ ] **Step 2: rodar e ver falhar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_transporte_httpx.py -q`
  Expected: `test_edge_global_permitida_passa_e_vai_para_search` FALHA com `ValueError`; as outras quatro passam (são o controle).

- [ ] **Step 3: implementar `EDGES_GLOBAIS` e o ramo no guard.** Comentário curto: por que a lista é fechada (F190) e por que o `type` faz parte da chave (`/search` com outro `type` lê coisas que nenhum gate cobre).

- [ ] **Step 4: rodar e ver passar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_transporte_httpx.py tests/unit/test_meta_reports_executor.py -q`
  Expected: todos passam, incluindo `test_edge_divergente_do_ad_account_gateado_e_recusado` e `test_colisao_de_substring_entre_contas_e_recusada`.

- [ ] **Step 5: sabotagem.** Troque temporariamente a condição para aceitar qualquer `/search`, sem olhar o `type`. `test_search_com_outro_type_e_recusado` precisa falhar. Desfaça a sabotagem editando o arquivo, nunca com `git checkout`.

- [ ] **Step 6: commit**
  `git add src/meta_ads/reports.py tests/unit/test_meta_transporte_httpx.py`
  `git commit -m "feat(meta_ads): lista fechada de edges globais no executor (adgeolocation)"`

### Task 2: domínio da busca de localização

**Files:**
- Create: `src/meta_ads/geolocalizacao.py`
- Test: `tests/unit/test_meta_geolocalizacao.py`

**Interfaces:**
- Consumes: `EDGES_GLOBAIS` (Task 1); `run_meta_graph_get` e `ContextoMeta` (`src.meta_ads.colecao`), como em `src/meta_ads/segmentacao.py`.
- Produces:
  - `TIPOS_DE_LOCAL: tuple[str, ...] = ("country", "region", "city", "zip")`
  - `OPERACAO = "meta_search_geolocation"`
  - `parse_local(linha: dict[str, Any]) -> dict[str, Any]`, com as chaves `key, nome, tipo, regiao, regiao_id, pais, codigo_pais, cidade_principal, suporta_regiao, suporta_cidade`. Mapeamento: `key`→`key` (str); `name`→`nome`; `type`→`tipo`; `region`→`regiao`; `region_id`→`regiao_id` (int ou None); `country_name`→`pais`; `country_code`→`codigo_pais`; `primary_city`→`cidade_principal`; `supports_region`/`supports_city` → bool ou None. Ausente ou vazio vira `None`.
  - `build_geo_call(*, q: str, tipos: list[str], country_code: str, limit: int) -> tuple[str, dict[str, Any]]`, que devolve `"/search"` e `{"type": "adgeolocation", "q": q, "location_types": json.dumps(tipos), "country_code": country_code, "limit": min(limit + 1, 100)}`.
  - `async buscar_geolocalizacao(ctx: ContextoMeta, ad_account_id: str, *, q: str, tipos: list[str], country_code: str, limit: int) -> tuple[list[dict[str, Any]], bool | None]`. Chama `run_meta_graph_get` com `max_pages=1`, `audit_this_call=True`, `operation_name=OPERACAO` e `params_summary={"ad_account_id": ..., "q": q, "tipos": tipos, "country_code": country_code}`. `truncated` segue `buscar_segmentacao`: `True` só com evidência (linhas >= limit ou `paging.next`); caso contrário `None`.

- [ ] **Step 1: escrever os testes que falham**, no estilo de `tests/unit/test_meta_segmentacao.py` (`patch.object(geolocalizacao, "run_meta_graph_get", AsyncMock(...))`):
  - `test_parse_local_cidade_completa`: `{"key": "2558470", "name": "João Pessoa", "type": "city", "region": "Paraíba", "region_id": 457, "country_code": "BR", "country_name": "Brasil", "supports_region": True, "supports_city": True}` → `regiao == "Paraíba"`, `regiao_id == 457`, `cidade_principal is None`.
  - `test_parse_local_key_numerica_vira_string`: `key=2558470` (int) → `"2558470"`.
  - `test_parse_local_ausente_vira_none`: `{"key": "BR", "name": "Brasil", "type": "country"}` → `regiao`, `regiao_id`, `pais`, `suporta_cidade` e `cidade_principal` todos `None`.
  - `test_parse_local_cep_traz_cidade_principal`: `type="zip"` com `primary_city="João Pessoa"`.
  - `test_build_geo_call_edge_e_params`: `q="João Pessoa"`, `tipos=["city"]`, `country_code="BR"`, `limit=25` → edge `"/search"`, `params["type"] == "adgeolocation"`, `params["q"] == "João Pessoa"` (acento intacto), `json.loads(params["location_types"]) == ["city"]`, `params["limit"] == 26`.
  - `test_busca_cidades_homonimas_ficam_separadas`: duas linhas "Santa Rita" com `region` "Paraíba" e "Minas Gerais" → 2 resultados, regiões diferentes.
  - `test_busca_audita_e_usa_operacao`: kwargs da chamada com `audit_this_call is True`, `operation_name == "meta_search_geolocation"`, `edge == "/search"`, `ad_account_id == "act_1"`.
  - `test_busca_truncated_so_com_evidencia`: 3 linhas com `limit=3` → `True`; 2 linhas com `limit=3` e sem `paging.next` → `None`; `paging.next` presente → `True`.

- [ ] **Step 2: rodar e ver falhar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_geolocalizacao.py -q`
  Expected: falha na coleta, com `ModuleNotFoundError: src.meta_ads.geolocalizacao`.

- [ ] **Step 3: implementar `src/meta_ads/geolocalizacao.py`** com as assinaturas acima. Docstring do módulo: a edge é global; o gate roda sobre a conta graças a `EDGES_GLOBAIS`. A forma da resposta vem da documentação da Meta e só foi medida nesta conta depois do token (sonda 1 do spec).

- [ ] **Step 4: rodar e ver passar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_geolocalizacao.py -q`
  Expected: PASS.

- [ ] **Step 5: commit**
  `git add src/meta_ads/geolocalizacao.py tests/unit/test_meta_geolocalizacao.py`
  `git commit -m "feat(meta_ads): busca de localizacao (adgeolocation) com gate por conta"`

### Task 3: a tool `meta_search_geolocation`

**Files:**
- Create: `src/mcp/tools/meta_search_geolocation.py`
- Modify: `tests/unit/test_tools_schemas.py` (lista de `test_registry_e_a_lista_escrita`); `tests/unit/test_leitura_audita_no_sucesso.py` (`COMO_CADA_TOOL_AUDITA`); `tests/unit/fixtures/schemas_das_tools.json` (regravado)
- Test: `tests/unit/test_meta_geolocalizacao.py` (seção da tool)

**Interfaces:**
- Consumes: `buscar_geolocalizacao`, `TIPOS_DE_LOCAL` e `OPERACAO` (Task 2); `PROPRIEDADE_AD_ACCOUNT_ID`, `erro_de_entrada` e `meta_erro` (`src.mcp.tools._meta_common`); `register_tool(..., bucket="defer")`.
- Produces: a tool `meta_search_geolocation(args) -> dict`. No sucesso devolve `{"status": "success", "ad_account_id", "q", "location_types", "country_code", "results", "total_returned", "truncated"}`, mais `truncated_hint` (se `True`) ou `truncated_motivo` (se `None`), como `meta_search_targeting`.

- [ ] **Step 1: escrever os testes que falham** (com `pytestmark = pytest.mark.usefixtures("ctx_mcp")`):
  - `test_tool_sucesso_forma_do_envelope`: `{"ad_account_id": "act_1", "q": "Cabedelo"}` → `location_types == ["city"]`, `country_code == "BR"`, `results[0]["key"]` presente.
  - `test_tool_country_code_minusculo_normaliza`: `"br"` → a chamada recebe `"BR"`.
  - `test_tool_country_code_invalido_erra_sem_chamar_a_graph`: `"BRA"` e `"1"` → `status == "error"` e mock não chamado.
  - `test_tool_tipos_vazio_ou_desconhecido_erra`: `[]` e `["bairro"]` → erro, mock não chamado.
  - `test_tool_tipos_repetidos_sao_deduplicados_na_ordem`: `["city", "region", "city"]` → `["city", "region"]`.
  - `test_tool_q_curto_erra`: `" a "` → erro.
  - `test_tool_erro_da_graph_vira_envelope`: `MetaAdsFriendlyError` no mock → `status == "error"`.
  - `test_tool_schema`: `required == ["ad_account_id", "q"]`, `additionalProperties is False`, `location_types.items.enum == list(TIPOS_DE_LOCAL)`.

- [ ] **Step 2: rodar e ver falhar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_geolocalizacao.py -q`
  Expected: a seção da tool falha com `ImportError`.

- [ ] **Step 3: implementar a tool.**
  - **Schema:** `ad_account_id`; `q` (`minLength` 2); `location_types` (array, `items.enum` = `TIPOS_DE_LOCAL`, `default` `["city"]`); `country_code` (string, `pattern` `^[A-Za-z]{2}$`, default `BR`); `limit` (1–100, default 25).
  - **Description** começa por `[DEFER]` e diz:
    - para que serve: a `key` vai no targeting do conjunto (`geo_locations.cities[].key`);
    - que a busca é por texto e que nomes iguais em estados diferentes vêm separados (confira `regiao`);
    - o contrato de `null` e de `truncated`;
    - "Somente leitura".
    - Sem nomes de cliente nem de cidades da MDO.

- [ ] **Step 4: registrar nos guards.**
  - Acrescentar `"meta_search_geolocation"` à lista de `test_registry_e_a_lista_escrita`.
  - Acrescentar `"meta_search_geolocation": "delega:meta_ads/geolocalizacao.py:buscar_geolocalizacao"` a `COMO_CADA_TOOL_AUDITA`.
  - Regravar o snapshot: `V4_REGRAVAR_SCHEMAS=1 D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_schemas_snapshot.py -q`. Confira no diff que **só** a tool nova entrou.

- [ ] **Step 5: rodar e ver passar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_geolocalizacao.py tests/unit/test_tools_schemas.py tests/unit/test_leitura_audita_no_sucesso.py tests/unit/test_schemas_snapshot.py tests/unit/test_paginas_publicas_sem_v4.py -q`
  Expected: PASS.

- [ ] **Step 6: gate completo, mudo, com `$?`**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe scripts/check_pre_push.py > <scratchpad>/gate.log 2>&1; echo rc=$?`
  Expected: `rc=0`, "All pre-push checks passed".

- [ ] **Step 7: commit**
  `git add src/mcp/tools/meta_search_geolocation.py tests/unit/test_meta_geolocalizacao.py tests/unit/test_tools_schemas.py tests/unit/test_leitura_audita_no_sucesso.py tests/unit/fixtures/schemas_das_tools.json`
  `git commit -m "feat(meta_ads): tool meta_search_geolocation"`

## Depois do plano (fora das tasks; cada passo com aval nominal do Wellington)

- **Push, PR e merge.** O deploy sai com a tool, que até haver token responde o erro de token já conhecido.
- **Prova de pronto** (definição de pronto, "tool de leitura"): depois do token, numa **sessão nova**, a sonda 1 do spec. `q="João Pessoa"`, `["city"]`, `BR` na conta JP deve devolver a chave da cidade na Paraíba. O controle é `/search` com outro `type`, recusado pelo guard (teste unitário) e não chamado em produção.
- Entregar à sessão "Anúncios Meta" as chaves de João Pessoa, Bayeux, Santa Rita e Cabedelo, todas da PB.
