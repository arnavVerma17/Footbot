"""Explicit local/demo profiles and bounded historical-only demo requests."""
import asyncio
import os
import time

from starlette.responses import JSONResponse


DEMO_GET = frozenset({
    "/", "/healthz", "/readyz", "/api/health", "/api/overview", "/api/leagues",
    "/api/teams", "/api/elo-rankings", "/api/team-profile", "/api/h2h", "/api/metrics",
    "/api/backtest", "/api/phase3", "/api/phase4", "/api/phase5", "/api/phase6",
    "/api/monitoring", "/api/champions-league", "/api/champions-league/season",
    "/api/champions-league/tournament/options", "/api/champions-league/league-stage/options",
    "/api/tactical/options",
})
DEMO_POST = frozenset({
    "/api/predict", "/api/champions-league/predict", "/api/champions-league/tournament",
    "/api/champions-league/league-stage", "/api/tactical/analyze",
})
MAX_BODY_BYTES = 16_384
MAX_QUERY_BYTES = 2_048
DEMO_CONCURRENT = 4
DEMO_REQUESTS_PER_MINUTE = 240


def mode_from_env(env=None):
    env = os.environ if env is None else env
    mode = env.get("FOOTBOT_MODE", "local").strip().lower()
    if mode not in ("local", "demo"):
        raise ValueError("FOOTBOT_MODE must be local or demo")
    return mode


def launch_config(env=None):
    env = os.environ if env is None else env
    mode = mode_from_env(env)
    host = env.get("FOOTBOT_HOST", "127.0.0.1")
    if mode == "local" and host != "127.0.0.1":
        raise ValueError("Local mode must bind to 127.0.0.1; use demo mode for a non-loopback listener")
    if host not in ("127.0.0.1", "0.0.0.0"):
        raise ValueError("FOOTBOT_HOST must be 127.0.0.1 or 0.0.0.0")
    try:
        port = int(env.get("FOOTBOT_PORT", env.get("PORT", "8000")))
    except (ValueError, TypeError):
        raise ValueError("FOOTBOT_PORT must be a valid TCP port") from None
    if not 1 <= port <= 65535:
        raise ValueError("FOOTBOT_PORT must be a valid TCP port")
    if mode == "local" and port != 8000:
        raise ValueError("Local mode uses port 8000; choose a different port in demo mode")
    return mode, host, port


def request_mode(scope):
    state = getattr(scope.get("app"), "state", None)
    return getattr(state, "deployment_mode", None) or mode_from_env()


class DemoGuard:
    """An allowlist, not authentication; limits are process-global, not a WAF."""
    def __init__(self, app):
        self.app = app
        self.active = 0
        self.window_start = time.monotonic()
        self.requests = 0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        mode = request_mode(scope)
        if mode != "demo":
            # Defense in depth against accidental external binding and browser DNS
            # rebinding. The private cache is never a cross-origin/public API.
            path = scope["path"]
            private = any(path == p or path.startswith(p+"/") for p in ("/api/live", "/api/pipeline", "/api/fixtures"))
            if private:
                peer = (scope.get("client") or (None,))[0]
                origin = next((v for k,v in scope.get("headers", []) if k.lower()==b"origin"), None)
                host = next((v for k,v in scope.get("headers", []) if k.lower()==b"host"), None)
                if (peer not in ("127.0.0.1", "::1") or
                    host not in (None, b"127.0.0.1", b"127.0.0.1:8000", b"localhost", b"localhost:8000") or
                    origin not in (None, b"http://127.0.0.1:8000", b"http://localhost:8000")):
                    return await JSONResponse({"detail":"Private fixture resources are restricted to the local dashboard."},status_code=403)(scope,receive,send)
            return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]

        async def secured_send(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"),
                ])
                if path.startswith("/api/") or path in ("/", "/healthz", "/readyz"):
                    headers = [(k, v) for k, v in headers if k.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        async def reject(code, detail, headers=None):
            await JSONResponse({"detail": detail}, status_code=code, headers=headers)(scope, receive, secured_send)

        allowed = (method in ("GET", "HEAD") and (path in DEMO_GET or path.startswith("/static/"))) or (method == "POST" and path in DEMO_POST)
        if not allowed:
            return await reject(403, "Only historical analytics are available in demo mode.")
        if len(scope.get("query_string", b"")) > MAX_QUERY_BYTES:
            return await reject(414, "Query is too large.")
        # Static assets and health probes should not consume analytical capacity.
        if not path.startswith("/api/"):
            return await self.app(scope, receive, secured_send)
        now = time.monotonic()
        if now - self.window_start >= 60:
            self.window_start, self.requests = now, 0
        if self.requests >= DEMO_REQUESTS_PER_MINUTE:
            return await reject(429, "Demo request budget reached. Try again shortly.", {"Retry-After": "60"})
        if self.active >= DEMO_CONCURRENT:
            return await reject(503, "Demo is busy. Try again shortly.", {"Retry-After": "5"})
        self.requests += 1
        self.active += 1
        try:
            if method == "POST":
                chunks, total = [], 0
                for key, value in scope.get("headers", []):
                    if key.lower() == b"content-length":
                        try:
                            length = int(value)
                        except ValueError:
                            return await reject(400, "Invalid content length.")
                        if length < 0 or length > MAX_BODY_BYTES:
                            return await reject(413, "Request body is too large.")
                try:
                    async with asyncio.timeout(10):
                        while True:
                            message = await receive()
                            if message["type"] == "http.disconnect":
                                return
                            chunk = message.get("body", b"")
                            total += len(chunk)
                            if total > MAX_BODY_BYTES or len(chunks) >= 1024:
                                return await reject(413, "Request body is too large.")
                            chunks.append(chunk)
                            if not message.get("more_body", False):
                                break
                except TimeoutError:
                    return await reject(408, "Timed out receiving the request body.")
                body = b"".join(chunks)
                delivered = False

                async def buffered_receive():
                    nonlocal delivered
                    if not delivered:
                        delivered = True
                        return {"type": "http.request", "body": body, "more_body": False}
                    return await receive()

                return await self.app(scope, buffered_receive, secured_send)
            return await self.app(scope, receive, secured_send)
        finally:
            self.active -= 1
