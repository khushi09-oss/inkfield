"""There is no login, so only this computer may use the API."""

import ipaddress

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from inkfield.api.documents import UPLOAD_PATH
from inkfield.domain.documents import EXTENSIONS

# Used with Starlette's TrustedHostMiddleware to stop DNS rebinding.
LOCAL_HOSTS = ["localhost", "127.0.0.1"]
_WITH_BODY = {"POST", "PUT", "PATCH"}


class LocalOnly:
    """Refuse other computers, and bodies that are not of the expected content type."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":  # There are no websocket endpoints.
            await send({"type": "websocket.close"})
            return
        if scope["type"] == "http":
            if not _is_this_computer(scope.get("client")):
                await _refuse(403, "Only this computer may use the API.")(scope, receive, send)
                return
            content_type = Headers(scope=scope).get("content-type", "")
            media_type = content_type.split(";")[0].strip().lower()
            upload = scope["method"] == "POST" and scope["path"] == UPLOAD_PATH
            # None of these can be sent by another website without permission (CORS).
            accepted = set(EXTENSIONS) if upload else {"application/json"}
            if scope["method"] in _WITH_BODY and media_type not in accepted:
                detail = f"Send one of: {', '.join(sorted(accepted))}."
                await _refuse(415, detail)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _refuse(status_code: int, detail: str) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status_code)


def _is_this_computer(client: tuple[str, int] | None) -> bool:
    if client is None:
        return False
    try:
        address = ipaddress.ip_address(client[0])
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return bool((mapped or address).is_loopback)
