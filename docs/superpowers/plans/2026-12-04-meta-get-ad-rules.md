# `meta_get_ad_rules` — plano de implementação (parte 2 do complemento Meta)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** uma tool de leitura que lista as regras automatizadas de uma conta Meta (`/{act}/adrules_library`), com condição, ação e agenda como a Meta devolve.

**Architecture:** um módulo de domínio no molde de `src/meta_ads/paginas.py` e `historico.py`: monta a chamada, lê a coleção por `ler_colecao` (gate, audit e BUC já vêm do executor) e normaliza as linhas. O filtro de status roda no cliente, antes do corte. A tool valida a entrada e devolve o envelope no molde de `meta_get_entities`.

**Tech Stack:** Python 3.13, pytest com `AsyncMock`, registro de tools por `register_tool`.

**Spec:** [`docs/superpowers/specs/2026-12-04-meta-complemento-do-oficial-design.md`](../specs/2026-12-04-meta-complemento-do-oficial-design.md), seção `meta_get_ad_rules`.

## Global Constraints

- O gate é por conta: `ad_account_id` é obrigatório, e o gestor precisa ter a conta liberada. A edge `/{act}/adrules_library` contém a conta, então o guard do F190 vale sem exceção nova.
- A leitura é auditada no sucesso (`audit_this_call=True`, via `ler_colecao`) e conta quota (BUC).
- `null` quando a Meta não informa, nunca zero, string vazia nem `{}` inventado.
- **Valores monetários nos filtros não são convertidos:** a unidade varia por campo, e converter seria afirmar o que não foi medido (spec).
- Os specs (`evaluation_spec`, `execution_spec`, `schedule_spec`) voltam como a Meta devolve.
- O fixture `tests/unit/fixtures/schemas_das_tools.json` vai num repositório público: nenhum dado de cliente na description.
- Tudo em PT-BR (descrição, mensagens, commits). Verificação: `D:/v4-ads-mcp/.venv/Scripts/python.exe scripts/check_pre_push.py`, rodado mudo, com `$?` lido.
- Só leitura. Criar ou editar regra fica fora (spec: desenho próprio).

## Rulings do plano sobre o spec

1. **Filtro de status no cliente, não por `filtering` na Graph.** Não se mediu se `adrules_library` aceita `filtering`, e há precedente de edge que não aceita (`adcreatives`, sonda de 31/10). Filtrar no cliente antes de cortar segue `historico.py`. `paging.next` sobrando marca `truncated: true` mesmo abaixo do limite, porque pode haver regra do status pedido ainda não lida. **Custo se errado:** lê mais páginas do que precisaria, sem resposta errada.
2. **Sem `exigir_brl`.** A tool não converte dinheiro, então não depende da moeda da conta. **Custo se errado:** nenhum na resposta. Quem lê os valores dos filtros precisa conferir a unidade, e a description diz isso.
3. **`bucket="defer"`**, como `meta_search_geolocation`: é uma leitura rara, que não precisa ocupar o catálogo fixo.
4. **Campos pedidos:** `id,name,status,evaluation_spec,execution_spec,schedule_spec,created_time,updated_time`, os do spec. Campo novo só entra depois de medido (sonda 3).

## Review Focus

1. **Conta sem regras** (o caso mais comum): `rules: []`, `total_returned: 0` e `truncated: false`, sem erro. Teste: `test_lista_vazia_nao_e_erro`.
2. **Filtro de status com regras de outros status na mesma página:** o filtro age antes do corte, e `paging.next` marca `truncated` mesmo com menos linhas que o limite. Testes: `test_filtro_de_status_corta_depois_de_filtrar` e `test_paging_next_marca_truncated_com_filtro`.
3. **Valor monetário no filtro** (por exemplo `{"field": "spent", "operator": "GREATER_THAN", "value": 5000}`): sai idêntico, sem divisão por 100. Teste: `test_spec_volta_intacto_sem_converter_dinheiro`.
4. **Status fora da lista** (`"DELETED"`, `"ativo"`): recusado sem chamar a Graph. Teste: `test_tool_status_invalido_erra_sem_chamar_a_graph`.
5. **Spec ausente ou vazio** (regra sem `schedule_spec`): vira `None`, não `{}`. Teste: `test_parse_regra_ausente_vira_none`.

