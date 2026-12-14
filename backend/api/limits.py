"""Bound HTTP work per process, including requests arriving via a shared tunnel."""

import asyncio
import base64
import os
import secrets
import time
from collections import deque

from fastapi.responses import JSONResponse
from starlette.datastructures import Headers

MAX_BODY = 1_048_576
TIMEOUT = 120
RATE = 30


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.starts = deque()
        self.running = set()
        password = os.environ.get("PLATEX_SHARE_PASSWORD")
        self.auth = b"Basic " + base64.b64encode(f"platex:{password}".encode()) if password else None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)

        async def reject(code, detail, **extra):
            await JSONResponse({"detail": detail}, status_code=code, headers=extra)(scope, receive, send)

        if self.auth and not secrets.compare_digest(headers.get("authorization", "").encode(), self.auth):
            return await reject(401, "Sign in to PlateX.", **{"WWW-Authenticate": 'Basic realm="PlateX"'})
        path = scope["path"]
        if not path.startswith("/api/") or scope["method"] == "OPTIONS":
            return await self.app(scope, receive, send)
        try:
            size = int(headers.get("content-length", "0"))
        except ValueError:
            return await reject(400, "Invalid Content-Length.")
        if size > MAX_BODY:
            return await reject(413, "Request exceeds 1 MiB.")
        body = bytearray()
        read_deadline = time.monotonic() + 10
        try:
            while True:
                chunk = await asyncio.wait_for(receive(), timeout=read_deadline - time.monotonic())
                if chunk["type"] == "http.disconnect":
                    return
                body.extend(chunk.get("body", b""))
                if len(body) > MAX_BODY:
                    return await reject(413, "Request exceeds 1 MiB.")
                if not chunk.get("more_body"):
                    break
        except asyncio.TimeoutError:
            return await reject(408, "Request body timed out.")

        async def replay():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        costly = path.startswith(
            (
                "/api/solve",
                "/api/validation",
                "/api/irc/solve",
                "/api/irc/sweep",
                "/api/irc/flexible/layered-elastic",
            )
        )
        if not costly:
            return await self.app(scope, replay, send)
        now = time.monotonic()
        while self.starts and now - self.starts[0] >= 60:
            self.starts.popleft()
        if len(self.starts) >= RATE or len(self.running) >= 2:
            return await reject(429, "Analysis capacity reached. Retry shortly.", **{"Retry-After": "10"})
        self.starts.append(now)
        messages = []

        async def collect(message):
            messages.append(message)

        # A native solve can outlive the HTTP deadline. Keep its slot occupied
        # until the worker actually exits and never send a late second response.
        task = asyncio.create_task(self.app(scope, replay, collect))
        self.running.add(task)
        task.add_done_callback(self.running.discard)
        completed, _ = await asyncio.wait({task}, timeout=TIMEOUT)
        if not completed:
            task.add_done_callback(lambda t: None if t.cancelled() else t.exception())
            return await reject(504, "Analysis exceeded its response deadline.")
        task.result()
        for message in messages:
            await send(message)
