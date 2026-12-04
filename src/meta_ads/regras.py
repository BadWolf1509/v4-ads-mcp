"""Regras automatizadas Meta (`/{act}/adrules_library`), so leitura.

A forma das linhas vem da documentacao da Meta e so e medida nesta conta depois do
token (sonda 3 do spec 2026-12-04). Tres decisoes:

- os specs (`evaluation_spec`, `execution_spec`, `schedule_spec`) voltam como a Meta
  devolve; valor monetario nos filtros NAO e convertido, porque a unidade varia por
  campo e nao foi medida;
- o filtro de status roda no cliente, antes do corte: nao se mediu se a edge aceita
  `filtering` (`adcreatives` nao aceita), e com filtro a leitura vai ate
  `LEITURA_MAX_COM_FILTRO` regras, nao ate `limit + 1`. `paging.next` sobrando marca `truncated`
  mesmo abaixo do limite, porque pode haver regra do status pedido ainda nao lida;
- campo ausente, `""` ou spec vazio vira `None`, nunca `0` nem `{}`.
"""

from __future__ import annotations

from typing import Any

from src.meta_ads.colecao import ContextoMeta, ler_colecao
from src.meta_ads.reports import run_meta_graph_get

OPERACAO = "meta_get_ad_rules"
STATUS_DE_REGRA: tuple[str, ...] = ("ENABLED", "DISABLED", "HAS_ISSUES")
_TAMANHO_MAX_PAGINA = 100
# Com filtro de status, a leitura vai ate este teto (o maximo da tool), e nao ate
# `limit + 1` cruas: senao as regras do status pedido que estao depois das primeiras
# linhas nunca sao lidas (achado da revisao final, 04/12).
LEITURA_MAX_COM_FILTRO = 500
_CAMPOS = "id,name,status,evaluation_spec,execution_spec,schedule_spec,created_time,updated_time"


def _texto(valor: Any) -> str | None:
    if valor is None or valor == "":
        return None
    return str(valor)


def _spec(valor: Any) -> Any:
    return valor if valor else None


def parse_regra(linha: dict[str, Any]) -> dict[str, Any]:
    """Uma linha de `adrules_library` -> regra. Os specs passam como vieram."""
    return {
        "id": _texto(linha.get("id")),
        "nome": _texto(linha.get("name")),
        "status": _texto(linha.get("status")),
        "avaliacao": _spec(linha.get("evaluation_spec")),
        "execucao": _spec(linha.get("execution_spec")),
        "agenda": _spec(linha.get("schedule_spec")),
        "criada_em": _texto(linha.get("created_time")),
        "atualizada_em": _texto(linha.get("updated_time")),
    }


def build_rules_call(ad_account_id: str, *, limit: int) -> tuple[str, dict[str, Any]]:
    """Edge e params. Pede uma linha a mais que `limit` para provar o truncamento."""
    return f"/{ad_account_id}/adrules_library", {
        "fields": _CAMPOS,
        "limit": min(limit + 1, _TAMANHO_MAX_PAGINA),
    }


async def listar_regras(
    ctx: ContextoMeta, ad_account_id: str, *, status: str | None, limit: int
) -> tuple[list[dict[str, Any]], bool]:
    """Le as regras, filtra por status (se pedido) e so entao corta. `(regras, truncated)`."""
    leitura = max(limit, LEITURA_MAX_COM_FILTRO) if status else limit
    edge, params = build_rules_call(ad_account_id, limit=leitura)
    linhas, sobrou_next = await ler_colecao(
        ctx,
        leitor=run_meta_graph_get,
        ad_account_id=ad_account_id,
        edge=edge,
        params=params,
        operacao=OPERACAO,
        limit=leitura,
        params_summary={"ad_account_id": ad_account_id, "status": status},
    )
    if status:
        linhas = [linha for linha in linhas if linha.get("status") == status]
    truncated = len(linhas) > limit or sobrou_next
    return [parse_regra(linha) for linha in linhas[:limit]], truncated
