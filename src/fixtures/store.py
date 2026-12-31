"""Local fixture snapshots and write-once, timestamped pre-match predictions."""
import csv
import hashlib
import io
import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.settings import FIXTURE_DB

LEAGUES = {"PL": "Premier_League", "PD": "La_Liga", "SA": "Serie_A", "BL1": "Bundesliga", "FL1": "Ligue_1", "CL": "Champions_League"}
STATUSES = {"SCHEDULED", "TIMED", "FINISHED", "POSTPONED", "CANCELLED", "SUSPENDED", "IN_PLAY", "PAUSED", "AWARDED"}
CSV_FIELDS = ("fixture_id", "league", "home_team", "away_team", "kickoff_utc", "status", "home_goals", "away_goals")
HORIZON_DAYS = 7
SCHEDULE_MAX_AGE = timedelta(hours=48)
PROB_KEYS = ("away_win", "draw", "home_win")
SOURCE_PROVIDER = "football-data.org"
SOURCE_CSV = "manual_csv"


def utcnow():
    return datetime.now(timezone.utc)


def timestamp(value):
    if not isinstance(value, datetime):
        value = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Kickoff must include an explicit timezone (e.g. UTC Z)")
    return value.astimezone(timezone.utc)


def iso(value):
    return timestamp(value).isoformat(timespec="microseconds")


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(data):
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


def name_key(value):
    return " ".join(str(value).casefold().split())


# Explicit provider-to-historical naming exceptions; no fuzzy team matching.
ALIASES = {
    "Premier_League": {"arsenal fc":"Arsenal", "chelsea fc":"Chelsea", "liverpool fc":"Liverpool",
        "manchester city fc":"Man City", "manchester united fc":"Man United", "newcastle united fc":"Newcastle",
        "tottenham hotspur fc":"Tottenham", "wolverhampton wanderers fc":"Wolves", "brighton & hove albion fc":"Brighton",
        "nottingham forest fc":"Nott'm Forest", "west ham united fc":"West Ham", "afc bournemouth":"Bournemouth",
        "leeds united fc":"Leeds", "sunderland afc":"Sunderland", "ipswich town fc":"Ipswich",
        "leicester city fc":"Leicester", "west bromwich albion fc":"West Brom", "sheffield united fc":"Sheffield United"},
    "La_Liga": {"real madrid cf":"Real Madrid", "fc barcelona":"Barcelona", "atlético de madrid":"Ath Madrid",
        "club atlético de madrid":"Ath Madrid", "athletic club":"Ath Bilbao", "real sociedad de fútbol":"Sociedad",
        "real betis balompié":"Betis", "rc celta de vigo":"Celta", "rcd espanyol de barcelona":"Espanol",
        "rcd mallorca":"Mallorca", "ud las palmas":"Las Palmas", "deportivo alavés":"Alaves",
        "ca osasuna":"Osasuna", "rayo vallecano de madrid":"Vallecano", "real valladolid cf":"Valladolid"},
    "Serie_A": {"fc internazionale milano":"Inter", "ac milan":"Milan", "juventus fc":"Juventus",
        "ssc napoli":"Napoli", "as roma":"Roma", "ss lazio":"Lazio", "atalanta bc":"Atalanta",
        "acf fiorentina":"Fiorentina", "bologna fc 1909":"Bologna", "hellas verona fc":"Verona",
        "udinese calcio":"Udinese", "torino fc":"Torino", "genoa cfc":"Genoa", "parma calcio 1913":"Parma"},
    "Bundesliga": {"fc bayern münchen":"Bayern Munich", "borussia dortmund":"Dortmund",
        "bayer 04 leverkusen":"Leverkusen", "rb leipzig":"RB Leipzig", "eintracht frankfurt":"Ein Frankfurt",
        "vfb stuttgart":"Stuttgart", "sv werder bremen":"Werder Bremen", "vfl wolfsburg":"Wolfsburg",
        "borussia mönchengladbach":"M'gladbach", "1. fc union berlin":"Union Berlin", "sc freiburg":"Freiburg",
        "1. fsv mainz 05":"Mainz", "tsg 1899 hoffenheim":"Hoffenheim", "fc augsburg":"Augsburg",
        "1. fc heidenheim 1846":"Heidenheim", "fc st. pauli":"St Pauli"},
    "Ligue_1": {"paris saint-germain fc":"Paris SG", "olympique de marseille":"Marseille",
        "olympique lyonnais":"Lyon", "as monaco fc":"Monaco", "lille osc":"Lille",
        "ogc nice":"Nice", "stade rennais fc 1901":"Rennes", "rc lens":"Lens", "fc nantes":"Nantes",
        "rc strasbourg alsace":"Strasbourg", "stade brestois 29":"Brest", "toulouse fc":"Toulouse"},
}


