# edgevault

Provider-agnostic secret distribution on Cloudflare Workers (Python).
Read-only vault optimized for simplicity: edit CSV files, deploy via `wrangler`,
serve secrets programmatically. No KV, no database, no writes.

## Commands

```bash
uv run ruff format src tests examples worker   # format Python code
uv run ruff check src tests examples worker    # lint Python code
uv run mypy src                                # type-check the library
uv run pytest                                  # run tests
uv run edgevault --help                            # test CLI
npm run dev                                    # test Worker locally (repo root)
npm run deploy                                 # deploy to Cloudflare (repo root)
```

## Rules

- **Schema**: `{context, key, value, label, update_count, updated_at}`.
  Context derived from CSV filename (e.g., `homelab.secrets.csv` → "homelab").
- **Context naming**: name a context after its app — the repo/product name,
  lowercase and joined (e.g., `yuktiAI` → `yuktiai.secrets.csv`). Callers pass
  that name as the context on every request.
- **Context access**: callers must provide the context; default fallback is not
  implicit, preventing accidental cross-context credential sharing.
- **CSV format**: `key,value,label,update_count,updated_at` (no context column).
- **Storage**: CSVs in `worker/secrets/`. The default context is cached at cold
  start; each named context is cached on first access. Production needs redeploy
  after edits; `wrangler dev` restarts the isolate so edits are picked up.
- **Read-only**: No PUT/DELETE operations (worker returns 405). Update secrets
  by editing CSV + redeploy.
- **Authentication**: Bearer token in `Authorization` header. Production token
  set via `npx wrangler secret put VAULT_BEARER_TOKEN`; local token via
  `.dev.vars` at the repo root (git-ignored). Vault fails closed (401) while
  the token is unset. That token reads every context. App tokens live in the
  `VAULT_APP_TOKENS` secret as SHA-256 hashes, each limited to named contexts;
  manage them with `edgevault token`. A malformed registry must grant nothing.
- **Routes**: `GET /health` (unauthenticated), `GET /v1/secrets/{context}`,
  `GET /v1/secrets/{context}/{key}`. Legacy `/secrets/...` paths remain
  accepted for clients during migration.
- **Telemetry**: Cloudflare-native observability (no custom KV analytics).
- **Secrets storage**: this is the public code repo and holds no real secrets.
  Each instance keeps its own CSVs and deploys from its own private folder
  (scaffold one with `edgevault init-worker`). CSVs stay git-ignored.
- **Package manager**: `uv` for Python, `npm` for Worker deployment.
- **Deployment**: `wrangler.toml` here is named `edgevault-dev` for testing.
  Never rename it to a live Worker: deploying an empty folder empties the vault.

## Topics

Read a topic file only when the task matches its trigger.

- Layout: read `.agents/layout.md` when the task involves layout.
