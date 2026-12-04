"""Shared executor for Meta Graph API GET requests.

Mirror semantics of src/google_ads/reports.py:
- Rate limit post-call only (Meta tem BUC header, sem global counter pre-flight)
- Audit log opt-in (sensitive reads, mutates)
- Erros PT-BR via to_friendly_meta_error(): o executor LEVANTA `MetaAdsFriendlyError` e
  `MetaAccessDeniedError`; quem os transforma em envelope são as tools (`meta_erro`)

Cobre qualquer edge GET da Graph API (objeto simples ou coleção); a paginação por
`paging.next` é opt-in via `max_pages`.
"""

import json
import time
from typing import Any
from uuid import UUID

import httpx
import structlog

from src.config import get_settings
from src.db import connection
from src.db.repositories import audit_log, manager_meta_account_access
from src.governance.bookkeeping import best_effort
from src.governance.rate_limit import record_actual_meta
from src.meta_ads.client import (
    META_GRAPH_BASE_URL,
    MetaAccessDeniedError,
    MetaSystemUserTokenMissingError,
)
from src.meta_ads.errors import to_friendly_meta_error
from src.meta_ads.graph import CorpoIlegivel, paginas_graph

log = structlog.get_logger(__name__)

# F190 — timeout explicito. O SDK que saiu daqui guardava `timeout=None` e
# repassava a `requests`, que bloqueia indefinidamente; como a chamada ia por
# `run_blocking`, uma conexao pendurada prendia um slot do pool de threads do
# anyio, compartilhado com os cinco executores Google. Espelha o valor que os
# outros call sites Meta em httpx usavam (o OAuth pessoal, removido em 11/2026).
_TIMEOUT_GRAPH = 30.0

# Edges que nao pertencem a conta nenhuma, aceitas pelo guard F190 mesmo sem a conta
# gateada no caminho. Lista FECHADA de pares exatos (edge, type): `/search` com outro
# `type` le coisas que nenhum gate cobre, entao o `type` faz parte da chave. O gate
# continua rodando sobre `ad_account_id`; so a amarracao edge-conta e dispensada.
EDGES_GLOBAIS: frozenset[tuple[str, str]] = frozenset({("/search", "adgeolocation")})


def _envelope_de_erro(corpo: str) -> tuple[int | None, int | None, str | None]:
    """`(code, error_subcode, message)` do envelope `{"error": {...}}` do Graph.

    Tupla de `None` quando o corpo nao e JSON, nao e objeto, ou nao traz a chave
    `error` — pagina HTML de intermediario, corpo vazio, resposta truncada.
    Quem le distingue "o Graph explicou o erro" de "so temos o status HTTP".
    """
    try:
        bruto: Any = json.loads(corpo)
    except ValueError:
        return (None, None, None)
    if not isinstance(bruto, dict):
        return (None, None, None)
    erro = bruto.get("error")
    if not isinstance(erro, dict):
        return (None, None, None)
    code = erro.get("code")
    subcode = erro.get("error_subcode")
    mensagem = erro.get("message")
    return (
        code if isinstance(code, int) else None,
        subcode if isinstance(subcode, int) else None,
        mensagem if isinstance(mensagem, str) else None,
    )


class MetaGraphHTTPError(Exception):
    """Status HTTP nao-2xx da Graph API, com o codigo no texto.

    Existe porque `FacebookResponse.is_success()` decidia sucesso por teste de
    SUBSTRING sobre o corpo: uma pagina HTML de erro de intermediario passava, e
    o estouro chegava ao gestor como `'str' object has no attribute 'get'`,
    marcado como permanente. Agora o status e o veredito.

    Carrega TAMBEM `code`/`subcode`/`mensagem` quando o corpo traz o envelope de
    erro do Graph. Sem isso, a troca de transporte da Task 3 deixava a tabela
    curada de `errors.py` sem produtor — throttle Meta chegava ao gestor como
    JSON cru em ingles, truncado, e marcado como permanente. Recebe o corpo
    INTEIRO e trunca ela mesma pra mensagem: truncar antes (`resp.text[:200]`,
    como o chamador fazia) corta o JSON no meio e o envelope se perde.
    """

    def __init__(self, status: int, corpo: str):
        self.status = status
        self.retryable = status >= 500 or status == 429
        self.code, self.subcode, self.mensagem = _envelope_de_erro(corpo)
        super().__init__(f"Graph API respondeu HTTP {status}: {corpo[:200]}")