def resolve_team(league, names, catalog):
    known = {name_key(n): n for n in catalog.get(league, ())}
    aliases=ALIASES.get(league,{})
    if league=="Champions_League":
        from src.ucl.data import ALIASES as UCL_ALIASES
        aliases={name_key(k):v for k,v in UCL_ALIASES.items()}
    for raw in names:
        key = name_key(raw)
        candidates = [key, name_key(aliases.get(key, ""))]
        for candidate in candidates:
            if candidate in known:
                return known[candidate]
    return None


def clean_fixture(row, source, catalog, now, *, home_names=None, away_names=None):
    league = str(row["league"]).strip()
    if league not in LEAGUES.values():
        raise ValueError(f"Unsupported league: {league}")
    fid = str(row["fixture_id"]).strip()
    home, away = str(row["home_team"]).strip(), str(row["away_team"]).strip()
    if not fid or len(fid) > 100 or not home or not away or len(home)>150 or len(away)>150 or name_key(home)==name_key(away):
        raise ValueError("Fixture ID and two distinct team names are required")
    kickoff = timestamp(row["kickoff_utc"])
    status = str(row["status"]).strip().upper()
    if status not in STATUSES:
        raise ValueError(f"Unsupported fixture status: {status}")
    goals = []
    for key in ("home_goals", "away_goals"):
        raw = row.get(key)
        if raw is None or str(raw).strip()=="":
            goals.append(None)
        else:
            try:
                n = int(str(raw))
                if not 0 <= n <= 99:
                    raise ValueError()
                goals.append(n)
            except ValueError:
                raise ValueError("Goals must be integers from 0 to 99") from None
    if status=="FINISHED":
        if None in goals or kickoff >= now:
            raise ValueError("Finished fixtures require two final scores and a past kickoff")
    elif any(g is not None for g in goals):
        raise ValueError("Scores may only be imported for FINISHED fixtures")
    hc = resolve_team(league, home_names or [home], catalog)
    ac = resolve_team(league, away_names or [away], catalog)
    if hc is not None and hc == ac:
        raise ValueError("Resolved fixture teams must be distinct")
    return {"source":source,"fixture_id":fid,"league":league,"home_team":home,"away_team":away,
            "home_canonical":hc,"away_canonical":ac,"kickoff_utc":iso(kickoff),"status":status,
            "home_goals":goals[0],"away_goals":goals[1]}


def parse_csv(content, catalog, now):
    # The upload is JSON text, never an executable file or saved filename.
    # Enforce bytes after decoding as well as the bounded HTTP envelope.
    try:
        if len(content.encode("utf-8", errors="strict"))>2_000_000:
            raise ValueError("CSV is too large (maximum 2 MB)")
    except UnicodeEncodeError:
        raise ValueError("CSV must contain valid UTF-8 text") from None
    if any((ord(ch)<32 and ch not in "\r\n\t") or ord(ch)==127 or ch=="\ufffd" for ch in content):
        raise ValueError("CSV contains invalid control characters or invalid text")
    try:
        return _parse_csv_rows(content, catalog, now)
    except csv.Error:
        raise ValueError("Malformed CSV: check quoting and field lengths") from None


