"""Small HTTP/download helpers built on requests."""

from __future__ import annotations

import hashlib
import ipaddress
import time
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

# Only these official hosts may ever be contacted. No CDNs, no mod hosts,
# no keyword/substring matching — NeoForge stays removed per user decision.
ALLOWED_DOMAINS = (
    "mojang.com",
    "minecraft.net",
    "fabricmc.net",
    "minecraftforge.net",
    "login.microsoftonline.com",
    "user.auth.xboxlive.com",
    "xsts.auth.xboxlive.com",
    "api.minecraftservices.com",
)


def host_allowed(host: str) -> bool:
    """Exact domain or subdomain of an official host only."""
    if not host:
        return False
    host = host.strip().lower().rstrip(".")
    if not host or " " in host or "@" in host or "xn--" in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        pass
    if host in ("localhost", "0.0.0.0", "::1") or host.startswith("169.254."):
        return False
    return any(host == domain or host.endswith("." + domain) for domain in ALLOWED_DOMAINS)


def url_allowed(url: str) -> bool:
    """Validate scheme and host of a URL. HTTPS + official host only."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme.lower() != "https":
        return False
    if parts.username or parts.password:
        return False
    return host_allowed(parts.hostname or "")


class MojangOnlyAdapter(HTTPAdapter):
    """Refuse any request whose URL/scheme/host is not officially allowed.

    requests routes every redirect through ``send`` again, so each hop is checked.
    """

    def send(self, request, **kwargs):
        if not url_allowed(request.url):
            raise requests.exceptions.InvalidURL(
                f"Blocked non-allowed URL: {request.url}"
            )
        return super().send(request, **kwargs)


SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "MiniLauncher/0.1"})
_retry_strategy = Retry(
    total=3,
    backoff_factor=0.5,
    status_forcelist=[429, 500, 502, 503, 504],
    raise_on_status=False,
)
_adapter = MojangOnlyAdapter(max_retries=_retry_strategy, pool_connections=30, pool_maxsize=30)
SESSION.mount("https://", _adapter)
SESSION.mount("http://", _adapter)

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
# Backup official endpoint (same host family, still inside the allowlist).
MANIFEST_URLS = (MANIFEST_URL, "https://launchermeta.mojang.com/mc/game/version_manifest_v2.json")
RESOURCES_URL = "https://resources.download.minecraft.net"


def friendly_error(error: Exception) -> str:
    """Turn a raw DNS/connection error into an actionable message."""
    text = str(error)
    lowered = text.lower()
    if any(
        marker in lowered
        for marker in (
            "getaddrinfo",
            "name resolution",
            "name or service not known",
            "errno 11001",
            "temporary failure in name resolution",
        )
    ):
        return (
            "DNS / network unavailable — Mojang's server could not be resolved.\n"
            "Check your internet connection, VPN/proxy, or try DNS 1.1.1.1 / 8.8.8.8."
        )
    if "max retries" in lowered or "connection" in lowered:
        return (
            "Could not reach Mojang's server. Check your internet connection "
            "or firewall, then press Refresh."
        )
    return text


def get_json(url: str, timeout: int = 30) -> dict:
    response = SESSION.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def get_text(url: str, timeout: int = 30) -> str:
    response = SESSION.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text


def sha1_of(path: Path) -> str:
    digest = hashlib.sha1()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(
    url: str,
    dest: Path,
    sha1: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    timeout: int = 60,
    max_retries: int = 3,
) -> bool:
    """Download *url* into *dest* with automatic retries and SHA-1 verification.

    Returns True if a new copy was written, False if a valid cached one existed.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and (not sha1 or sha1_of(dest) == sha1):
        return False

    tmp = dest.with_name(dest.name + ".part")
    last_error: Exception | None = None

    for attempt in range(max_retries):
        tmp.unlink(missing_ok=True)
        try:
            connect_timeout = min(15, timeout)
            with SESSION.get(
                url, stream=True, timeout=(connect_timeout, timeout)
            ) as response:
                response.raise_for_status()
                total = int(response.headers.get("Content-Length") or 0)
                done = 0
                with tmp.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1 << 16):
                        if not chunk:
                            continue
                        handle.write(chunk)
                        done += len(chunk)
                        if on_progress:
                            on_progress(done, total)

            if sha1 and sha1_of(tmp) != sha1:
                tmp.unlink(missing_ok=True)
                raise IOError(f"SHA1 mismatch while downloading {dest.name}")

            tmp.replace(dest)
            return True
        except Exception as error:
            last_error = error
            tmp.unlink(missing_ok=True)
            if attempt < max_retries - 1:
                time.sleep(0.5 * (attempt + 1))
            else:
                break

    if last_error:
        raise last_error
    return False
