"""meta_get_ad_rules: dominio (`meta_ads.regras`) e a tool.

A forma das linhas vem da documentacao da Meta (`/{act}/adrules_library`);
a medicao nesta conta fica para a sonda 3 do spec, depois do token.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from src.meta_ads import regras

pytestmark = pytest.mark.usefixtures("ctx_mcp")

_CONTA = "act_1"

_REGRA: dict[str, Any] = {
    "id": "120",
    "name": "Pausa CPA alto",
    "status": "ENABLED",
    "evaluation_spec": {
        "evaluation_type": "SCHEDULE",
        "filters": [{"field": "spent", "operator": "GREATER_THAN", "value": 5000}],
    },
    "execution_spec": {"execution_type": "PAUSE"},
    "schedule_spec": {"schedule_type": "DAILY"},
    "created_time": "2026-11-01T10:00:00-0300",
    "updated_time": "2026-11-02T10:00:00-0300",
}


def _graph(resposta: Any) -> tuple[AsyncMock, Any]:
    g = AsyncMock(side_effect=resposta if isinstance(resposta, list) else [resposta])
    return g, patch.object(regras, "run_meta_graph_get", g)


def _ctx() -> Any:
    from src.mcp.context import get_current

    return get_current()


# ---------- dominio ----------


def test_parse_regra_completa() -> None:
    r = regras.parse_regra(_REGRA)
    assert r == {
        "id": "120",
        "nome": "Pausa CPA alto",
        "status": "ENABLED",
        "avaliacao": _REGRA["evaluation_spec"],
        "execucao": _REGRA["execution_spec"],
        "agenda": _REGRA["schedule_spec"],
        "criada_em": "2026-11-01T10:00:00-0300",
        "atualizada_em": "2026-11-02T10:00:00-0300",
    }
    assert r["avaliacao"] is _REGRA["evaluation_spec"]


def test_parse_regra_id_numerico_vira_string() -> None:
    assert regras.parse_regra({**_REGRA, "id": 120})["id"] == "120"


def test_parse_regra_ausente_vira_none() -> None:
    r = regras.parse_regra({"id": "1", "name": "x", "status": "DISABLED", "schedule_spec": {}})
    for campo in ("agenda", "avaliacao", "execucao", "criada_em", "atualizada_em"):
        assert r[campo] is None, campo


def test_parse_regra_texto_vazio_vira_none() -> None:
    assert regras.parse_regra({**_REGRA, "name": ""})["nome"] is None


def test_spec_volta_intacto_sem_converter_dinheiro() -> None:
    assert regras.parse_regra(_REGRA)["avaliacao"]["filters"][0]["value"] == 5000


def test_build_rules_call_edge_e_params() -> None:
    edge, params = regras.build_rules_call(_CONTA, limit=25)
    assert edge == "/act_1/adrules_library"
    assert params["fields"].split(",") == [
        "id",
        "name",
        "status",
        "evaluation_spec",
        "execution_spec",
        "schedule_spec",
        "created_time",
        "updated_time",
    ]
    assert params["limit"] == 26
    assert regras.build_rules_call(_CONTA, limit=500)[1]["limit"] == 100


@pytest.mark.asyncio
async def test_lista_audita_e_usa_operacao() -> None:
    g, p = _graph({"data": [_REGRA]})
    with p:
        await regras.listar_regras(_ctx(), _CONTA, status=None, limit=25)
    kw = g.call_args.kwargs
    assert kw["audit_this_call"] is True
    assert kw["operation_name"] == "meta_get_ad_rules"
    assert kw["edge"] == "/act_1/adrules_library"
    assert kw["ad_account_id"] == _CONTA
    assert kw["params_summary"] == {"ad_account_id": _CONTA, "status": None}


@pytest.mark.asyncio
async def test_lista_vazia_nao_e_erro() -> None:
    g, p = _graph({"data": []})
    with p:
        r = await regras.listar_regras(_ctx(), _CONTA, status=None, limit=25)
    assert r == ([], False)


@pytest.mark.asyncio
async def test_filtro_de_status_corta_depois_de_filtrar() -> None:
    linhas = [
        {**_REGRA, "id": "1", "status": "DISABLED"},
        {**_REGRA, "id": "2"},
        {**_REGRA, "id": "3"},
    ]

    async def rodar(limit: int) -> tuple[list[dict[str, Any]], bool]:
        g, p = _graph({"data": linhas})
        with p:
            return await regras.listar_regras(_ctx(), _CONTA, status="ENABLED", limit=limit)

    r, t = await rodar(1)
    assert [x["id"] for x in r] == ["2"] and t is True
    r, t = await rodar(2)
    assert [x["id"] for x in r] == ["2", "3"] and t is False


@pytest.mark.asyncio
async def test_paging_next_marca_truncated_com_filtro() -> None:
    g, p = _graph({"data": [_REGRA], "paging": {"next": "u"}})
    with p:
        r, t = await regras.listar_regras(_ctx(), _CONTA, status="ENABLED", limit=10)
    assert len(r) == 1 and t is True


@pytest.mark.asyncio
async def test_filtro_le_alem_do_limit_com_orcamento_real_de_pagina() -> None:
    """Achado da revisao final: com `status`, a leitura nao pode parar em `limit + 1` cruas.

    O mock respeita o orcamento da Graph: devolve so `params["limit"] * max_pages` linhas
    e `paging.next` quando sobram. 35 DISABLED na frente, 5 ENABLED no fim.
    """
    todas = [{**_REGRA, "id": str(i), "status": "DISABLED"} for i in range(35)] + [
        {**_REGRA, "id": f"e{i}"} for i in range(5)
    ]

    async def graph(**kw: Any) -> dict[str, Any]:
        orcamento = int(kw["params"]["limit"]) * int(kw["max_pages"])
        resp: dict[str, Any] = {"data": todas[:orcamento]}
        if len(todas) > orcamento:
            resp["paging"] = {"next": "u"}
        return resp

    with patch.object(regras, "run_meta_graph_get", AsyncMock(side_effect=graph)):
        r, t = await regras.listar_regras(_ctx(), _CONTA, status="ENABLED", limit=10)
    assert [x["id"] for x in r] == [f"e{i}" for i in range(5)]
    assert t is False


# ---------- tool ----------

from src.mcp.tools import meta_get_ad_rules as tool  # noqa: E402
from src.meta_ads.errors import MetaAdsFriendlyError  # noqa: E402


@pytest.mark.asyncio
async def test_tool_sucesso_forma_do_envelope() -> None:
    g, p = _graph({"data": [_REGRA]})
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA})
    assert r["status"] == "success"
    assert r["ad_account_id"] == _CONTA
    assert r["status_filtro"] is None
    assert r["rules"][0]["id"] == "120"
    assert r["total_returned"] == 1
    assert r["truncated"] is False
    assert "truncated_hint" not in r


@pytest.mark.asyncio
async def test_tool_status_filtra() -> None:
    g, p = _graph({"data": [_REGRA]})
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA, "status": "DISABLED"})
    assert r["rules"] == []
    assert r["status_filtro"] == "DISABLED"


@pytest.mark.asyncio
@pytest.mark.parametrize("st", ["DELETED", "ativo", "enabled"])
async def test_tool_status_invalido_erra_sem_chamar_a_graph(st: str) -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA, "status": st})
    assert r["status"] == "error"
    g.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("limit", [0, 501])
async def test_tool_limit_fora_da_faixa_erra(limit: int) -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA, "limit": limit})
    assert r["status"] == "error"
    g.assert_not_awaited()


@pytest.mark.asyncio
async def test_tool_truncated_traz_hint() -> None:
    g, p = _graph({"data": [_REGRA, {**_REGRA, "id": "121"}]})
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA, "limit": 1})
    assert r["truncated"] is True
    assert r["truncated_hint"]


@pytest.mark.asyncio
async def test_tool_erro_da_graph_vira_envelope() -> None:
    g, p = _graph([MetaAdsFriendlyError("falhou", retryable=False)])
    with p:
        r = await tool.meta_get_ad_rules({"ad_account_id": _CONTA})
    assert r == {"status": "error", "error_message": "falhou"}


def test_tool_schema() -> None:
    s = tool._SCHEMA
    assert s["required"] == ["ad_account_id"]
    assert s["additionalProperties"] is False
    assert s["properties"]["status"]["enum"] == list(regras.STATUS_DE_REGRA)
    lim = s["properties"]["limit"]
    assert (lim["minimum"], lim["maximum"], lim["default"]) == (1, 500, 100)
