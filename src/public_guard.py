"""Narrow, stateless, read-only HTTP boundary for the public historical service."""
import time
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

API_PATHS = frozenset({"/api/public/status", "/api/public/competitions", "/api/public/model",
                       "/api/public/team", "/api/public/predict", "/api/public/season",
                       "/api/public/league-season", "/api/public/fixtures", "/api/public/fixture-predict", "/api/public/model-lab",
                       "/api/public/score-scenario", "/api/public/knockout", "/api/public/league-simulation", "/api/public/monitoring",
                       "/api/public/team-intelligence"})
PAGE_PATHS = {"/": "index.html", "/predict": "predict.html", "/leagues": "leagues.html",
              **{f"/leagues/{code}": f"league-{code}.html" for code in ("en", "es", "de", "it", "fr")},
              "/champions-league": "champions-league.html", "/tactics": "tactics.html",
              "/tournaments": "tournaments.html", "/teams": "teams.html", "/fixtures": "fixtures.html",
              "/models": "models.html", "/monitoring": "monitoring.html"}
ASSET_PATHS = {"/": "index.html", **{"/"+name: name for name in (
    "index.html", "style.css", "app.js", "prediction.js", "archive.js", "server-prediction.js", "scenario-labs.js", "build-manifest.json")}, **PAGE_PATHS}
HEALTH_PATHS = frozenset({"/healthz", "/readyz"})
GET_PATHS = frozenset(ASSET_PATHS) | API_PATHS | HEALTH_PATHS
MAX_QUERY = 2048
GLOBAL_BUDGET = 300
PEER_BUDGET = 180
MAX_ACTIVE = 8
SIMULATION_PATHS = frozenset({"/api/public/knockout","/api/public/league-simulation"})
SIMULATION_GLOBAL_BUDGET = 20
SIMULATION_PEER_BUDGET = 12
CSP = (b"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       b"connect-src 'self'; base-uri 'none'; object-src 'none'; form-action 'none'; frame-ancestors 'none'")


class PublicGuard:
    def __init__(self, app, *, hosts, origins, hosted=False):
        self.app, self.hosts, self.origins, self.hosted = app, hosts, origins, hosted
        self.active = self.requests = 0
        self.window = time.monotonic()
        self.peers = {}
        self.simulations = 0
        self.simulation_peers = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            return await self.app(scope, receive, send)
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        if scope["type"] != "http":
            return
        method, path = scope["method"], scope["path"]
        peer = (scope.get("client") or (None,))[0]
        headers = {}
        for key, value in scope.get("headers", []):
            headers.setdefault(key.lower(), []).append(value)

        def header(key):
            return (headers.get(key) or [None])[0]

        async def secured(message):
            if message["type"] == "http.response.start":
                policy = [(b"content-security-policy", CSP), (b"x-content-type-options", b"nosniff"),
                          (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer"),
                          (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                          (b"cross-origin-resource-policy", b"same-origin"), (b"cache-control", b"no-store")]
                if self.hosted:
                    policy.append((b"strict-transport-security", b"max-age=31536000"))
                keys = {key for key, _ in policy}
                message = {**message, "headers": [(k,v) for k,v in message.get("headers", []) if k.lower() not in keys] + policy}
            await send(message)

        async def reject(code, message, extra=None):
            return await JSONResponse({"detail":message}, status_code=code, headers=extra)(scope, receive, secured)

        for key in (b"host", b"origin", b"referer", b"sec-fetch-site", b"content-length", b"transfer-encoding", b"content-encoding"):
            if len(headers.get(key, [])) > 1:
                return await reject(400, "Ambiguous request headers.")
        # Forwarded headers are deliberately ignored. All proper Render health
        # checks use the configured external hostname, not an arbitrary host.
        if header(b"host") not in self.hosts or (not self.hosted and peer not in ("127.0.0.1", "::1")):
            return await reject(403, "Invalid public service host or local peer.")
        if method not in ("GET", "HEAD") or path not in GET_PATHS or (method == "HEAD" and path in API_PATHS):
            return await reject(403, "Route or method is not available in the historical service.")
        if header(b"content-length") not in (None,b"0") or header(b"transfer-encoding") is not None or header(b"content-encoding") not in (None,b"identity"):
            return await reject(400, "Request bodies are not accepted.")
        query = scope.get("query_string", b"")
        if len(query)>MAX_QUERY:
            return await reject(414, "Query is too large.")
        if path in API_PATHS:
            if header(b"sec-fetch-site") not in (None,b"none",b"same-origin"):
                return await reject(403, "Cross-origin API requests are not permitted.")
            origin = header(b"origin")
            if origin is None and header(b"referer") is not None:
                try:
                    ref = urlsplit(header(b"referer"))
                    origin = ref.scheme+b"://"+ref.netloc
                except (ValueError, UnicodeError):
                    return await reject(403, "Invalid request origin.")
            if origin is not None and origin not in self.origins:
                return await reject(403, "Cross-origin API requests are not permitted.")
        if path in HEALTH_PATHS:
            return await self.app(scope, receive, secured)
        now = time.monotonic()
        if now-self.window >= 60:
            self.window, self.requests = now, 0
            self.peers.clear()
            self.simulations=0;self.simulation_peers.clear()
        if self.requests >= GLOBAL_BUDGET or self.peers.get(peer,0) >= PEER_BUDGET:
            return await reject(429, "Request budget reached.", {"Retry-After":"60"})
        if self.active >= MAX_ACTIVE:
            return await reject(503, "Service is busy.", {"Retry-After":"5"})
        if path in SIMULATION_PATHS:
            if self.simulations>=SIMULATION_GLOBAL_BUDGET or self.simulation_peers.get(peer,0)>=SIMULATION_PEER_BUDGET:
                return await reject(429,"Simulation request budget reached.",{"Retry-After":"60"})
            self.simulations+=1
            self.simulation_peers[peer]=self.simulation_peers.get(peer,0)+1
        self.requests += 1
        self.peers[peer] = self.peers.get(peer,0)+1
        self.active += 1
        try:
            return await self.app(scope, receive, secured)
        finally:
            self.active -= 1
