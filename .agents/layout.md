# Layout

- `wrangler.toml` (repo root) — Cloudflare config. `main = "worker/index.py"`,
  Text-rule glob `secrets/*.csv` bundles the CSVs. No `[vars]` token
  placeholder (it would collide with the encrypted secret on deploy).
- `package.json` (repo root) — npm scripts: `npm run deploy`, `npm run dev`.
  Keep npm files at the root: `wrangler` resolves `main` relative to CWD, and
  bundling `node_modules` from inside `worker/` would blow the 3MB free-tier
  bundle limit.
- `worker/index.py` — Cloudflare Python Worker (`class Default(WorkerEntrypoint)`).
  Loads context CSV files and direct Worker secrets, serving only the
  authenticated vault API.
- `worker/secrets/` — CSV files organized by context (git-ignored except
  `.gitkeep`). Rules globs resolve relative to the entry file's directory, so
  CSVs MUST live here, not at the repo root.
  - `secrets.csv` (default context)
  - `{context}.secrets.csv` (named contexts: homelab, finance, commerce, etc.)
- `src/edgevault/` — Python client library and CLI:
  - `client.py` — HTTP client for programmatic access
  - `cli.py` — Command-line tool for querying secrets
  - `tokens.py` — App token registry (`tokens.json`, hashes only)
  - `models.py` — Pydantic models (Secret, SecretList, SecretValue)
  - `errors.py` — Exception types (VaultError, SecretNotFoundError, etc.)
