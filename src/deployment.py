"""Explicit local/demo profiles and bounded historical-only demo requests."""
import asyncio
import os
import time
from urllib.parse import urlsplit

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
LOCAL_GET = DEMO_GET | frozenset({
    "/openapi.json", "/api/live", "/api/live/ledger/export", "/api/fixtures",
    "/api/fixtures/template", "/api/fixtures/ledger/export", "/api/pipeline",
    "/api/pipeline/export", "/api/pipeline/readiness", "/api/pipeline/readiness/export",
})
LOCAL_POST = DEMO_POST | frozenset({
    "/api/live/sync", "/api/live/predict", "/api/fixtures/import",
    "/api/fixtures/predict", "/api/fixtures/sync",
})
STATIC_ASSETS = frozenset("/static/" + name for name in (
    "style.css", "app.js", "phase5.js", "phase6.js", "phase7.js", "ucl.js",
    "tournament.js", "league-stage.js", "tactical.js", "live.js", "pipeline.js", "readiness.js",
))
LOCAL_HOSTS = frozenset({b"127.0.0.1", b"127.0.0.1:8000", b"localhost", b"localhost:8000"})
LOCAL_ORIGINS = frozenset({b"http://127.0.0.1:8000", b"http://localhost:8000"})
SYNC_PATHS = frozenset({"/api/live/sync", "/api/fixtures/sync"})
SIMULATION_PATHS = frozenset({"/api/champions-league/tournament", "/api/champions-league/league-stage"})
MAX_BODY_BYTES = 16_384
MAX_IMPORT_BODY_BYTES = 4_194_304
MAX_QUERY_BYTES = 2_048
DEMO_CONCURRENT = 4
DEMO_REQUESTS_PER_MINUTE = 240
DEMO_CLIENT_REQUESTS_PER_MINUTE = 90
DEMO_CLIENT_SIMULATIONS_PER_MINUTE = 6
DEMO_SIMULATIONS_PER_MINUTE = 24
LOCAL_REQUESTS_PER_MINUTE = 360
LOCAL_CONCURRENT = 6
PROVIDER_HTTP_GAP_SECONDS = 60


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
    """Fail-closed route lists and bounded HTTP requests in both profiles.

    Local is a single-owner, loopback-only tool, not multi-user authentication.
    Demo uses the actual transport peer; never trusts forwarding headers.
    Budgets and sync pacing are per process, not an edge or distributed WAF.
    """
    def __init__(self, app):
        self.app = app
        self.active = 0
        self.window_start = time.monotonic()
        self.requests = 0
        self.client_requests = {}
        self.simulations = 0
        self.client_simulations = {}
        self.sync_active = False
        self.sync_not_before = 0.0

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        mode = request_mode(scope)
        demo = mode == "demo"
        method, path = scope["method"], scope["path"]
        peer = (scope.get("client") or (None,))[0]
        headers = {}
        for key, value in scope.get("headers", []):
            headers.setdefault(key.lower(), []).append(value)

        def header(name):
            return (headers.get(name) or [None])[0]

        async def secured_send(message):
            if message["type"] == "http.response.start":
                policy = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"cross-origin-resource-policy", b"same-origin"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self'; script-src-attr 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"),
                ]
                if path not in STATIC_ASSETS:
                    policy.append((b"cache-control", b"no-store"))
                keys = {k for k, _ in policy}
                response_headers = [(k,v) for k,v in message.get("headers", []) if k.lower() not in keys]
                message = {**message, "headers": response_headers + policy}
            await send(message)

        async def reject(code, detail, extra=None):
            await JSONResponse({"detail": detail}, status_code=code, headers=extra)(scope, receive, secured_send)

        for name in (b"host", b"origin", b"referer", b"sec-fetch-site", b"content-type", b"content-length", b"content-encoding"):
            if len(headers.get(name, [])) > 1:
                return await reject(400, "Ambiguous request headers.")

        if not demo:
            # Check *all* local paths, including the UCL overview, API schema,
            # and static resources. Missing/foreign Host fails closed.
            if peer not in ("127.0.0.1", "::1") or header(b"host") not in LOCAL_HOSTS:
                return await reject(403, "Local mode is restricted to the loopback dashboard.")

        if path.startswith("/api/"):
            site = header(b"sec-fetch-site")
            if site not in (None, b"none", b"same-origin"):
                return await reject(403, "Cross-origin API requests are not permitted.")
            if not demo:
                origin = header(b"origin")
                if origin is not None and origin not in LOCAL_ORIGINS:
                    return await reject(403, "Cross-origin API requests are not permitted.")
                if origin is None and header(b"referer") is not None:
                    try:
                        ref = urlsplit(header(b"referer"))
                        ref_origin = ref.scheme + b"://" + ref.netloc
                    except (ValueError, UnicodeError):
                        return await reject(403, "Invalid request origin.")
                    if ref_origin not in LOCAL_ORIGINS:
                        return await reject(403, "Cross-origin API requests are not permitted.")

        get_paths, post_paths = (DEMO_GET, DEMO_POST) if demo else (LOCAL_GET, LOCAL_POST)
        allowed = (method in ("GET", "HEAD") and (path in get_paths or path in STATIC_ASSETS)) or (method == "POST" and path in post_paths)
        if not allowed:
            return await reject(403, "Only historical analytics are available in demo mode." if demo else "This route is not available in local mode.")
        if len(scope.get("query_string", b"")) > MAX_QUERY_BYTES:
            return await reject(414, "Query is too large.")
        # Static assets and deliberately cheap health probes are not charged.
        if not path.startswith("/api/"):
            return await self.app(scope, receive, secured_send)
        now = time.monotonic()
        if now - self.window_start >= 60:
            self.window_start, self.requests = now, 0
            self.client_requests.clear()
            self.simulations = 0
            self.client_simulations.clear()
        budget = DEMO_REQUESTS_PER_MINUTE if demo else LOCAL_REQUESTS_PER_MINUTE
        if self.requests >= budget:
            return await reject(429, "Request budget reached. Try again shortly.", {"Retry-After": "60"})
        if demo and self.client_requests.get(peer, 0) >= DEMO_CLIENT_REQUESTS_PER_MINUTE:
            return await reject(429, "Client request budget reached. Try again shortly.", {"Retry-After": "60"})
        if self.active >= (DEMO_CONCURRENT if demo else LOCAL_CONCURRENT):
            return await reject(503, "Engine is busy. Try again shortly.", {"Retry-After": "5"})
        expensive = demo and method == "POST" and path in SIMULATION_PATHS
        if expensive and (self.simulations >= DEMO_SIMULATIONS_PER_MINUTE or self.client_simulations.get(peer,0) >= DEMO_CLIENT_SIMULATIONS_PER_MINUTE):
            return await reject(429, "Tournament simulation budget reached. Try again shortly.", {"Retry-After": "60"})
        self.requests += 1
        if demo:
            self.client_requests[peer] = self.client_requests.get(peer,0) + 1
        if expensive:
            self.simulations += 1
            self.client_simulations[peer] = self.client_simulations.get(peer,0) + 1
        self.active += 1
        owns_sync = False
        try:
            if method == "POST":
                limit = MAX_IMPORT_BODY_BYTES if not demo and path == "/api/fixtures/import" else MAX_BODY_BYTES
                length = header(b"content-length")
                if length is not None:
                    if not length.isdigit() or len(length)>10:
                        return await reject(400, "Invalid content length.")
                    if int(length)>limit:
                        return await reject(413, "Request body is too large.")
                content_type = (header(b"content-type") or b"").split(b";",1)[0].strip().lower()
                if content_type != b"application/json" or header(b"content-encoding") not in (None,b"identity"):
                    return await reject(415, "Use an uncompressed application/json request.")
                chunks, total = [], 0
                try:
                    async with asyncio.timeout(10):
                        while True:
                            message = await receive()
                            if message["type"] == "http.disconnect":
                                return
                            chunk = message.get("body", b"")
                            total += len(chunk)
                            if total > limit or len(chunks) >= 1024:
                                return await reject(413, "Request body is too large.")
                            chunks.append(chunk)
                            if not message.get("more_body", False):
                                break
                except TimeoutError:
                    return await reject(408, "Timed out receiving the request body.")
                if length is not None and int(length) != total:
                    return await reject(400, "Content length did not match the request body.")
                body = b"".join(chunks)
                # Serialize and pace both private HTTP sync paths, independently
                # of the Live Center's existing persistent scheduler backoff.
                if not demo and path in SYNC_PATHS:
                    now = time.monotonic()
                    if self.sync_active or now < self.sync_not_before:
                        retry = max(1, int(self.sync_not_before-now+1)) if not self.sync_active else PROVIDER_HTTP_GAP_SECONDS
                        return await reject(429, "Provider synchronization is paced; wait before trying again.", {"Retry-After": str(retry)})
                    self.sync_active = owns_sync = True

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
            if owns_sync:
                self.sync_active = False
                self.sync_not_before = time.monotonic() + PROVIDER_HTTP_GAP_SECONDS
            self.active -= 1