---

### Task 1: domínio das regras

**Files:**
- Create: `src/meta_ads/regras.py`
- Test: `tests/unit/test_meta_regras.py`

**Interfaces:**
- Consumes: `ler_colecao` e `ContextoMeta` (`src.meta_ads.colecao`); `run_meta_graph_get` (`src.meta_ads.reports`), importado no módulo para os testes o patcharem, como em `paginas.py`.
- Produces:
  - `OPERACAO = "meta_get_ad_rules"`
  - `STATUS_DE_REGRA: tuple[str, ...] = ("ENABLED", "DISABLED", "HAS_ISSUES")`
  - `_CAMPOS = "id,name,status,evaluation_spec,execution_spec,schedule_spec,created_time,updated_time"`
  - `parse_regra(linha: dict[str, Any]) -> dict[str, Any]`, com as chaves `id, nome, status, avaliacao, execucao, agenda, criada_em, atualizada_em`. `id` sai como str. Texto ausente ou `""` vira `None`. Spec ausente, `None` ou `{}` vira `None`; spec presente passa **o mesmo objeto**, sem cópia transformada.
  - `build_rules_call(ad_account_id: str, *, limit: int) -> tuple[str, dict[str, Any]]` → `f"/{ad_account_id}/adrules_library"` e `{"fields": _CAMPOS, "limit": min(limit + 1, 100)}`.
  - `async listar_regras(ctx: ContextoMeta, ad_account_id: str, *, status: str | None, limit: int) -> tuple[list[dict[str, Any]], bool]`. Lê por `ler_colecao(..., leitor=run_meta_graph_get, operacao=OPERACAO, params_summary={"ad_account_id": ..., "status": status})`, filtra por `linha.get("status") == status` quando há status e só então corta. `truncated = len(filtradas) > limit or sobrou_next`.

- [ ] **Step 1: escrever os testes que falham**, no estilo de `tests/unit/test_meta_geolocalizacao.py` (`patch.object(regras, "run_meta_graph_get", AsyncMock(...))`, `pytestmark = pytest.mark.usefixtures("ctx_mcp")`). Use uma regra-modelo `_REGRA` com `id "120"`, `name "Pausa CPA alto"`, `status "ENABLED"`, `evaluation_spec {"evaluation_type": "SCHEDULE", "filters": [{"field": "spent", "operator": "GREATER_THAN", "value": 5000}]}`, `execution_spec {"execution_type": "PAUSE"}`, `schedule_spec {"schedule_type": "DAILY"}`, `created_time` e `updated_time` ISO.
  - `test_parse_regra_completa`: as 8 chaves com os valores mapeados; `avaliacao is _REGRA["evaluation_spec"]`.
  - `test_parse_regra_id_numerico_vira_string`: `id=120` → `"120"`.
  - `test_parse_regra_ausente_vira_none`: `{"id": "1", "name": "x", "status": "DISABLED", "schedule_spec": {}}` → `agenda`, `avaliacao`, `execucao`, `criada_em` e `atualizada_em` todos `None`.
  - `test_spec_volta_intacto_sem_converter_dinheiro`: `parse_regra(_REGRA)["avaliacao"]["filters"][0]["value"] == 5000`.
  - `test_build_rules_call_edge_e_params`: `("act_1", limit=25)` → edge `"/act_1/adrules_library"`, `params["fields"]` com os 8 campos, `params["limit"] == 26`; e com `limit=500`, `params["limit"] == 100`.
  - `test_lista_audita_e_usa_operacao`: kwargs do mock com `audit_this_call is True`, `operation_name == "meta_get_ad_rules"`, `edge == "/act_1/adrules_library"` e `params_summary == {"ad_account_id": "act_1", "status": None}`.
  - `test_lista_vazia_nao_e_erro`: `{"data": []}` → `([], False)`.
  - `test_filtro_de_status_corta_depois_de_filtrar`: 3 linhas (`DISABLED`, `ENABLED`, `ENABLED`), `status="ENABLED"`, `limit=1` → 1 regra `ENABLED` e `truncated is True`. Com `limit=2` → 2 regras e `truncated is False`.
  - `test_paging_next_marca_truncated_com_filtro`: 1 linha `ENABLED`, `paging.next` presente, `status="ENABLED"`, `limit=10` → `truncated is True`.