def _parse_csv_rows(content, catalog, now):
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff"), newline=""), strict=True)
    if reader.fieldnames is None or set(reader.fieldnames)!=set(CSV_FIELDS) or len(reader.fieldnames)!=len(CSV_FIELDS):
        raise ValueError("CSV must contain exactly these columns: "+", ".join(CSV_FIELDS))
    records = []
    for i, row in enumerate(reader, 2):
        if i>5001:
            raise ValueError("Import is limited to 5,000 fixtures")
        try:
            if None in row or any(v is None for v in row.values()):
                raise ValueError("Wrong number of CSV fields")
            if any(any(ord(ch)<32 or ord(ch)==127 for ch in value) for value in row.values()):
                raise ValueError("CSV fields must not contain embedded control characters")
            records.append(clean_fixture(row, SOURCE_CSV, catalog, now))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"CSV row {i}: {exc}") from exc
    if not records:
        raise ValueError("No fixtures in CSV")
    return records


SCHEMA = """
CREATE TABLE IF NOT EXISTS fixtures (
  source TEXT NOT NULL, fixture_id TEXT NOT NULL, payload TEXT NOT NULL,
  observed_at TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(source, fixture_id)
);
CREATE TABLE IF NOT EXISTS fixture_events (
  source TEXT NOT NULL, fixture_id TEXT NOT NULL, revision INTEGER NOT NULL,
  observed_at TEXT NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL,
  PRIMARY KEY(source, fixture_id, revision)
);
CREATE TABLE IF NOT EXISTS predictions (
  source TEXT NOT NULL, fixture_id TEXT NOT NULL, identity_key TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL, payload TEXT NOT NULL, payload_hash TEXT NOT NULL,
  PRIMARY KEY(source, fixture_id)
);
CREATE TABLE IF NOT EXISTS sync_runs (
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, observed_at TEXT NOT NULL,
  count INTEGER NOT NULL, changed INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS predictions_no_update BEFORE UPDATE ON predictions
BEGIN SELECT RAISE(ABORT, 'Prediction records are write-once'); END;
CREATE TRIGGER IF NOT EXISTS predictions_no_delete BEFORE DELETE ON predictions
BEGIN SELECT RAISE(ABORT, 'Prediction records are write-once'); END;
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON fixture_events
BEGIN SELECT RAISE(ABORT, 'Fixture events are write-once'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON fixture_events
BEGIN SELECT RAISE(ABORT, 'Fixture events are write-once'); END;
"""


