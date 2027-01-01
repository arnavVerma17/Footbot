"""Authenticated CC0 Champions League main-tournament snapshots."""
import calendar
import hashlib
import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path

# The public history loader needs only the reviewed archive, not the private
# dashboard's YAML configuration or prepared-artifact paths.
UCL_RAW = Path(__file__).resolve().parents[2] / "data" / "ucl" / "raw"

# Explicit aliases for known naming changes in the source, not fuzzy matches.
ALIASES = {
    "FC Red Bull Salzburg":"RB Salzburg", "Qarabağ Ağdam FK":"Qarabağ FK",
    "GNK Dinamo Zagreb":"Dinamo Zagreb", "SK Slavia Praha":"Slavia Praha",
    "Arsenal FC":"Arsenal", "Aston Villa FC":"Aston Villa", "Chelsea FC":"Chelsea",
    "Liverpool FC":"Liverpool", "Manchester City FC":"Manchester City",
    "Manchester United FC":"Manchester United", "Newcastle United FC":"Newcastle United",
    "Tottenham Hotspur FC":"Tottenham Hotspur", "Club Atlético de Madrid":"Atlético Madrid",
    "Real Madrid CF":"Real Madrid", "FC Barcelona":"Barcelona",
    "AS Monaco FC":"AS Monaco", "Olympique de Marseille":"Olympique Marseille",
    "Paris Saint-Germain FC":"Paris Saint-Germain", "FC Bayern München":"Bayern München",
    "Bayer 04 Leverkusen":"Bayer Leverkusen", "PAE Olympiakos SFP":"Olympiakos Piraeus",
    "Atalanta BC":"Atalanta", "FC Internazionale Milano":"Inter", "Juventus FC":"Juventus",
    "Lazio Roma":"Lazio", "SS Lazio":"Lazio", "Feyenoord Rotterdam":"Feyenoord",
    "PSV Eindhoven":"PSV", "Sport Lisboa e Benfica":"SL Benfica",
    "Sporting Clube de Portugal":"Sporting CP", "FK Crvena Zvezda":"Crvena Zvezda",
    "Galatasaray SK":"Galatasaray", "FK Shakhtar Donetsk":"Shakhtar Donetsk",
}
MATCH = re.compile(r"^(?:\d{2}:\d{2}\s+)?(.+?)\s+\(([A-Z]{3})\)\s+v\s+(.+?)\s+\(([A-Z]{3})\)\s+(.+)$")
DAY = re.compile(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Z][a-z]{2}) (\d{1,2})(?: (\d{4}))?$")
NORMAL = re.compile(r"^(\d+)-(\d+)(?:\s+\(\d+-\d+\))?$")
EXTRA = re.compile(r"^(?:(\d+)-(\d+) pen\. )?(\d+)-(\d+) a\.e\.t\. \((\d+)-(\d+)(?:, \d+-\d+)?\)$")
MONTHS = {name:i for i,name in enumerate(calendar.month_abbr) if name}
WEEKDAYS = ("Mon","Tue","Wed","Thu","Fri","Sat","Sun")


def club_name(name):
    return ALIASES.get(name,name)


def stage_name(value):
    if value.startswith(("Group","Gruppe")):
        return "Group stage"
    if value.startswith("League,"):
        return "League stage"
    if value.startswith("Playoffs,"):
        return "Knockout play-offs"
    label=value.removeprefix("Finals, ")
    if label not in {"Round of 16","Quarterfinals","Semifinals","Final"}:
        raise ValueError(f"Unknown UCL stage: {value}")
    return label


def parse_score(value):
    normal=NORMAL.fullmatch(value)
    if normal:
        h,a=map(int,normal.groups())
        return (h,a),(h,a),None
    extra=EXTRA.fullmatch(value)
    if not extra:
        raise ValueError(f"Unknown or non-completed UCL score: {value}")
    hp,ap,h,a,h90,a90=extra.groups()
    return (int(h90),int(a90)),(int(h),int(a)),(int(hp),int(ap)) if hp is not None else None


