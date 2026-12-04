# bucket: defer
"""Tool: meta_search_geolocation - chaves de localizacao para o targeting Meta."""

import re
from typing import Any

from src.mcp.context import get_current
from src.mcp.tools._meta_common import PROPRIEDADE_AD_ACCOUNT_ID, erro_de_entrada, meta_erro
from src.mcp.tools._registry import register_tool
from src.meta_ads.client import MetaAccessDeniedError
from src.meta_ads.errors import MetaAdsFriendlyError
from src.meta_ads.geolocalizacao import (
    MOTIVO_TRUNCATED_DESCONHECIDO,
    OPERACAO,
    TIPOS_DE_LOCAL,
    buscar_geolocalizacao,
)

_LIMIT_PADRAO = 25
_LIMIT_MAX = 100
_TIPOS_PADRAO = ["city"]
_PAIS_PADRAO = "BR"
_PAIS = re.compile(r"^[A-Za-z]{2}$")

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ad_account_id": dict(PROPRIEDADE_AD_ACCOUNT_ID),
        "q": {
            "type": "string",
            "minLength": 2,
            "description": "Texto da busca (ao menos 2 caracteres), por exemplo o nome da cidade.",
        },
        "location_types": {
            "type": "array",
            "items": {"type": "string", "enum": list(TIPOS_DE_LOCAL)},
            "minItems": 1,
            "maxItems": len(TIPOS_DE_LOCAL),
            "default": _TIPOS_PADRAO,
            "description": "Tipos de local: country, region, city, zip. Padrão: city.",
        },
        "country_code": {
            "type": "string",
            "pattern": "^[A-Za-z]{2}$",
            "default": _PAIS_PADRAO,
            "description": "País da busca, em 2 letras (ISO). Padrão: BR.",
        },
        "limit": {
            "type": "integer",
            "minimum": 1,
            "maximum": _LIMIT_MAX,
            "default": _LIMIT_PADRAO,
            "description": f"Máximo de resultados (padrão {_LIMIT_PADRAO}, máximo {_LIMIT_MAX}).",
        },
    },
    "required": ["ad_account_id", "q"],
    "additionalProperties": False,
}

_DESCRIPTION = (
    "[DEFER] Busca chaves de localização da Meta (cidade, região, CEP, país) por texto, para "
    "montar o targeting de um conjunto: a `key` de uma cidade vai em "
    "`geo_locations.cities[].key`. Uma conta por chamada (`ad_account_id` passa pelo controle "
    "de acesso). Cada resultado traz `key`, `nome`, `tipo`, `regiao`, `regiao_id`, `pais`, "
    "`codigo_pais`, `cidade_principal` (só em CEP), `suporta_regiao` e `suporta_cidade`. "
    "Nomes iguais em estados diferentes voltam como linhas separadas: confira `regiao` antes "
    "de usar a `key`. `null` = a Meta não informou, não é zero. `truncated: true` = há "
    "evidência de corte; `truncated: null` = sem evidência, mas a Meta não informa se há mais "
    "(`truncated_motivo`). Somente leitura."
)


def _tipos(valor: Any) -> list[str] | None:
    """Lista valida, deduplicada na ordem; `None` se vazia ou com tipo desconhecido."""
    if not isinstance(valor, list) or not valor:
        return None
    vistos: list[str] = []
    for item in valor:
        if item not in TIPOS_DE_LOCAL:
            return None
        if item not in vistos:
            vistos.append(item)
    return vistos


@register_tool(
    name=OPERACAO,
    description=_DESCRIPTION,
    input_schema=_SCHEMA,
    bucket="defer",
)
async def meta_search_geolocation(args: dict[str, Any]) -> dict[str, Any]:
    ctx = get_current()
    ad_account_id = args["ad_account_id"]
    q = str(args.get("q") or "").strip()
    limit = int(args.get("limit", _LIMIT_PADRAO))
    pais = str(args.get("country_code", _PAIS_PADRAO))
    tipos = _tipos(args.get("location_types", _TIPOS_PADRAO))
    if len(q) < 2:
        return erro_de_entrada(
            "`q` precisa ter ao menos 2 caracteres (sem contar espaços nas pontas)."
        )
    if not 1 <= limit <= _LIMIT_MAX:
        return erro_de_entrada(f"`limit` deve estar entre 1 e {_LIMIT_MAX} (recebido {limit}).")
    if not _PAIS.fullmatch(pais):
        return erro_de_entrada(
            f"`country_code` deve ter 2 letras, por exemplo BR (recebido {pais!r})."
        )
    if tipos is None:
        return erro_de_entrada(
            f"`location_types` precisa ter ao menos um destes tipos: {', '.join(TIPOS_DE_LOCAL)}."
        )
    pais = pais.upper()
    try:
        resultados, truncated = await buscar_geolocalizacao(
            ctx, ad_account_id, q=q, tipos=tipos, country_code=pais, limit=limit
        )
    except (MetaAccessDeniedError, MetaAdsFriendlyError) as e:
        return meta_erro(e)
    resposta: dict[str, Any] = {
        "status": "success",
        "ad_account_id": ad_account_id,
        "q": q,
        "location_types": tipos,
        "country_code": pais,
        "results": resultados,
        "total_returned": len(resultados),
        "truncated": truncated,
    }
    if truncated:
        resposta["truncated_hint"] = (
            f"A busca chegou ao limite de {limit}, então pode haver mais resultados. "
            f"Refine `q` ou aumente `limit` (máximo {_LIMIT_MAX})."
        )
    else:
        resposta["truncated_motivo"] = MOTIVO_TRUNCATED_DESCONHECIDO
    return resposta
