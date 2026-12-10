import logging
from urllib.parse import urlsplit

from aiohttp.web import HTTPForbidden, middleware

# Share the server's logger name, so rejection warnings keep their familiar prefix.
logger = logging.getLogger("LXAIOBusServer")


def _is_same_site(origin, host):
    """True if the Origin and Host header values share the same host and port.

    The hostname comparison is case-insensitive and IPv6 brackets are
    stripped. The scheme is ignored so the check keeps working behind a
    TLS-terminating reverse proxy (a browser Origin would be https://
    while the Host header stays unchanged). A missing port stays None on
    both sides instead of assuming a scheme default, so "https://host"
    compares equal to a Host header of "host".

    Anything unparsable fails closed.
    """
    if not host:
        return False

    try:
        origin_url = urlsplit(origin)
        host_url = urlsplit(f"//{host}")
        return (origin_url.hostname, origin_url.port) == (host_url.hostname, host_url.port)
    except ValueError:
        return False


@middleware
async def same_origin_middleware(request, handler):
    """Reject cross-site state-changing requests (CSRF / drive-by).

    The server intentionally ships without authentication, so the relevant
    attack is a web page the operator visits issuing cross-site POSTs
    against the local server and thereby driving pins, firmware updates
    and raw SDO writes.

    All methods except GET, HEAD and OPTIONS are considered state-changing.
    Browsers always send an Origin header on such requests. For legitimate
    requests it is derived from the same URL as the Host header, so host
    and port must match. A mismatching or unparsable Origin is rejected.

    Requests without an Origin header did not come from a browser (curl,
    labgrid, ...) and are allowed, so the plain REST API keeps working for
    automation clients.

    Known limitation: a DNS-rebinding domain that mirrors the Host header
    defeats this check.
    """
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("Origin")

        if origin is not None and not _is_same_site(origin, request.host):
            logger.warning(
                "rejected cross-site %s request with Origin %r",
                request.method,
                origin,
            )
            raise HTTPForbidden(text="Cross-origin request rejected\n")

    return await handler(request)
