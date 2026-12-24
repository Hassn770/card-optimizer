"""Turns away a request much larger than any page of ours sends.

The server reads a request into memory before it looks at what is in it. The
free server has 512 MB, so without a limit one visitor could stop the site by
sending it a few hundred megabytes.
"""

from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# The largest real request: a browser bringing 5,000 purchases into an account
# (accounts.MAX_PURCHASES), about 1.1 MB.
MAX_BYTES = 2_000_000


class BodyLimit:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        received = 0

        async def receive_and_count() -> Message:
            # Counted as it arrives: the size a request states can be missing.
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > MAX_BYTES:
                raise HTTPException(status_code=413, detail="الطلب أكبر من اللازم.")
            return message

        await self.app(scope, receive_and_count, send)