- [ ] **Step 2: rodar e ver falhar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_regras.py -q`
  Expected: falha na coleta com `ModuleNotFoundError: src.meta_ads.regras`.

- [ ] **Step 3: implementar `src/meta_ads/regras.py`** com as assinaturas acima. A docstring do módulo diz três coisas: a forma vem da documentação da Meta e só é medida depois do token (sonda 3 do spec); o filtro roda no cliente (ruling 1); dinheiro não é convertido.

- [ ] **Step 4: rodar e ver passar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_regras.py -q`
  Expected: PASS.

- [ ] **Step 5: sabotagem.** Troque temporariamente a ordem para cortar antes de filtrar. `test_filtro_de_status_corta_depois_de_filtrar` precisa falhar. Desfaça a sabotagem editando o arquivo, nunca com `git checkout`.

- [ ] **Step 6: commit**
  `git add src/meta_ads/regras.py tests/unit/test_meta_regras.py`
  `git commit -m "feat(meta_ads): leitura das regras automatizadas (adrules_library)"`

### Task 2: a tool `meta_get_ad_rules`

**Files:**
- Create: `src/mcp/tools/meta_get_ad_rules.py`
- Modify: `tests/unit/test_tools_schemas.py` (lista de `test_registry_e_a_lista_escrita`); `tests/unit/test_leitura_audita_no_sucesso.py` (`COMO_CADA_TOOL_AUDITA`); `tests/unit/fixtures/schemas_das_tools.json` (regravado)
- Test: `tests/unit/test_meta_regras.py` (seção da tool)

**Interfaces:**
- Consumes: `listar_regras`, `STATUS_DE_REGRA` e `OPERACAO` (Task 1); `PROPRIEDADE_AD_ACCOUNT_ID`, `erro_de_entrada` e `meta_erro` (`src.mcp.tools._meta_common`); `MetaAccessDeniedError` e `MetaAdsFriendlyError`; `register_tool(..., bucket="defer")`.
- Produces: a tool `meta_get_ad_rules(args) -> dict`. No sucesso devolve `{"status": "success", "ad_account_id", "status_filtro", "rules", "total_returned", "truncated"}` e `truncated_hint` quando `truncated` for true. O filtro sai como `status_filtro` porque `status` já é a chave do envelope.

- [ ] **Step 1: escrever os testes que falham:**
  - `test_tool_sucesso_forma_do_envelope`: `{"ad_account_id": "act_1"}` com `_REGRA` → `status == "success"`, `status_filtro is None`, `rules[0]["id"] == "120"`, `total_returned == 1`, `truncated is False` e sem `truncated_hint`.
  - `test_tool_status_filtra`: `status="DISABLED"` com `_REGRA` (`ENABLED`) → `rules == []` e `status_filtro == "DISABLED"`.
  - `test_tool_status_invalido_erra_sem_chamar_a_graph`, parametrizado com `"DELETED"`, `"ativo"` e `"enabled"` → `status == "error"` e `assert_not_awaited()`.
  - `test_tool_limit_fora_da_faixa_erra`: `0` e `501` → erro, mock não chamado.
  - `test_tool_truncated_traz_hint`: 2 linhas com `limit=1` → `truncated is True` e `truncated_hint` presente.
  - `test_tool_erro_da_graph_vira_envelope`: `MetaAdsFriendlyError("falhou", retryable=False)` → `{"status": "error", "error_message": "falhou"}`.
  - `test_tool_schema`: `required == ["ad_account_id"]`, `additionalProperties is False`, `properties["status"]["enum"] == list(STATUS_DE_REGRA)` e `limit` de 1 a 500 com padrão 100.

