from asyncio import timeout
from threading import BoundedSemaphore

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.services.policy import MAX_PDF_BYTES

PDF_UPLOAD_PATH = "/api/v1/policy/documents"
UPLOAD_BODY_BYTES = MAX_PDF_BYTES + 64 * 1024
JSON_BODY_BYTES = 32 * 1024 * 1024
MAX_ACTIVE_REQUESTS = 8
BODY_TIMEOUT_SECONDS = 15


class RequestLimits:
    def __init__(self, app: ASGIApp):
        self.app = app
        self.slots = BoundedSemaphore(MAX_ACTIVE_REQUESTS)

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if not self.slots.acquire(blocking=False):
            await JSONResponse({"detail": "Too many active requests"}, status_code=503,
                               headers={"Retry-After": "1"})(scope, receive, send)
            return
        try:
            if scope["method"] == "POST":
                await self.handle_post(scope, receive, send)
            else:
                await self.app(scope, receive, send)
        finally:
            self.slots.release()

    async def handle_post(self, scope: Scope, receive: Receive, send: Send):
        is_upload = scope["path"].rstrip("/") == PDF_UPLOAD_PATH
        limit = UPLOAD_BODY_BYTES if is_upload else JSON_BODY_BYTES
        lengths = [value for name, value in scope["headers"] if name == b"content-length"]
        if lengths and (len(lengths) != 1 or not lengths[0].isdigit() or len(lengths[0]) > 19):
            await JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)(scope, receive, send)
            return
        if lengths and int(lengths[0]) > limit:
            await JSONResponse({"detail": "Request body too large"}, status_code=413)(scope, receive, send)
            return

        body = bytearray()
        oversized = False
        try:
            async with timeout(BODY_TIMEOUT_SECONDS):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    chunk = message.get("body", b"")
                    if len(body) + len(chunk) > limit:
                        oversized = True
                        break
                    body.extend(chunk)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await JSONResponse({"detail": "Request body timed out"}, status_code=408)(scope, receive, send)
            return
        if oversized:
            await JSONResponse({"detail": "Request body too large"}, status_code=413)(scope, receive, send)
            return

        async def replay():
            nonlocal body
            if body is None:
                return await receive()
            data = bytes(body)
            body = None
            return {"type": "http.request", "body": data}

        await self.app(scope, replay, send)
