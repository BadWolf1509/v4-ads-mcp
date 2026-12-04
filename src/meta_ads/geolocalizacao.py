"""Busca de localizacao para targeting Meta (`/search?type=adgeolocation`).

Leitura pura. A edge e GLOBAL (nao pertence a conta); o gate roda sobre a conta
informada porque o par (`/search`, `adgeolocation`) esta em
`reports.EDGES_GLOBAIS`. A forma das linhas vem da documentacao da Meta e so e
medida nesta conta depois do token (sonda 1 do spec 2026-12-04). Campo ausente
vira `None`, nunca `0` nem string vazia.
"""

from __future__ import annotations

import json
from typing import Any

from src.meta_ads.colecao import ContextoMeta
from src.meta_ads.reports import run_meta_graph_get

OPERACAO = "meta_search_geolocation"
TIPOS_DE_LOCAL: tuple[str, ...] = ("country", "region", "city", "zip")
_TAMANHO_MAX_PAGINA = 100

# Esta edge ainda nao foi medida (sonda 1 do spec). O "conjunto muda conforme o
# limit" de `segmentacao` foi medido em `targetingsearch` e nao vale aqui.
MOTIVO_TRUNCATED_DESCONHECIDO = (
    "A Meta não informa se existem mais resultados nesta busca; a ausência de próxima "
    "página não prova que a lista está completa."
)


def _texto(valor: Any) -> str | None:
    if valor is None or valor == "":
        return None
    return str(valor)


def _inteiro(valor: Any) -> int | None:
    if isinstance(valor, bool) or valor is None:
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return None


def _booleano(valor: Any) -> bool | None:
    return valor if isinstance(valor, bool) else None


def parse_local(linha: dict[str, Any]) -> dict[str, Any]:
    """Uma linha de `adgeolocation` -> registro. `key` sai sempre como string."""
    return {
        "key": _texto(linha.get("key")),
        "nome": _texto(linha.get("name")),
        "tipo": _texto(linha.get("type")),
        "regiao": _texto(linha.get("region")),
        "regiao_id": _inteiro(linha.get("region_id")),
        "pais": _texto(linha.get("country_name")),
        "codigo_pais": _texto(linha.get("country_code")),
        "cidade_principal": _texto(linha.get("primary_city")),
        "suporta_regiao": _booleano(linha.get("supports_region")),
        "suporta_cidade": _booleano(linha.get("supports_city")),
    }


def build_geo_call(
    *, q: str, tipos: list[str], country_code: str, limit: int
) -> tuple[str, dict[str, Any]]:
    """Edge e params. Pede uma linha a mais que `limit`: sobrar linha e evidencia de corte."""
    return "/search", {
        "type": "adgeolocation",
        "q": q,
        "location_types": json.dumps(tipos),
        "country_code": country_code,
        "limit": min(limit + 1, _TAMANHO_MAX_PAGINA),
    }


async def buscar_geolocalizacao(
    ctx: ContextoMeta,
    ad_account_id: str,
    *,
    q: str,
    tipos: list[str],
    country_code: str,
    limit: int,
) -> tuple[list[dict[str, Any]], bool | None]:
    """Busca por texto. `truncated` e `True` so com evidencia de corte, senao `None`."""
    edge, params = build_geo_call(q=q, tipos=tipos, country_code=country_code, limit=limit)
    resp = await run_meta_graph_get(
        manager_id=ctx.manager_id,
        session_id=ctx.session_id,
        ad_account_id=ad_account_id,
        edge=edge,
        params=params,
        operation_name=OPERACAO,
        max_pages=1,
        audit_this_call=True,
        params_summary={
            "ad_account_id": ad_account_id,
            "q": q,
            "tipos": tipos,
            "country_code": country_code,
        },
    )
    linhas = resp.get("data") or []
    sobrou_next = bool((resp.get("paging") or {}).get("next"))
    truncated = True if len(linhas) >= limit or sobrou_next else None
    return [parse_local(linha) for linha in linhas[:limit]], truncated
