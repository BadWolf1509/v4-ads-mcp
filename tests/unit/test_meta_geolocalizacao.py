"""meta_search_geolocation: dominio (`meta_ads.geolocalizacao`) e a tool.

A forma das linhas vem da documentacao da Meta (`/search?type=adgeolocation`);
a medicao nesta conta fica para a sonda 1 do spec, depois do token.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from src.meta_ads import geolocalizacao

pytestmark = pytest.mark.usefixtures("ctx_mcp")

_CONTA = "act_1"

_JOAO_PESSOA = {
    "key": "2558470",
    "name": "João Pessoa",
    "type": "city",
    "region": "Paraíba",
    "region_id": 457,
    "country_code": "BR",
    "country_name": "Brasil",
    "supports_region": True,
    "supports_city": True,
}


def _graph(resposta: Any) -> tuple[AsyncMock, Any]:
    g = AsyncMock(side_effect=resposta if isinstance(resposta, list) else [resposta])
    return g, patch.object(geolocalizacao, "run_meta_graph_get", g)


def _ctx() -> Any:
    from src.mcp.context import get_current

    return get_current()


# ---------- dominio ----------


def test_parse_local_cidade_completa() -> None:
    r = geolocalizacao.parse_local(_JOAO_PESSOA)
    assert r == {
        "key": "2558470",
        "nome": "João Pessoa",
        "tipo": "city",
        "regiao": "Paraíba",
        "regiao_id": 457,
        "pais": "Brasil",
        "codigo_pais": "BR",
        "cidade_principal": None,
        "suporta_regiao": True,
        "suporta_cidade": True,
    }


def test_parse_local_key_numerica_vira_string() -> None:
    assert geolocalizacao.parse_local({**_JOAO_PESSOA, "key": 2558470})["key"] == "2558470"


def test_parse_local_ausente_vira_none() -> None:
    r = geolocalizacao.parse_local({"key": "BR", "name": "Brasil", "type": "country"})
    for campo in ("regiao", "regiao_id", "pais", "suporta_cidade", "cidade_principal"):
        assert r[campo] is None, campo


def test_parse_local_cep_traz_cidade_principal() -> None:
    r = geolocalizacao.parse_local(
        {"key": "BR:58000", "name": "58000", "type": "zip", "primary_city": "João Pessoa"}
    )
    assert r["cidade_principal"] == "João Pessoa"


def test_build_geo_call_edge_e_params() -> None:
    edge, params = geolocalizacao.build_geo_call(
        q="João Pessoa", tipos=["city"], country_code="BR", limit=25
    )
    assert edge == "/search"
    assert params["type"] == "adgeolocation"
    assert params["q"] == "João Pessoa"
    assert json.loads(params["location_types"]) == ["city"]
    assert params["country_code"] == "BR"
    assert params["limit"] == 26


@pytest.mark.asyncio
async def test_busca_cidades_homonimas_ficam_separadas() -> None:
    linhas = [
        {**_JOAO_PESSOA, "key": "1", "name": "Santa Rita", "region": "Paraíba"},
        {**_JOAO_PESSOA, "key": "2", "name": "Santa Rita", "region": "Minas Gerais"},
    ]
    g, p = _graph({"data": linhas})
    with p:
        r, _ = await geolocalizacao.buscar_geolocalizacao(
            _ctx(), _CONTA, q="Santa Rita", tipos=["city"], country_code="BR", limit=25
        )
    assert [x["regiao"] for x in r] == ["Paraíba", "Minas Gerais"]


@pytest.mark.asyncio
async def test_busca_audita_e_usa_operacao() -> None:
    g, p = _graph({"data": [_JOAO_PESSOA]})
    with p:
        await geolocalizacao.buscar_geolocalizacao(
            _ctx(), _CONTA, q="João Pessoa", tipos=["city"], country_code="BR", limit=25
        )
    kw = g.call_args.kwargs
    assert kw["audit_this_call"] is True
    assert kw["operation_name"] == "meta_search_geolocation"
    assert kw["edge"] == "/search"
    assert kw["ad_account_id"] == _CONTA
    assert kw["params_summary"]["q"] == "João Pessoa"


@pytest.mark.asyncio
async def test_busca_truncated_so_com_evidencia() -> None:
    async def rodar(resp: dict[str, Any], limit: int) -> bool | None:
        g, p = _graph(resp)
        with p:
            _, t = await geolocalizacao.buscar_geolocalizacao(
                _ctx(), _CONTA, q="ab", tipos=["city"], country_code="BR", limit=limit
            )
        return t

    assert await rodar({"data": [_JOAO_PESSOA] * 3}, 3) is True
    assert await rodar({"data": [_JOAO_PESSOA] * 2}, 3) is None
    assert await rodar({"data": [_JOAO_PESSOA], "paging": {"next": "u"}}, 3) is True


# ---------- tool ----------

from src.mcp.tools import meta_search_geolocation as tool  # noqa: E402
from src.meta_ads.errors import MetaAdsFriendlyError  # noqa: E402


@pytest.mark.asyncio
async def test_tool_sucesso_forma_do_envelope() -> None:
    g, p = _graph({"data": [_JOAO_PESSOA]})
    with p:
        r = await tool.meta_search_geolocation({"ad_account_id": _CONTA, "q": "Cabedelo"})
    assert r["status"] == "success"
    assert r["location_types"] == ["city"]
    assert r["country_code"] == "BR"
    assert r["results"][0]["key"] == "2558470"
    assert r["total_returned"] == 1
    assert r["truncated"] is None and r["truncated_motivo"]


@pytest.mark.asyncio
async def test_tool_country_code_minusculo_normaliza() -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_search_geolocation(
            {"ad_account_id": _CONTA, "q": "Cabedelo", "country_code": "br"}
        )
    assert r["country_code"] == "BR"
    assert g.call_args.kwargs["params"]["country_code"] == "BR"


@pytest.mark.asyncio
@pytest.mark.parametrize("cc", ["BRA", "1", "B1", "BR\n"])
async def test_tool_country_code_invalido_erra_sem_chamar_a_graph(cc: str) -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_search_geolocation(
            {"ad_account_id": _CONTA, "q": "Cabedelo", "country_code": cc}
        )
    assert r["status"] == "error"
    g.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("tipos", [[], ["bairro"], ["city", "bairro"]])
async def test_tool_tipos_vazio_ou_desconhecido_erra(tipos: list[str]) -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_search_geolocation(
            {"ad_account_id": _CONTA, "q": "Cabedelo", "location_types": tipos}
        )
    assert r["status"] == "error"
    g.assert_not_awaited()


@pytest.mark.asyncio
async def test_tool_tipos_repetidos_sao_deduplicados_na_ordem() -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_search_geolocation(
            {"ad_account_id": _CONTA, "q": "Cabedelo", "location_types": ["city", "region", "city"]}
        )
    assert r["location_types"] == ["city", "region"]
    assert json.loads(g.call_args.kwargs["params"]["location_types"]) == ["city", "region"]


@pytest.mark.asyncio
async def test_tool_q_curto_erra() -> None:
    g, p = _graph({"data": []})
    with p:
        r = await tool.meta_search_geolocation({"ad_account_id": _CONTA, "q": " a "})
    assert r["status"] == "error"
    g.assert_not_awaited()


@pytest.mark.asyncio
async def test_tool_erro_da_graph_vira_envelope() -> None:
    g, p = _graph([MetaAdsFriendlyError("falhou", retryable=False)])
    with p:
        r = await tool.meta_search_geolocation({"ad_account_id": _CONTA, "q": "Cabedelo"})
    assert r == {"status": "error", "error_message": "falhou"}


def test_tool_schema() -> None:
    s = tool._SCHEMA
    assert s["required"] == ["ad_account_id", "q"]
    assert s["additionalProperties"] is False
    assert s["properties"]["location_types"]["items"]["enum"] == list(geolocalizacao.TIPOS_DE_LOCAL)


@pytest.mark.asyncio
async def test_tool_truncated_motivo_nao_afirma_o_medido_em_outra_edge() -> None:
    """O "conjunto muda com o limit" foi medido em `targetingsearch`, nao aqui."""
    g, p = _graph({"data": [_JOAO_PESSOA]})
    with p:
        r = await tool.meta_search_geolocation({"ad_account_id": _CONTA, "q": "Cabedelo"})
    assert r["truncated_motivo"] == geolocalizacao.MOTIVO_TRUNCATED_DESCONHECIDO
    assert "limit" not in r["truncated_motivo"]
