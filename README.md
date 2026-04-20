# owui-control-mcp

MCP server that exposes OpenWebUI function/pipeline management as tools so other agents
(Claude Code via stdio MCP, OpenWebUI itself via mcpo, etc.) can list, install, modify,
toggle, and back up pipelines without manual sqlite surgery.

## Tools

| Tool | Purpose |
| --- | --- |
| `list_pipelines()` | Compact inventory of every installed function (filter / pipe / action). |
| `get_pipeline(id)` | Full row for one function: source code, valves, valves spec, meta. |
| `upsert_pipeline(id, name, content, description?)` | Create or replace a function. |
| `update_valves(id, valves)` | Replace runtime configuration. |
| `toggle_pipeline(id)` | Toggle `is_active`. |
| `toggle_pipeline_global(id)` | Toggle `is_global` (filter-only). |
| `delete_pipeline(id)` | Permanently delete. |
| `export_pipelines(output_dir, write_to_disk)` | Snapshot all functions as `.py` + `.valves.json`. |

## Configuration

Required environment variables:

| Var | Default | Description |
| --- | --- | --- |
| `OWUI_BASE_URL` | `http://open-webui:8080` | OpenWebUI internal URL. |
| `OWUI_ADMIN_API_KEY` | (none) | Admin Bearer token (the `sk-...` from OWUI Settings → Account → API Keys). |
| `OWUI_CONTROL_AUTH_TOKEN` | (none) | Bearer token clients must present to call this server. Skip auth in stdio mode. |
| `MCP_TRANSPORT` | `stdio` | `stdio` or `http`. |
| `PORT` | `7700` | Port for `http` transport. |

## Running

### Local (uv)

```bash
uv venv
uv sync
OWUI_BASE_URL=http://localhost:3000 OWUI_ADMIN_API_KEY=sk-... uv run owui-control-mcp --transport http --port 7700
```

### Docker

Built and orchestrated by `/root/stack/docker-compose.yml` as the `owui-control-mcp`
service. Talks to `open-webui` on the `stack_default` network.

## Verifying

```bash
curl http://localhost:7700/health
curl -X POST http://localhost:7700/mcp \
  -H "Authorization: Bearer ${OWUI_CONTROL_AUTH_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```
