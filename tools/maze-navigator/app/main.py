import time
from collections import defaultdict, deque

from fastapi import FastAPI, Request
from fastapi.responses import PlainTextResponse

from app import db
from app.api import router

db.init()
app = FastAPI(title="Maze Navigator", version="0.1.0")

RATE_LIMIT = 50  # requests per second
rate_limit_enabled = True
_request_times: dict[str, deque] = defaultdict(deque)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    if not rate_limit_enabled:
        return await call_next(request)

    # Extract token from path (e.g. /action/{token} or /start/{token})
    parts = request.url.path.strip("/").split("/")
    if len(parts) >= 2:
        token = parts[1]
    else:
        return await call_next(request)

    now = time.monotonic()
    times = _request_times[token]

    # Discard entries older than 1 second
    while times and now - times[0] > 1.0:
        times.popleft()

    if len(times) >= RATE_LIMIT:
        return PlainTextResponse("Rate limit exceeded. Max 50 requests per second.", status_code=429)

    times.append(now)
    return await call_next(request)


app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok"}