async def _paginar_graph(
    http: httpx.AsyncClient,
    url: str,
    params: dict[str, Any],
    cabecalhos: dict[str, str],
    max_pages: int,
    capturados: list[httpx.Headers],
) -> tuple[dict[str, Any], list[Any], httpx.Headers, int]:
    """Segue `paging.next` ate `max_pages`.

    Devolve `(ultimo_corpo, linhas, headers, paginas_lidas)`. O `paging` que
    sobrevive e o da ULTIMA pagina lida — e assim que o chamador sabe se ficou
    dado para tras. Os headers da ultima resposta saem junto porque o contador
    BUC os le. `paginas_lidas` e o numero de requests REALMENTE feitos: o
    rate counter (BUC) conta chamadas de verdade, nao a estimativa do caller
    (F88) — sem isto o contador ficaria impreciso pro primeiro caller que
    setar `max_pages > 1` (hoje os callers de colecao o setam: `ler_colecao`, que deriva
    `max_pages` do `limit` pedido, historico, criativos e pacing; as tools de performance
    leem uma pagina de proposito).

    `capturados` recebe os headers de CADA resposta, ANTES de qualquer raise: uma
    chamada throttled (429) levanta aqui e perderia o BUC — justamente a que mais
    importa pro contador. Cada resposta tambem passa pelo alarme de versao.

    F189: a URL do `next` vai como STRING. Foi embrulhada em lista uma vez, e o
    SDK — que so trata string como URL completa — concatenou na base e produziu
    uma URL dobrada; qualquer resultado com mais de uma pagina virava erro.
    """
    linhas: list[Any] = []
    corpo: dict[str, Any] = {}
    headers = httpx.Headers()
    lidas = 0
    async for resp, bruto in paginas_graph(http, url, params, cabecalhos, max_pages):
        headers = resp.headers
        capturados.append(headers)
        if resp.status_code != 200:
            raise MetaGraphHTTPError(resp.status_code, resp.text)
        if isinstance(bruto, CorpoIlegivel):
            raise bruto.erro
        if not isinstance(bruto, dict):
            # Nao e `cast`: o cast satisfaz o mypy e nao existe em runtime.
            raise MetaGraphHTTPError(resp.status_code, f"corpo nao-JSON: {type(bruto).__name__}")
        corpo = bruto
        lidas += 1
        linhas.extend(corpo.get("data") or [])
    return corpo, linhas, headers, lidas


async def _contabilizar_uso(
    headers: httpx.Headers, *, ad_account_id: str, calls: int, app_id: str
) -> None:
    """Alimenta o contador BUC/quota a partir dos headers de uma resposta.

    Roda nos DOIS caminhos (sucesso e erro): a chamada throttled aconteceu e conta.
    Registra se QUALQUER dos dois cabecalhos vier; o que nao veio e "nao sei",
    nunca 0 (spec 2026-09-26 §5). Falha aqui nunca decide o resultado da leitura.
    """
    buc_header = headers.get("x-business-use-case-usage")
    throttle_insights = headers.get("x-fb-ads-insights-throttle")
    if not (buc_header or throttle_insights):
        return
    try:
        await record_actual_meta(
            app_id=app_id,
            ad_account_id=ad_account_id,
            buc_header=buc_header,
            insights_throttle_header=throttle_insights,
            calls=calls,
        )
    except Exception as e:  # noqa: BLE001
        log.warning("meta_rate_counter_update_failed", error=str(e))


async def _gravar_audit_leitura(
    *,
    manager_id: UUID,
    session_id: UUID,
    ad_account_id: str,
    operation_name: str,
    status: str,
    error_message: str | None,
    target_count: int | None,
    provider_request_id: str | None,
    params_summary: dict[str, Any] | None,
    duration_ms: int,
) -> None:
    """Grava o audit de uma leitura Graph (ramos de sucesso e de erro).

    `best_effort`: audit falho nunca decide o resultado da leitura. Independente
    da quota (`_contabilizar_uso`), que tem o proprio bloco. Nao constroi cliente
    HTTP — so escreve no banco. A negacao de acesso (`denied`) NAO passa por aqui:
    e gravada sempre, antes do gate, em bloco proprio.
    """
    async with (
        best_effort(
            "meta_report_audit_write_failed",
            operation=operation_name,
            ad_account_id=ad_account_id,
            status=status,
        ),
        connection.get_pool().acquire() as conn,
    ):
        await audit_log.record(
            conn,
            manager_id=manager_id,
            session_id=session_id,
            customer_id=ad_account_id,
            action_type="read",
            operation=operation_name,
            target_count=target_count,
            params_summary=params_summary,
            status=status,
            error_message=error_message,
            duration_ms=duration_ms,
            platform="meta",
            provider_request_id=provider_request_id,
        )


