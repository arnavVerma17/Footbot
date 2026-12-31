import csv
import io
import sqlite3
from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from src.fixtures.store import (CSV_FIELDS, FixtureStore, SOURCE_CSV, SOURCE_PROVIDER, clean_fixture,
    parse_csv, schedule_block, iso)
from src.fixtures.service import freshness_block, history_dates, _provider_payload

NOW = datetime(2026,12,28,12,tzinfo=timezone.utc)
CATALOG = {"Premier_League":{"Arsenal","Chelsea","Man City"}}


def raw(fid="test-1", kickoff=None, status="TIMED", home="Arsenal", away="Chelsea", goals=(None,None)):
    return dict(fixture_id=fid,league="Premier_League",home_team=home,away_team=away,
                kickoff_utc=iso(kickoff or NOW+timedelta(days=1)),status=status,
                home_goals=goals[0],away_goals=goals[1])


def fixture(row=None, source=SOURCE_CSV, now=NOW):
    return clean_fixture(row or raw(),source,CATALOG,now)


def forecast():
    return {"model":"phase4_global","home_team":"Arsenal","away_team":"Chelsea","league":"Premier_League",
            "probabilities":{"home_win":.6,"draw":.25,"away_win":.15},"data_as_of":"2026-12-27"}


HASHES = {"model_sha256":"a"*64,"data_sha256":"b"*64}


def test_csv_timezone_and_atomic_validation():
    out = io.StringIO()
    writer=csv.DictWriter(out,fieldnames=CSV_FIELDS)
    writer.writeheader();writer.writerow(raw())
    rows=parse_csv(out.getvalue(),CATALOG,NOW)
    assert rows[0]["home_canonical"]=="Arsenal"
    bad=raw();bad["kickoff_utc"]="2026-12-29T15:00:00"
    with pytest.raises(ValueError,match="timezone"):
        fixture(bad)
    with pytest.raises(ValueError,match="past kickoff"):
        fixture(raw(status="FINISHED",goals=(1,0)))
    with pytest.raises(ValueError,match="only"):
        fixture(raw(goals=(1,0)))


def test_import_idempotence_identity_and_atomic_batch(tmp_path):
    db=FixtureStore(tmp_path/"fixtures.sqlite3")
    assert db.import_records([fixture()],SOURCE_CSV,NOW)["changed"]==1
    assert db.import_records([fixture()],SOURCE_CSV,NOW+timedelta(minutes=5))["changed"]==0
    assert len(db.fixtures())==1
    with pytest.raises(ValueError,match="identity"):
        db.import_records([fixture(raw(fid="new")),fixture(raw(home="Man City"))],SOURCE_CSV,NOW+timedelta(minutes=6))
    assert len(db.fixtures())==1
    with pytest.raises(ValueError,match="Duplicate"):
        db.import_records([fixture(),fixture()],SOURCE_CSV,NOW)


def test_csv_rejects_binary_invalid_encoding_bad_quoting_and_oversized_bytes():
    header=",".join(CSV_FIELDS)+"\n"
    for invalid in (header+'"unterminated', header+"\x00bad", header+"\ufffd", header+"\ud800", "é"*1_000_001):
        with pytest.raises(ValueError):
            parse_csv(invalid,CATALOG,NOW)
    fields=raw(fid="test\nmultiline")
    f=io.StringIO();writer=csv.DictWriter(f,fieldnames=CSV_FIELDS);writer.writeheader();writer.writerow(fields)
    with pytest.raises(ValueError,match="control characters"):
        parse_csv(f.getvalue(),CATALOG,NOW)


def test_sql_metacharacters_are_stored_as_literal_identifier(tmp_path):
    db=FixtureStore(tmp_path/"bound.sqlite3")
    unusual="test-' OR 1=1 --"
    db.import_records([fixture(raw(fid=unusual)),fixture(raw(fid="normal"))],SOURCE_CSV,NOW)
    assert {f["fixture_id"] for f in db.fixtures()}=={unusual,"normal"}


def test_write_once_forecast_and_source_separation(tmp_path):
    db=FixtureStore(tmp_path/"fixtures.sqlite3")
    db.import_records([fixture()],SOURCE_CSV,NOW)
    record=db.record(db.fixtures()[0],forecast(),HASHES,now=NOW)
    assert record["decision"]=="home_win"
    assert len(record["record_sha256"])==64
    with pytest.raises(ValueError,match="already"):
        db.record(db.fixtures()[0],forecast(),HASHES,now=NOW)
    with db.connection() as sql:
        with pytest.raises(sqlite3.IntegrityError,match="write-once"):
            sql.execute("DELETE FROM predictions")
    done=NOW+timedelta(days=2)
    db.import_records([fixture(raw(status="FINISHED",goals=(2,1)),now=done)],SOURCE_CSV,done)
    ledger=db.ledger()
    assert ledger["entries"][0]["settlement"]=="settled"
    assert ledger["entries"][0]["correct"] is True
    summary=ledger["summary_by_source"][SOURCE_CSV]
    assert summary["accuracy"]==1 and summary["settled"]==1
    assert ledger["summary_by_source"][SOURCE_PROVIDER]["accuracy"] is None
    assert ledger["entries"][0]["record_sha256"]==record["record_sha256"]
    # A correction updates the observed outcome, not the original forecast.
    db.import_records([fixture(raw(status="FINISHED",goals=(0,2)),now=done)],SOURCE_CSV,done)
    assert db.ledger()["entries"][0]["correct"] is False
    assert db.ledger()["entries"][0]["record_sha256"]==record["record_sha256"]


