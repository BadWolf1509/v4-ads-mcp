# Sessão 26–30/11/2026 — handoff: resync conferido e conversões offline de volta (Data Manager)

> Anterior: [`session-2026-11-24-25-handoff.md`](session-2026-11-24-25-handoff.md).

Horários em Brasília. Nada de código mudou no repositório; a mudança de produção foi no n8n
(`n8n.fluxocerto.dev.br`) e uma API habilitada no `fluxo-certo-ads`.

## O que fechou

1. **Primeiro resync agendado (26/11, 06:00):** sucesso, audits 12936–12940, nada alterado (#292).
2. **Credencial "Data Manager" do n8n** (`wXNrCfcKSaAUlmks`, `oAuth2Api`), que envia as conversões offline da MDO:
   - Usava um cliente OAuth do projeto antigo (`299432068772`), num app Interno. Reconectar com o Gmail dava `org_internal`.
   - `datamanager.googleapis.com` **habilitada** no `fluxo-certo-ads` (aval nominal).
   - O Wellington reconectou; a credencial passou a se chamar `Data Manager wellington.eng`.
3. **`MO-Tracking-Google-B-Casador`** (`LW6C5uJNEytDfp07`, ativo, de hora em hora), duas publicações:
   - `1689ec22`: `loginAccount` de `6436352492` (MCC da V4) para `7862230676`.
   - `ca23ac9a` (ativa): `401`, `403`, `408`, `429` e `5xx` deixam de ir para a quarentena, são tentados de novo em 1h e alertam pelo nó `Alerta Falhas Transitorias`.
   - Voltar: `520c7492` é a versão anterior às duas.
4. **`MO-Tracking-Google-C-ECL-userData`** (`UCoU8Stea6qp6vpt`): mesma troca de `loginAccount`, só no rascunho. Segue **inativo**.
5. **`loc-22737`** (R$ 300), rejeitada com `403` em 25/11 às 16:00: reenviada uma vez em 30/11 às 22:58. Resposta `200`, `requestId d648d460-ae10-4e39-b4b0-0fe75a5fd96d`; linha 66 da tabela marcada `ok`.

## Provas

- **`validateOnly`, com controle** (execução `1045691`): login `7862230676` → `200`; login `6436352492` → `403 PERMISSION_DENIED`. Só o login mudava.
- **Tratamento de erro:** 12 status e um lote misto, fora do n8n, com a regra antiga de controle. O código salvo é idêntico ao testado, por comparação de programa.
- **Execução das 23:00** (`1045695`): sucesso, 0 itens a enviar.
- Os dois workflows temporários (`ABOPXjTPa85muG8L`, `08xRT6bczRgjs5e6`) estão arquivados.

## Não medido

- **A importação da `loc-22737`:** o `events:ingest` é assíncrono; `200` é pedido aceito. A janela de conversão da ação e o clique não foram conferidos.
- **A causa do `403` de 25/11:** o pedido é anterior à credencial nova, e a execução já saiu do histórico. O `403` reproduzido é da credencial nova com o MCC da V4.
- **O upload e o alerta novos do Casador em produção:** nenhuma locação elegível ainda.
- **O client ID novo e o público-alvo do OAuth do `fluxo-certo-ads`** (Teste ou Produção).
- **Os `500`/`503` das chamadas ao MCP `v4-ads` nesta sessão:** `/health?deep=1` deu 200, `/mcp` sem token deu 401, e o log do serviço não mostrou erro na última hora. Sem causa conhecida.
- **`MO-TEMP-OCI-validateOnly-login` e `MO-Casador-DataManager-TEST`:** usam a credencial, e a busca do MCP do n8n não os acha.

## Limites conhecidos do Casador

- A consulta ao ERP olha 48h: falha mais longa que isso perde conversão.
- `status = ok` na tabela é pedido aceito. O resultado do processamento não é consultado.
- Clique com menos de 6h e `200` não grava linha: o Casador reenvia depois.
- Se o mesmo lote tiver rejeição definitiva, o alerta dela interrompe a execução e o da falha passageira pode sair só no ciclo seguinte.

## Candidatos a finding (só o Wellington cataloga)

Numeração continua a do handoff anterior.

- **11. O inventário da migração cobriu o repositório, não quem consome o projeto.** Cliente OAuth do projeto antigo e MCC da V4 seguiam em uso no n8n. Família: afirmação de cobertura sem medição.
- **12. Execução `success` com conversão perdida.** Qualquer status a partir de 400 virava quarentena permanente, e a busca por execuções com erro devolveu zero porque o histórico disponível começava em 27/11. Família: não medido não é zero.

## Próxima sessão

1. Conferir no Google Ads a `loc-22737` na ação `7628619509` (a partir de 02/12; costuma aparecer na data do clique, 06/11).
2. Conferir a primeira linha nova da tabela `lPVrJI8vZD5be2c4` (esperado: `ok` com `requestId`).
3. Reconectar o MCP `v4-ads` e provar com uma leitura real.
4. Seguir o "Próximo trabalho" do [`estado-atual.md`](estado-atual.md).