async def run_meta_graph_get(
    *,
    manager_id: UUID,
    session_id: UUID,
    ad_account_id: str,
    edge: str,
    params: dict[str, Any] | None = None,
    operation_name: str,
    max_pages: int = 1,
    audit_this_call: bool = False,
    params_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute Meta Graph API GET; parse BUC header; record audit + rate counters.

    Args:
        manager_id: bind context manager UUID
        session_id: bind context MCP session UUID
        ad_account_id: conta Meta (act_<id>) sendo acessada. Kwarg OBRIGATÓRIO —
            o hard-gate sempre roda contra ele. Antes era lido de params.get(),
            um fail-open: um tool que montasse o edge e esquecesse o param passava
            SEM gate (classe F57 no lado Meta). Agora é impossível pular (F72).
            O audit também sai daqui, não de `params_summary`: aquele dict é
            opcional, então um caller que esquecesse a chave gravava a linha com
            conta NULA — na plataforma onde o token é compartilhado e a matriz é
            o único freio, é a última linha que pode ficar sem a conta.
        edge: Graph API edge path, e.g., "/act_<id>/insights"
        params: query parameters dict
        operation_name: for audit log + rate limit operation field
        max_pages: quantas páginas seguir via `paging.next` (F88). Default 1
            preserva o comportamento antigo pros callers que leem 1 objeto só
            (ex.: overview). Edges de coleção passam >1: sem isso, a resposta é a
            1ª página e quem ordena depois ordena uma amostra enviesada — o
            "top por gasto" deixa de ser o top. O `paging` da ÚLTIMA página é
            preservado no retorno, então o caller sabe se ficou dado pra trás.
        audit_this_call: opt-in audit (sensitive reads, mutates)
        params_summary: optional dict embedded in audit_log.params_summary

    Returns:
        Parsed JSON response body (dict with "data" key for collection edges).

    Raises:
        MetaAccessDeniedError: manager sem grant na ad account (hard-gate)
        MetaSystemUserTokenMissingError: secret meta-system-user-token não configurado
        MetaAdsFriendlyError: friendly PT-BR error wrapping Meta API failures
    """
    settings = get_settings()

    # Hard-gate (Modelo B): manager precisa de grant na conta. O token é compartilhado,
    # então a matriz manager_meta_account_access é o ÚNICO freio. INCONDICIONAL —
    # ad_account_id é kwarg obrigatório, então nenhum caminho pula o gate (F72).
    # F91 — a checagem é read idempotente e roda a CADA request; vai por
    # `run_with_reconnect` (conexão ociosa que o Supabase fechou não pode
    # derrubar o único freio do Modelo B). O audit da negação fica FORA: é
    # write, e retry cego duplicaria a linha.
    allowed = await connection.run_with_reconnect(
        lambda conn: manager_meta_account_access.can_manager_access(
            conn, manager_id, ad_account_id, level="read"
        )
    )
    if not allowed:
        # Negação de acesso é SEMPRE auditada (evento de segurança),
        # independente do audit_this_call opt-in — espelha o gate Google
        # (ensure_account_access sempre grava denied). M.4/M.5 trarão tools
        # Meta com audit_this_call=False; sem isto, suas negações ficariam
        # invisíveis no audit_log.
        async with (
            best_effort(
                "meta_account_access_denial_audit_failed",
                manager_id=str(manager_id),
                ad_account_id=ad_account_id,
                operation=operation_name,
            ),
            connection.get_pool().acquire() as conn,
        ):
            await audit_log.record(
                conn,
                manager_id=manager_id,
                session_id=session_id,
                customer_id=ad_account_id,
                action_type="read",
                operation=operation_name,
                params_summary=params_summary,
                status="denied",
                error_message="Gestor sem acesso à conta Meta",
                platform="meta",
            )
        log.warning(
            "meta_account_access_denied",
            manager_id=str(manager_id),
            ad_account_id=ad_account_id,
            operation=operation_name,
            platform="meta",
        )
        raise MetaAccessDeniedError(
            f"Você não tem acesso à conta {ad_account_id}. Peça ao admin pra liberar no painel."
        )

    # F190 — o gate aprovou `ad_account_id`; a requisicao vai para `edge`. Sem
    # amarrar os dois, o F72 garante que o gate RODA, nao que ele rodou sobre a
    # conta certa. Falha fechado: prefere recusar uma edge legitima e exotica a
    # ler uma conta que ninguem gateou.
    #
    # Fix round 1: `ad_account_id in edge` era substring CRUA — `"act_1" in
    # "/act_12345/insights"` e True, entao o gate aprovaria act_1 e a leitura
    # sairia sobre act_12345. Delimitado por barras dos dois lados; o `+ "/"`
    # no fim de `edge` cobre a edge que termina no proprio id (sem path depois).
    edge_da_conta = f"/{ad_account_id}/" in f"{edge}/"
    if not edge_da_conta and (edge, str((params or {}).get("type"))) not in EDGES_GLOBAIS:
        raise ValueError(
            f"edge {edge!r} nao contem a conta gateada {ad_account_id!r} — "
            "o gate de acesso e a requisicao apontam para contas diferentes."
        )

    token = settings.meta_system_user_token
    if not token:
        raise MetaSystemUserTokenMissingError(
            "Token do system user Meta não configurado. "
            "O admin precisa subir o secret meta-system-user-token."
        )

    log.info("meta_graph_get_start", edge=edge, operation=operation_name)
    started = time.monotonic()

    capturados: list[httpx.Headers] = []
    try:
        # F190 — token no HEADER, nunca na query. Mesma postura de
        # `graph.py::fetch_paginated`, que ja rodava assim em producao: e a
        # evidencia empirica de que este app nao exige `appsecret_proof`.
        cabecalhos = {"Authorization": f"Bearer {token}"}
        url = f"{META_GRAPH_BASE_URL}{edge}"
        async with httpx.AsyncClient(timeout=_TIMEOUT_GRAPH) as http:
            body, linhas, headers_ultima, paginas_lidas = await _paginar_graph(
                http, url, params or {}, cabecalhos, max_pages, capturados
            )
        if "data" in body or linhas:
            body = {**body, "data": linhas}
    except Exception as e:  # noqa: BLE001 — catch all to map to friendly
        elapsed_ms = int((time.monotonic() - started) * 1000)
        friendly = to_friendly_meta_error(e)
        if capturados:
            await _contabilizar_uso(
                capturados[-1],
                ad_account_id=ad_account_id,
                calls=len(capturados),
                app_id=settings.meta_app_id,
            )
        if audit_this_call:
            # best_effort dentro do helper: audit falho no caminho de erro nao
            # pode trocar a mensagem amigavel por uma excecao crua de banco.
            await _gravar_audit_leitura(
                manager_id=manager_id,
                session_id=session_id,
                ad_account_id=ad_account_id,
                operation_name=operation_name,
                status="error",
                error_message=friendly.message,
                target_count=None,
                provider_request_id=None,
                params_summary=params_summary,
                duration_ms=elapsed_ms,
            )
        log.warning(
            "meta_graph_get_error",
            edge=edge,
            operation=operation_name,
            error=friendly.message,
            duration_ms=elapsed_ms,
        )
        raise friendly from e

    elapsed_ms = int((time.monotonic() - started) * 1000)

    # Post-call rate counter update from BUC header. `ad_account_id` é o kwarg
    # OBRIGATÓRIO desta função (pós-F72, sempre presente) — não mais lido de
    # params.get("ad_account_id"), que era um passthrough espúrio só existindo
    # pra alimentar este contador (Task 3.4: desacopla o BUC do dict de params
    # do Graph, que agora pode perder essa chave sem quebrar o rate counter).
    #
    # Spec 2026-09-26 §5: le tambem o `x-fb-ads-insights-throttle`, onde vem a quota
    # do APP em chamada /insights (o `x-app-usage` nao vem ali — medido). Registra se
    # QUALQUER dos dois vier: a chamada aconteceu e conta, e o que nao veio e "nao
    # sei", nunca 0.
    # F88 + decisao de 10/11 ("contar so o lido"): contabiliza as paginas REALMENTE
    # lidas, nunca `max(estimativa, lidas)` — nao ha reserva de cota na Meta.
    await _contabilizar_uso(
        headers_ultima,
        ad_account_id=ad_account_id,
        calls=paginas_lidas,
        app_id=settings.meta_app_id,
    )

    if audit_this_call:
        await _gravar_audit_leitura(
            manager_id=manager_id,
            session_id=session_id,
            ad_account_id=ad_account_id,
            operation_name=operation_name,
            status="success",
            error_message=None,
            target_count=len(body.get("data", [])) if isinstance(body, dict) else None,
            provider_request_id=headers_ultima.get("x-fb-trace-id"),
            params_summary=params_summary,
            duration_ms=elapsed_ms,
        )

    log.info(
        "meta_graph_get_done",
        edge=edge,
        operation=operation_name,
        duration_ms=elapsed_ms,
    )
    return body