def parse_season(text,season):
    start=int(season[:4])
    rows=[]
    expected=re.search(r"^# Matches\s+(\d+)\s*$",text,re.MULTILINE)
    expected_teams=re.search(r"^# Teams\s+(\d+)\s*$",text,re.MULTILINE)
    if not expected or not expected_teams:
        raise ValueError(f"Missing count metadata for {season}")
    current=None
    stage=None
    for raw in text.splitlines():
        s=raw.strip()
        if not s or s.startswith(("#","=")):
            continue
        if s.startswith("▪"):
            stage=stage_name(s[1:].strip())
            group_match=re.fullmatch(r"(?:Group|Gruppe) ([A-H])",s[1:].strip())
            group=group_match.group(1) if group_match else None
            continue
        day=DAY.fullmatch(s)
        if day:
            dow,mon,d,year=day.groups()
            month=MONTHS[mon]
            # The delayed 2019/20 knockout tournament took place in August 2020.
            inferred=start if month>=7 and not (start==2019 and month==8) else start+1
            current=date(int(year) if year else inferred,month,int(d))
            if current.year not in {start,start+1} or WEEKDAYS[current.weekday()]!=dow:
                raise ValueError(f"Invalid dated entry in {season}: {s}")
            continue
        match=MATCH.fullmatch(s)
        if not match or not current or not stage:
            raise ValueError(f"Unparsed fixture in {season}: {s}")
        h,hc,a,ac,score=match.groups()
        h,a=club_name(h),club_name(a)
        hc="MCO" if h=="AS Monaco" else hc
        ac="MCO" if a=="AS Monaco" else ac
        if h==a:
            raise ValueError("Invalid same-club fixture")
        regulation,final,penalties=parse_score(score)
        neutral=stage=="Final" or (start==2019 and stage in {"Quarterfinals","Semifinals"})
        result=2 if regulation[0]>regulation[1] else 0 if regulation[0]<regulation[1] else 1
        rows.append({"season":season,"date":current.isoformat(),"stage":stage,"group":group,
                     "home":h,"away":a,"home_country":hc,"away_country":ac,
                     "home_goals":regulation[0],"away_goals":regulation[1],"result":result,
                     "final_score":list(final),"penalties":list(penalties) if penalties else None,
                     "extra_time":"a.e.t." in score,"neutral":neutral})
    if len(rows)!=int(expected.group(1)) or len({m[k] for m in rows for k in ("home","away")})!=int(expected_teams.group(1)):
        raise ValueError(f"Fixture/team count mismatch for {season}")
    keys={(m["date"],m["home"],m["away"]) for m in rows}
    if len(keys)!=len(rows) or sum(m["stage"]=="Final" for m in rows)!=1:
        raise ValueError(f"Duplicate fixture or missing final for {season}")
    return sorted(rows,key=lambda m:(m["date"],m["home"],m["away"]))


@lru_cache(maxsize=2)
def _load_snapshot(version):
    manifest=json.loads((UCL_RAW/"manifest.json").read_text(encoding="utf8"))
    expected = [(f"{y}-{(y+1)%100:02d}", f"{y}-{(y+1)%100:02d}.txt") for y in range(2015,2026)]
    if (manifest.get("source") != "openfootball/champions-league" or manifest.get("license") != "CC0-1.0"
            or [(item.get("season"),item.get("file")) for item in manifest.get("files", [])] != expected):
        raise ValueError("UCL manifest contains unexpected source or season paths")
    all_rows=[]
    sha=hashlib.sha256()
    for item in manifest["files"]:
        raw=(UCL_RAW/item["file"]).read_bytes()
        blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        if blob!=item["git_blob_sha"]:
            raise ValueError(f"UCL source checksum mismatch: {item['file']}")
        sha.update(item["season"].encode()+b"\0"+raw)
        all_rows.extend(parse_season(raw.decode("utf8"),item["season"]))
    all_rows.sort(key=lambda m:(m["date"],m["home"],m["away"]))
    codes={}
    for m in all_rows:
        for side in ("home","away"):
            key=m[side]
            if key in codes and codes[key]!=m[side+"_country"]:
                raise ValueError(f"Ambiguous club country: {key}")
            codes[key]=m[side+"_country"]
    return all_rows,manifest,sha.hexdigest(),codes


def load_snapshot():
    paths=sorted(UCL_RAW.glob("*.txt"))+[UCL_RAW/"manifest.json"]
    version=tuple((p.name,p.stat().st_mtime_ns,p.stat().st_size) for p in paths)
    return _load_snapshot(version)