- [ ] **Step 2: rodar e ver falhar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_regras.py -q`
  Expected: a seção da tool falha com `ImportError`.

- [ ] **Step 3: implementar a tool.** Valide na própria tool o `status` contra `STATUS_DE_REGRA` e o `limit` de 1 a 500; o schema sozinho não basta, porque o cliente pode não validar.
  - **A description começa por `[DEFER]` e diz:**
    - O que é: regras automatizadas da conta, só leitura. A mesma chamada traz condição, ação e agenda.
    - Os specs vêm como a Meta devolve. Valores monetários nos filtros **não** são convertidos, porque a unidade varia por campo e não foi medida; confira antes de comparar com BRL.
    - O filtro `status` roda depois da leitura. `truncated: true` = pode haver mais regras, inclusive do status pedido; aumente o `limit`.
    - Conta sem regras devolve `rules: []`, e `null` quando a Meta não informa.
  - Sem nomes de cliente.

- [ ] **Step 4: registrar nos guards.**
  - Acrescentar `"meta_get_ad_rules"` à lista de `test_registry_e_a_lista_escrita`.
  - Acrescentar `"meta_get_ad_rules": "delega:meta_ads/colecao.py:ler_colecao"` a `COMO_CADA_TOOL_AUDITA`.
  - Regravar o snapshot com `V4_REGRAVAR_SCHEMAS=1 D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_schemas_snapshot.py -q`. Confira no diff que **só** a tool nova entrou.

- [ ] **Step 5: rodar e ver passar**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe -m pytest tests/unit/test_meta_regras.py tests/unit/test_tools_schemas.py tests/unit/test_leitura_audita_no_sucesso.py tests/unit/test_schemas_snapshot.py tests/unit/test_paginas_publicas_sem_v4.py -q`
  Expected: PASS.

- [ ] **Step 6: gate completo, mudo, com `$?`**
  Run: `D:/v4-ads-mcp/.venv/Scripts/python.exe scripts/check_pre_push.py > <scratchpad>/gate.log 2>&1 && git add ... && git commit ...`. O hook bloqueia `;` entre o gate e o commit.
  Expected: o gate passa e o commit sai.

- [ ] **Step 7: commit**
  `git add src/mcp/tools/meta_get_ad_rules.py tests/unit/test_meta_regras.py tests/unit/test_tools_schemas.py tests/unit/test_leitura_audita_no_sucesso.py tests/unit/fixtures/schemas_das_tools.json`
  `git commit -m "feat(meta_ads): tool meta_get_ad_rules"`

## Depois do plano (fora das tasks; cada passo com aval nominal do Wellington)

- **Push, PR e merge.** A tool sai no deploy e, até haver token, responde com o erro de token já conhecido.
- **Prova de pronto** (definição de pronto, "tool de leitura"): depois do token, numa **sessão nova**, rodar a sonda 3 do spec na JP.
  - Ler `adrules_library`. Zero regras é resposta legítima.
  - **Controle:** `fields=nome_bogus` precisa ser recusado pela Meta. Se for aceito em silêncio, a edge ignora campo desconhecido, e então um campo errado em `_CAMPOS` viraria `null` sem erro. Registre isso.
  - Se a JP tiver regra com filtro de dinheiro, registre a unidade medida. Só então a description pode deixar de dizer "não medida".
