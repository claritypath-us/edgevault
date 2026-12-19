# edgevault

`edgevault` is a provider-agnostic, read-only online secret vault for Cloudflare
Workers. It is independent of marga and can serve any application.

## Storage

Context CSV files live in `worker/secrets/`:

```text
secrets.csv              # default context
marga.secrets.csv        # marga context
homelab.secrets.csv      # homelab context
```

CSV format:

```csv
key,value,label,update_count,updated_at
KEY_EXAMPLE,value,Example,1,2026-11-27
```

Files are git-ignored. For small deployments, Wrangler secrets such as
`KEY_OPENCODE_GO` may also be used; those bindings are global to the Worker.

## API

```text
GET /health
GET /v1/secrets/{context}
GET /v1/secrets/{context}/{key}
```

Secret routes require:

```text
Authorization: Bearer <VAULT_BEARER_TOKEN>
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
VAULT_TOKEN=<vault bearer token>
```

## Python client

The existing `edgevault` import remains available for compatibility:

```python
from edgevault import SecretClient

with SecretClient(base_url=VAULT_URL, token=VAULT_TOKEN) as client:
    secret = client.get("marga", "KEY_OPENCODE_GO")   # None context = 'default'
    print(secret.value)

    listing = client.list("marga")                    # key names only
    print(listing.keys, listing.count)
```

The client speaks the v2 API: contexts are explicit (`None` selects the
`default` context), listings return key names without values, and there is no
implicit default-context fallback. The CLI mirrors it:

```bash
edgevault get marga/KEY_OPENCODE_GO
edgevault get default/example-key            # from the 'default' context
edgevault list marga                 # key names in one context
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
