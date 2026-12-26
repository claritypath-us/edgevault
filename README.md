# edgevault

`edgevault` is a provider-agnostic, read-only online secret vault for Cloudflare
Workers. It is independent of taxflow and can serve any application.

## Storage

Context CSV files live in `worker/secrets/`:

```text
secrets.csv              # default context
taxflow.secrets.csv      # taxflow context
homelab.secrets.csv      # homelab context
```

CSV format:

```csv
key,value,label,update_count,updated_at
KEY_EXAMPLE,value,Example,1,2026-11-27
```

Files are git-ignored.

## API

```text
GET /health
GET /v1/secrets/{context}
GET /v1/secrets/{context}/{key}
```

Secret routes require:

```text
Authorization: Bearer <owner token or app token>
```

The legacy `/secrets/...` route remains available during migration. Contexts
are explicit; there is no implicit default-context fallback.

## Deploy

```bash
npm install
npx wrangler secret put VAULT_BEARER_TOKEN
npm run deploy
```

In this repository the Worker is named `edgevault-dev`, for testing. Run your
live vault from its own folder (see "Run your own vault"). Applications should configure:

```text
VAULT_URL=https://edgevault.<your-subdomain>.workers.dev
VAULT_TOKEN=<the app's own token>
```

## App tokens

`VAULT_BEARER_TOKEN` is the owner's token and reads every context. Give each app
its own token, limited to the contexts it needs. In your vault's folder:

```bash
edgevault token add taxflow --contexts taxflow            # prints the token once
npx wrangler secret put VAULT_APP_TOKENS < tokens.json    # publish; no redeploy
```

The app uses it as its `VAULT_TOKEN`. To hand it straight to a Worker without
showing it, pipe it:

```bash
edgevault token add taxflow --contexts taxflow \
  | npx wrangler secret put VAULT_TOKEN -c ../taxflow/worker/wrangler.toml
```

- `tokens.json` maps each app to its contexts and the SHA-256 hash of its token.
  A lost token cannot be recovered; replace it with `--rotate`.
- `edgevault token list` shows who can read what. `edgevault token remove <app>`
  cuts an app off once you publish the file again.
- A token gets 403 for a context it does not have, and 401 once removed.
- `VAULT_ALLOWED_CONTEXTS` still applies to every token.
- Never put a token in a web page: anyone can read it there. Have the page call
  a Worker that holds the token.

## Python client

The existing `edgevault` import remains available for compatibility:

```python
from edgevault import SecretClient

with SecretClient(base_url=VAULT_URL, token=VAULT_TOKEN) as client:
    secret = client.get("taxflow", "KEY_OPENCODE_GO")   # None context = 'default'
    print(secret.value)

    listing = client.list("taxflow")                    # key names only
    print(listing.keys, listing.count)
```

The client speaks the v2 API: contexts are explicit (`None` selects the
`default` context), listings return key names without values, and there is no
implicit default-context fallback. The CLI mirrors it:

```bash
edgevault get taxflow/KEY_OPENCODE_GO
edgevault get default/example-key            # from the 'default' context
edgevault list taxflow                 # key names in one context
```

## Run your own vault

Anyone can run an independent copy of this vault on their own Cloudflare account:

```bash
uv tool install "edgevault @ git+https://github.com/claritypath-us/edgevault@v0.3.0"
edgevault init-worker my-vault --name my-vault
```

`init-worker` writes a complete Worker project (entrypoint, `wrangler.toml`,
`package.json`, `.gitignore`, `DEPLOY.md`); follow `my-vault/DEPLOY.md` to
deploy it. Every secret is context + key, and callers always name the context.

To use the Python client in another project:

```bash
uv add "edgevault @ git+https://github.com/claritypath-us/edgevault@v0.3.0"
```
