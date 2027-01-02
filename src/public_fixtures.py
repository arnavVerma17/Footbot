"""Opt-in, read-only upcoming fixture feed with bounded server-side caching.

Never supplies feature state. A separate read-only archive model can link a
cached schedule row; its probabilities do not use provider results. No raw responses,
arbitrary endpoints, client-driven upstream requests, disk cache, or credential logs.
"""
import asyncio
import http.client
import json
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

COMPETITIONS = {"ucl":"CL", "en":"PL", "es":"PD", "de":"BL1", "it":"SA", "fr":"FL1"}
PROVIDER = "api.football-data.org"
DOMAIN = "footbot-historical.onrender.com"
REFRESH_SECONDS = 900
EXPIRE_SECONDS = 3600
WINDOW_DAYS = 7
MAX_BYTES = 512 * 1024
MAX_MATCHES = 100
ATTRIBUTION = "Football data provided by the Football-Data.org API"


class RateLimited(Exception):
    def __init__(self, delay=REFRESH_SECONDS):
        self.delay = max(REFRESH_SECONDS, delay)
        super().__init__("Provider request limit reached")


def utc_now():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def name(team):
    value = team["name"]
    if not isinstance(value, str) or not 1 <= len(value) <= 100 or not value.strip() or any(unicodedata.category(c).startswith("C") for c in value):
        raise ValueError("Invalid provider club")
    return value


def decode_matches(raw, code, observed):
    """Fail closed per competition on invalid coverage/schema; null teams skipped."""
    data = json.loads(raw)
    rows = data["matches"]
    expected = COMPETITIONS[code]
    if (not isinstance(rows, list) or len(rows) >= MAX_MATCHES or data["resultSet"]["count"] != len(rows)):
        raise ValueError("Incomplete provider fixture response")
    if data["competition"]["code"] != expected:
        raise ValueError("Wrong provider competition")
    result, seen = [], set()
    end = datetime.combine(observed.date()+timedelta(days=WINDOW_DAYS), datetime.min.time(), tzinfo=timezone.utc)
    for row in rows:
        ident = row["id"]
        if type(ident) is not int or not 0 < ident <= 2**53-1 or ident in seen:
            raise ValueError("Invalid provider fixture identity")
        seen.add(ident)
        if row["status"] not in ("SCHEDULED", "TIMED", "IN_PLAY", "PAUSED", "EXTRA_TIME", "PENALTY_SHOOTOUT",
                                 "FINISHED", "SUSPENDED", "POSTPONED", "CANCELLED", "AWARDED"):
            raise ValueError("Unexpected provider fixture status")
        if row["status"] not in ("SCHEDULED", "TIMED"):
            continue
        when = datetime.fromisoformat(row["utcDate"].replace("Z", "+00:00"))
        if when.tzinfo is None or when.utcoffset() != timedelta(0):
            raise ValueError("Invalid provider fixture timezone")
        if not observed <= when < end:
            continue
        home, away = row["homeTeam"], row["awayTeam"]
        # Undecided participants in future knockout rounds are not predictions.
        if home.get("name") is None or away.get("name") is None:
            continue
        h, a = name(home), name(away)
        if h == a:
            raise ValueError("Identical provider clubs")
        result.append({"id":ident,"kickoff_utc":stamp(when),"home":h,"away":a,"status":row["status"]})
    return sorted(result, key=lambda m:(m["kickoff_utc"],m["id"]))


def fetch_matches(code, token, observed):
    """A fixed HTTPS connection; does not follow redirects or use proxy env vars."""
    params = urlencode({"dateFrom":observed.date().isoformat(),
                        "dateTo":(observed.date()+timedelta(days=WINDOW_DAYS)).isoformat()})
    connection = http.client.HTTPSConnection(PROVIDER, timeout=8)
    try:
        connection.request("GET", f"/v4/competitions/{COMPETITIONS[code]}/matches?{params}",
                           headers={"X-Auth-Token":token,"Accept":"application/json","Accept-Encoding":"identity"})
        response = connection.getresponse()
        if response.status == 429:
            after = response.getheader("Retry-After", "")
            raise RateLimited(int(after) if after.isascii() and after.isdigit() and len(after)<=10 else REFRESH_SECONDS)
        if response.status != 200 or not response.getheader("Content-Type", "").lower().startswith("application/json"):
            raise ValueError("Provider response unavailable")
        body = response.read(MAX_BYTES+1)
        if len(body) > MAX_BYTES:
            raise ValueError("Provider response too large")
        return decode_matches(body, code, observed)
    finally:
        connection.close()


class FixtureFeed:
    def __init__(self, token=None):
        self.enabled = bool(token)
        self._token = token
        self._snapshots = {}
        self._failed = set()

    async def refresh(self, fetch=fetch_matches, clock=utc_now, pace=asyncio.sleep):
        if not self.enabled:
            return
        for code in COMPETITIONS:
            observed = clock()
            try:
                rows = await asyncio.to_thread(fetch, code, self._token, observed)
                self._snapshots[code] = (observed, rows)
                self._failed.discard(code)
            except RateLimited as exc:
                # Stop this cycle globally; avoid quota retry storms.
                self._failed.update(COMPETITIONS)
                return exc.delay
            except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
                self._failed.add(code)
            await pace(2)
        return REFRESH_SECONDS

    async def run(self):
        while self.enabled:
            delay = await self.refresh()
            await asyncio.sleep(delay or REFRESH_SECONDS)

    def view(self, now=None):
        now = utc_now() if now is None else now
        competitions = {}
        for code in COMPETITIONS:
            saved = self._snapshots.get(code)
            observed, rows = saved if saved else (None, [])
            age = (now-observed).total_seconds() if observed else None
            if not self.enabled:
                state = "disabled"
            elif age is None:
                state = "unavailable" if code in self._failed else "waiting"
            elif age >= EXPIRE_SECONDS or age < 0:
                state = "expired"
            elif code in self._failed or age >= REFRESH_SECONDS:
                state = "stale"
            else:
                state = "fresh"
            matches = [m for m in rows if m["kickoff_utc"] > stamp(now)] if state in ("fresh", "stale") else []
            competitions[code] = {"state":state,"observed_at":stamp(observed) if observed else None,"matches":matches}
        return {"enabled":self.enabled,"source":"football-data.org","attribution":ATTRIBUTION,
                "window_days":WINDOW_DAYS,"refresh_minutes":REFRESH_SECONDS//60,"competitions":competitions,
                "scope":"Upcoming fixture schedule only; no live scores, team-state updates or qualification estimates."}