def test_rescheduled_before_forecast_excluded_and_cross_source_dedup(tmp_path):
    db=FixtureStore(tmp_path/"fixtures.sqlite3")
    db.import_records([fixture()],SOURCE_CSV,NOW)
    db.record(db.fixtures()[0],forecast(),HASHES,now=NOW)
    db.import_records([fixture(raw(fid="provider-1"),SOURCE_PROVIDER)],SOURCE_PROVIDER,NOW)
    provider=next(f for f in db.fixtures() if f["source"]==SOURCE_PROVIDER)
    with pytest.raises(ValueError,match="already"):
        db.record(provider,forecast(),HASHES,now=NOW)
    done=NOW+timedelta(days=2)
    db.import_records([fixture(raw(kickoff=NOW-timedelta(hours=1),status="FINISHED",goals=(1,0)),now=done)],SOURCE_CSV,done)
    assert db.ledger()["entries"][0]["settlement"]=="excluded"


def test_freshness_and_schedule_gates(tmp_path):
    db=FixtureStore(tmp_path/"fixtures.sqlite3")
    db.import_records([fixture()],SOURCE_CSV,NOW)
    f=db.fixtures()[0]
    assert schedule_block(f,NOW) is None
    assert "passed" in schedule_block(f,NOW+timedelta(days=2))
    far={**f,"kickoff_utc":iso(NOW+timedelta(days=10))}
    assert "7 days" in schedule_block(far,NOW)
    stale={**f,"observed_at":iso(NOW-timedelta(days=3))}
    assert "Refresh" in schedule_block(stale,NOW)
    d=pd.DataFrame({"date":pd.to_datetime(["2026-12-27"]),"league":["Premier_League"],"home_team":["Arsenal"],"away_team":["Chelsea"]})
    leagues,teams=history_dates(d)
    assert freshness_block(f,d.date.max().date(),leagues,teams,NOW) is None
    assert "stale" in freshness_block(f,d.date.max().date(),{"Premier_League":NOW.date()-timedelta(days=15)},teams,NOW)
    assert "today" in freshness_block(f,NOW.date(),leagues,teams,NOW)
    with pytest.raises(ValueError,match="passed"):
        db.record(f,forecast(),HASHES,now=NOW+timedelta(days=2))


def test_provider_response_mapping_and_unknown_team():
    match={"id":123,"utcDate":"2026-12-29T15:00:00Z","status":"TIMED","competition":{"code":"PL"},
           "homeTeam":{"name":"Manchester City FC"},"awayTeam":{"name":"Chelsea FC"},"score":{"fullTime":{"home":None,"away":None}}}
    result=_provider_payload({"matches":[match]},CATALOG,NOW)[0]
    assert result["home_canonical"]=="Man City" and result["away_canonical"]=="Chelsea"
    match["homeTeam"]["name"]="An Unknown Club"
    assert _provider_payload({"matches":[match]},CATALOG,NOW)[0]["home_canonical"] is None


def test_actual_prediction_date_parameter():
    from src.prediction.match_predictor import MatchPredictor
    predictor=MatchPredictor("phase4_global")
    date=predictor.state.last_date.date()+timedelta(days=5)
    f,_,_=predictor.build_fixture_features("Arsenal","Chelsea",fixture_date=date)
    assert len(f)==1
    with pytest.raises(ValueError,match="follow"):
        predictor.build_fixture_features("Arsenal","Chelsea",fixture_date=predictor.state.last_date.date())


def test_full_fixture_service_with_real_model_in_isolated_database(tmp_path,monkeypatch):
    from src.fixtures import service, store as store_module
    data,_=service.history()
    cutoff=data.date.max().date()
    now=datetime.combine(cutoff+timedelta(days=1),datetime.min.time(),timezone.utc)
    latest=data[data.date==data.date.max()].iloc[0]
    schedule={**raw(kickoff=now+timedelta(days=1)),"league":latest.league,
              "home_team":latest.home_team,"away_team":latest.away_team}
    actual_catalog=service.team_catalog(data)
    db=FixtureStore(tmp_path/"isolated-inference.sqlite3")
    monkeypatch.setattr(service,"utcnow",lambda:now)
    monkeypatch.setattr(store_module,"utcnow",lambda:now)
    db.import_records([clean_fixture(schedule,SOURCE_CSV,actual_catalog,now)],SOURCE_CSV,now)
    assert service.fixture_dashboard(db)["fixtures"][0]["eligible"]
    result=service.predict_fixture(SOURCE_CSV,"test-1",db)
    assert result["forecast"]["model"]=="phase4_global"
    assert result["forecast"]["data_as_of"]==str(cutoff)
    assert result["fingerprints"]["data_sha256"]
    assert db.audit_export()["entries"][0]["settlement"]=="pending"
