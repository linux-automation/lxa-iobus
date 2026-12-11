import json

from aiohttp import ClientConnectionResetError
from aiohttp.web import StreamResponse


class MaybeJsonEventStream:
    """Serve a single JSON response or an event stream based on user request

    If the user sent a normal GET request: respond with a single JSON response.
    If the user connected via `new EventSource` respond with an event stream
    of one JSON line each.

    This de-duplicates messages that encode to the same JSON to reduce network
    traffic.
    """

    def __init__(self, request, headers=None):
        accept = request.headers.get("Accept")
        self.event_stream = accept == "text/event-stream"
        self.prev_data = None
        self.response = StreamResponse()
        self.request = request

        if headers:
            self.response.headers.update(headers)

        if self.event_stream:
            self.response.content_type = "text/event-stream"
            self.response.headers["Cache-Control"] = "no-cache"
            self.response.headers["Connection"] = "keep-alive"
            self.response.headers["X-Accel-Buffering"] = "no"
        else:
            self.response.content_type = "application/json"

    async def push(self, message):
        if not self.response.prepared:
            await self.response.prepare(self.request)

        data = json.dumps(message).encode()

        if data == self.prev_data:
            return False

        self.prev_data = data

        if self.event_stream:
            data = b"data: " + data + b"\n\n"

        try:
            await self.response.write(data)
        except ClientConnectionResetError:
            return True

        return not self.event_stream
