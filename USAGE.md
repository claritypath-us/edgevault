# Using edgevault

`edgevault` is a provider-agnostic online vault. Applications authenticate with
their own bearer token and request a value by context and key.

## Configuration

```bash
export VAULT_URL="https://edgevault.<your-subdomain>.workers.dev"
export VAULT_TOKEN="<the app's token>"
```

## HTTP

Read one value:

```bash
curl "$VAULT_URL/v1/secrets/taxflow/KEY_OPENCODE_GO" \
  -H "Authorization: Bearer $VAULT_TOKEN"
```

List key names without values:

```bash
curl "$VAULT_URL/v1/secrets/taxflow" \
  -H "Authorization: Bearer $VAULT_TOKEN"
```

The health endpoint is public:

```bash
curl "$VAULT_URL/health"
```

## CSV format

Create `worker/secrets/taxflow.secrets.csv`:

```csv
key,value,label,update_count,updated_at
KEY_OPENCODE_GO,secret-value,OpenCode Go,1,2026-11-27
```

Then redeploy. CSV files are ignored by git.

## Security

Access is controlled by the bearer token. An app token reads only the contexts
it was created with; the owner's `VAULT_BEARER_TOKEN` reads them all, so keep it
for yourself. See "App tokens" in `README.md`. Set `VAULT_ALLOWED_CONTEXTS` to a comma-separated allowlist when
a deployment should expose only selected contexts. Rotate
`VAULT_BEARER_TOKEN` after suspected exposure, or an app's token with
`edgevault token add <app> --contexts <contexts> --rotate`.