class FixtureStore:
    def __init__(self, path=FIXTURE_DB):
        self.path = Path(path)

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            db.executescript(SCHEMA)
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def import_records(self, records, source, now=None):
        now = timestamp(now or utcnow())
        observed = iso(now)
        if any(r["source"]!=source for r in records):
            raise ValueError("Source mismatch")
        if len({r["fixture_id"] for r in records})!=len(records):
            raise ValueError("Duplicate fixture IDs in import")
        changed = 0
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for record in records:
                key = (source, record["fixture_id"])
                previous = db.execute("SELECT * FROM fixtures WHERE source=? AND fixture_id=?", key).fetchone()
                payload = canonical_json(record)
                if previous:
                    old = json.loads(previous["payload"])
                    if any(old[k]!=record[k] for k in ("league","home_team","away_team")):
                        raise ValueError(f"Fixture {key[1]} changed its identity; use its correct stable source ID")
                    if any(old[k] and old[k]!=record[k] for k in ("home_canonical","away_canonical")):
                        raise ValueError(f"Fixture {key[1]} changed its team mapping")
                    if old["status"]=="FINISHED" and record["status"]!="FINISHED":
                        raise ValueError(f"Fixture {key[1]} cannot regress from FINISHED")
                    if observed < previous["observed_at"]:
                        raise ValueError("Older synchronization cannot replace newer data")
                    if previous["payload"]==payload:
                        db.execute("UPDATE fixtures SET observed_at=? WHERE source=? AND fixture_id=?", (observed,*key))
                        continue
                revision = 1 if previous is None else previous["revision"]+1
                db.execute("INSERT INTO fixture_events VALUES (?,?,?,?,?,?)", (*key,revision,observed,payload,digest(record)))
                db.execute("INSERT INTO fixtures VALUES (?,?,?,?,?) ON CONFLICT(source,fixture_id) DO UPDATE SET payload=excluded.payload, observed_at=excluded.observed_at, revision=excluded.revision", (*key,payload,observed,revision))
                changed += 1
            db.execute("INSERT INTO sync_runs(source,observed_at,count,changed) VALUES (?,?,?,?)", (source,observed,len(records),changed))
        return {"source":source,"received":len(records),"changed":changed,"observed_at":observed}

    def fixtures(self):
        with self.connection() as db:
            rows = db.execute("SELECT f.*, e.payload_hash FROM fixtures f LEFT JOIN fixture_events e ON f.source=e.source AND f.fixture_id=e.fixture_id AND f.revision=e.revision").fetchall()
        items = []
        for r in rows:
            payload = json.loads(r["payload"])
            if digest(payload)!=r["payload_hash"]:
                raise RuntimeError("Fixture event hash mismatch")
            items.append({**payload,"observed_at":r["observed_at"],"revision":r["revision"]})
        return sorted(items,key=lambda r:r["kickoff_utc"])

    def record(self, fixture, forecast, fingerprints, *, now=None):
        # API never accepts a caller-supplied creation time; injection here is for tests.
        supplied_now = now
        now = timestamp(now or utcnow())
        reason = schedule_block(fixture, now)
        if reason:
            raise ValueError(reason)
        probs = forecast["probabilities"]
        values = [float(probs[k]) for k in PROB_KEYS]
        if any(not math.isfinite(x) or not 0<=x<=1 for x in values) or abs(sum(values)-1)>1e-6:
            raise ValueError("Invalid forecast probabilities")
        if forecast.get("model")!="phase4_global" or any(forecast.get(k)!=fixture[f"{k.split('_')[0]}_canonical"] for k in ("home_team","away_team")) or forecast.get("league")!=fixture["league"]:
            raise ValueError("Forecast identity or model does not match the fixture")
        if not fingerprints or any(not isinstance(v,str) or len(v)!=64 or any(c not in "0123456789abcdef" for c in v) for v in fingerprints.values()):
            raise ValueError("Model and dataset fingerprints are required")
        kickoff = timestamp(fixture["kickoff_utc"])
        season = kickoff.year-(kickoff.month<7)
        ident = digest([fixture["league"],fixture["home_canonical"],fixture["away_canonical"],season])
        key = fixture["source"], fixture["fixture_id"]
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            now = timestamp(supplied_now or utcnow())
            if schedule_block(fixture,now):
                raise ValueError("Fixture became ineligible before the forecast could be committed")
            payload = {"fixture":fixture,"forecast":forecast,"fingerprints":fingerprints,"created_at":iso(now),
                       "identity_key":ident,"decision":PROB_KEYS[max(range(3),key=lambda i:values[i])]}
            current = db.execute("SELECT * FROM fixtures WHERE source=? AND fixture_id=?",key).fetchone()
            if current is None or current["revision"]!=fixture["revision"] or current["observed_at"]!=fixture["observed_at"]:
                raise ValueError("Fixture changed during prediction; reload and retry")
            if db.execute("SELECT 1 FROM predictions WHERE identity_key=? OR (source=? AND fixture_id=?)",(ident,*key)).fetchone():
                raise ValueError("A forecast already exists for this match; write-once ledger prevents replacement")
            db.execute("INSERT INTO predictions VALUES (?,?,?,?,?,?)",(*key,ident,iso(now),canonical_json(payload),digest(payload)))
        return {**payload,"record_sha256":digest(payload)}

    def ledger(self):
        fixtures = {(f["source"],f["fixture_id"]):f for f in self.fixtures()}
        with self.connection() as db:
            rows = db.execute("SELECT * FROM predictions ORDER BY created_at DESC").fetchall()
            runs = db.execute("SELECT source, observed_at, count, changed FROM sync_runs ORDER BY id DESC LIMIT 10").fetchall()
        entries = []
        for row in rows:
            entry = json.loads(row["payload"])
            if digest(entry)!=row["payload_hash"]:
                raise RuntimeError("Ledger record hash mismatch")
            f = fixtures.get((row["source"],row["fixture_id"]))
            entry.update(record_sha256=row["payload_hash"],current_fixture=f,settlement="pending",actual=None,correct=None,settlement_reason=None)
            if f is None or timestamp(f["kickoff_utc"])<=timestamp(entry["created_at"]):
                entry.update(settlement="excluded",settlement_reason="Corrected kickoff was not after the recorded forecast, or fixture was lost")
            elif f["status"] in {"CANCELLED","AWARDED"}:
                entry.update(settlement="excluded",settlement_reason="Cancelled or awarded match")
            elif abs(timestamp(f["kickoff_utc"])-timestamp(entry["fixture"]["kickoff_utc"]))>timedelta(hours=24):
                entry.update(settlement="excluded",settlement_reason="Kickoff moved by more than 24 hours after prediction")
            elif f["status"]=="FINISHED":
                actual = "home_win" if f["home_goals"]>f["away_goals"] else "away_win" if f["home_goals"]<f["away_goals"] else "draw"
                entry.update(settlement="settled",actual=actual,correct=entry["decision"]==actual)
            entries.append(entry)
        groups = {}
        for source in (SOURCE_PROVIDER,SOURCE_CSV):
            group = [e for e in entries if e["fixture"]["source"]==source]
            done = [e for e in group if e["settlement"]=="settled"]
            n = len(done)
            groups[source] = {"recorded":len(group),"settled":n,"pending":sum(e["settlement"]=="pending" for e in group),
               "excluded":sum(e["settlement"]=="excluded" for e in group),
               "accuracy":sum(e["correct"] for e in done)/n if n else None,
               "log_loss":-sum(math.log(max(e["forecast"]["probabilities"][e["actual"]],1e-15)) for e in done)/n if n else None,
               "brier_score":sum(sum((e["forecast"]["probabilities"][k]-(k==e["actual"]))**2 for k in PROB_KEYS) for e in done)/n if n else None}
        return {"entries":entries,"summary_by_source":groups,"recent_syncs":[dict(r) for r in runs]}

    def audit_export(self):
        result = self.ledger()
        with self.connection() as db:
            rows = db.execute("SELECT * FROM fixture_events ORDER BY observed_at,source,fixture_id,revision").fetchall()
            runs = db.execute("SELECT source, observed_at, count, changed FROM sync_runs ORDER BY id").fetchall()
        result["fixture_events"] = []
        for row in rows:
            payload = json.loads(row["payload"])
            if digest(payload)!=row["payload_hash"]:
                raise RuntimeError("Fixture event hash mismatch")
            result["fixture_events"].append({"revision":row["revision"],"observed_at":row["observed_at"],
                    "fixture":payload,"record_sha256":row["payload_hash"]})
        result["sync_history"] = [dict(r) for r in runs]
        return result


def schedule_block(fixture, now):
    if fixture["status"] not in {"SCHEDULED","TIMED"}:
        return "Fixture is not scheduled for a future kickoff"
    if fixture["source"]==SOURCE_PROVIDER and fixture["status"]!="TIMED":
        return "Provider has not confirmed the kickoff time"
    kickoff = timestamp(fixture["kickoff_utc"])
    if kickoff<=now:
        return "Kickoff has passed; historical forecasts cannot enter the ledger"
    if kickoff-now>timedelta(days=HORIZON_DAYS):
        return "Forecasts are limited to the next 7 days"
    age = now-timestamp(fixture["observed_at"])
    if age>SCHEDULE_MAX_AGE or age<timedelta(0):
        return "Refresh the fixture schedule (maximum age 48 hours)"
    if not fixture["home_canonical"] or not fixture["away_canonical"]:
        return "Both teams require an exact historical identity mapping"
    return None
