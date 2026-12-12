"""Only the configured Nginx peer can supply the normalized client address."""
from ipaddress import ip_address, ip_network

from starlette.requests import Request

from core.config import settings

_TRUSTED = tuple(ip_network(value, strict=False) for value in settings.trusted_proxies)


def get_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "unknown"
    try:
        direct = ip_address(peer)
    except ValueError:
        return peer
    if any(direct in network for network in _TRUSTED):
        try:
            return str(ip_address(request.headers.get("x-real-ip", "")))
        except ValueError:
            pass
    return str(direct)
