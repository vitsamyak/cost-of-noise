# `mcp-grafana` Setup & AI Integration Policy Runbook

*Zero secrets or API keys are stored in this file. Always supply credentials via environment variables.*

## 1. Official `mcp-grafana` Configuration (Docker Image: `mcp/grafana:latest`)

Verified live against the local KuberPay stack (`65` tools exposed; `5/5` tool calls succeeded — see [mcp-grafana-verification.json](mcp-grafana-verification.json)).

### MCP Client Config Example (env vars only — never hardcode secrets)
```json
{
  "mcpServers": {
    "grafana": {
      "command": "docker",
      "args": [
        "run", "--rm", "-i",
        "--network", "grafana_default",
        "-e", "GRAFANA_URL=http://grafana:3000",
        "-e", "GRAFANA_USERNAME",
        "-e", "GRAFANA_PASSWORD",
        "mcp/grafana:latest",
        "-t", "stdio"
      ]
    }
  }
}
```
*(Or use `GRAFANA_SERVICE_ACCOUNT_TOKEN` instead of basic auth when pointing to a dedicated Grafana service account.)*

### Verified Live MCP Capabilities
- `search_dashboards` → discovers `kuberpay-cost-of-noise` (`KuberPay — Cost of Noise Observability`)
- `list_datasources` → discovers `prometheus`, `loki`, `tempo`
- `alerting_manage_rules` → inspects all 4 `kuberpay_incident_safe_alerts` rules (`state: normal`, `health: ok`)
- `query_prometheus` → queries active bounded `fintech_*` series (`135` vs `7,706` baseline)
- `query_loki_logs` → retrieves `SILENT_SETTLEMENT_MISMATCH` audit logs with intact `traceid`

### Live Judging Fault Replay Command
```bash
# Single fault mode trigger:
curl -X POST http://localhost:8011/admin/fault -H "Content-Type: application/json" -d '{"mode":"silent_mismatch"}'

# Full 4-mode replay & automatic restore to normal:
docker compose exec traffic-gen python -m services.traffic_gen.runner --replay-faults --duration 15
```

## 2. Approved OpenAI AI Integration Policy

- **Primary reasoning model**: `gpt-6-luna`
- **Optional semantic search / historical incident retrieval**: `text-embedding-3-small`
- **Available / unused**: `text-embedding-ada-002`
- **Forbidden**: Any other OpenAI models.
- **Configuration**: Environment variables only (`OPENAI_API_KEY`, `OPENAI_MODEL=gpt-6-luna`, `OPENAI_EMBEDDING_MODEL=text-embedding-3-small`).
- **Status**: Policy locked and documented; **zero OpenAI API calls were made** during Phases 1–7.
