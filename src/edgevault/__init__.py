"""edgevault: Minimal secret vault on Cloudflare Workers.

This package provides a Python client and CLI for reading secrets from a
CSV-backed Cloudflare Worker vault with context isolation and bearer token
authentication. The vault is read-only: secrets are updated by editing the
CSV files under worker/secrets/ and redeploying the Worker.

Example:
    >>> from edgevault import SecretClient
    >>>
    >>> client = SecretClient(
    ...     base_url="https://edgevault.example.workers.dev",
    ...     token="your-bearer-token",
    ... )
    >>>
    >>> # Retrieve a secret from a named context
    >>> secret = client.get("homelab", "github-token")
    >>> print(secret.value)
    >>>
    >>> # List key names in a context (values are never listed)
    >>> listing = client.list("homelab")
    >>> for key in listing.keys:
    ...     print(f"{listing.context}/{key}")
"""

from importlib.metadata import PackageNotFoundError, version

from edgevault.client import SecretClient
from edgevault.errors import AuthenticationError, SecretNotFoundError, VaultError
from edgevault.models import Secret, SecretList

try:
    __version__ = version("edgevault")
except PackageNotFoundError:
    __version__ = "0.3.0"

__all__ = [
    "AuthenticationError",
    "Secret",
    "SecretClient",
    "SecretList",
    "SecretNotFoundError",
    "VaultError",
    "__version__",
]
