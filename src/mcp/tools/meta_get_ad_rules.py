# bucket: defer
"""Tool: meta_get_ad_rules - regras automatizadas de uma conta Meta (so leitura)."""

from typing import Any

from src.mcp.context import get_current
from src.mcp.tools._meta_common import PROPRIEDADE_AD_ACCOUNT_ID, erro_de_entrada, meta_erro
from src.mcp.tools._registry import register_tool
from src.meta_ads.client import MetaAccessDeniedError
from src.meta_ads.errors import MetaAdsFriendlyError
from src.meta_ads.regras import OPERACAO, STATUS_DE_REGRA, listar_regras

_LIMIT_PADRAO = 100
_LIMIT_MAX = 500

_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ad_account_id": dict(PROPRIEDADE_AD_ACCOUNT_ID),
        "status": {
            "type": "string",
            "enum": list(STATUS_DE_REGRA),
            "description": (
                "Filtra pelo status da regra (ENABLED, DISABLED, HAS_ISSUES). Omitido, "
                "vêm todas as que a Meta devolver."
            ),
        },
        "limit": {
            "type": "integer",
            "minimum": 1,
            "maximum": _LIMIT_MAX,
            "default": _LIMIT_PADRAO,
            "description": f"Máximo de regras devolvidas (padrão {_LIMIT_PADRAO}, máximo {_LIMIT_MAX}).",
        },
    },
    "required": ["ad_account_id"],
    "additionalProperties": False,
}

_DESCRIPTION = (
    "[DEFER] Lista as regras automatizadas de UMA conta Meta Ads (uma conta por chamada). "
    "Somente leitura. Por regra: `id`, `nome`, `status`, `avaliacao` (condição: "
    "`evaluation_spec`), `execucao` (ação: `execution_spec`), `agenda` (`schedule_spec`), "
    "`criada_em` e `atualizada_em`. Os specs vêm como a Meta devolve: valores monetários "
    "nos filtros NÃO são convertidos, porque a unidade varia por campo e não foi medida; "
    "confira a unidade antes de comparar com BRL. O filtro `status` age depois da leitura: "
    "`truncated: true` = pode haver mais regras, inclusive do status pedido; aumente o "
    "`limit`. Conta sem regras devolve `rules: []`; `null` = a Meta não informou."
)


@register_tool(
    name=OPERACAO,
    description=_DESCRIPTION,
    input_schema=_SCHEMA,
    bucket="defer",
)
async def meta_get_ad_rules(args: dict[str, Any]) -> dict[str, Any]:
    ctx = get_current()
    ad_account_id = args["ad_account_id"]
    status = args.get("status")
    if status is not None and status not in STATUS_DE_REGRA:
        return erro_de_entrada(
            f"`status` deve ser um de {', '.join(STATUS_DE_REGRA)} (recebido {status!r})."
        )
    limit = int(args.get("limit", _LIMIT_PADRAO))
    if not 1 <= limit <= _LIMIT_MAX:
        return erro_de_entrada(f"`limit` deve estar entre 1 e {_LIMIT_MAX} (recebido {limit}).")
    try:
        lista, truncated = await listar_regras(ctx, ad_account_id, status=status, limit=limit)
    except (MetaAccessDeniedError, MetaAdsFriendlyError) as e:
        return meta_erro(e)
    resposta: dict[str, Any] = {
        "status": "success",
        "ad_account_id": ad_account_id,
        "status_filtro": status,
        "rules": lista,
        "total_returned": len(lista),
        "truncated": truncated,
    }
    if truncated:
        resposta["truncated_hint"] = (
            f"Pode haver mais regras além das {len(lista)} devolvidas. Aumente `limit` "
            f"(máximo {_LIMIT_MAX})."
        )
    return resposta
