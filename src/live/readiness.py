"""Local admission audit: coverage, identity review, and prospective sample progress.

This inspection performs no provider calls, records no forecasts, and never
substitutes historical benchmark matches for prospective evidence.
"""
from collections import defaultdict
from datetime import timedelta
import sqlite3

from src.fixtures.store import digest, iso, timestamp
from src.live import monitor, service


TARGET_SETTLED = 100


def _season_status(year, snapshot, now):
    result = {"season": year, "status": "missing", "observed_at": None,
              "fixtures": None, "age_hours": None, "schedule_complete": False}
    if snapshot is None:
        return result
    age = now - timestamp(snapshot["observed_at"])
    complete = service._schedule_complete(snapshot)
    fresh = timedelta(0) <= age <= service.MAX_SYNC_AGE
    return {**result, "observed_at": snapshot["observed_at"],
            "fixtures": len(snapshot["fixtures"]), "age_hours": round(age.total_seconds()/3600, 2),
            "schedule_complete": complete,
            "status": "complete" if complete and fresh else "stale" if not fresh else "incomplete"}


def _identity_review(snapshots, now):
    """Use provider IDs, not fuzzy guesses. Future-only gaps are not history failures."""
    unknown = defaultdict(lambda: {"seasons": set(), "completed_prior_day": 0, "other_fixtures": 0})
    for snapshot in snapshots:
        for fixture in snapshot["fixtures"]:
            completed = fixture["status"] == "FINISHED" and timestamp(fixture["kickoff_utc"]).date() < now.date()
            for side in ("home", "away"):
                provider_id = fixture[side+"_id"]
                if provider_id is None or fixture[side+"_canonical"]:
                    continue
                item = unknown[(str(provider_id), fixture[side])]
                item["seasons"].add(snapshot["season"])
                item["completed_prior_day" if completed else "other_fixtures"] += 1
    return sorted(({"provider_id": i, "provider_name": name, **item,
                    "seasons": sorted(item["seasons"])} for (i, name), item in unknown.items()),
                  key=lambda item: (-item["completed_prior_day"], item["provider_name"], item["provider_id"]))


def _progress(competition, model, fingerprints, groups, policy, horizon):
    identity = {"competition": competition, "model": model, "fingerprints": fingerprints,
                "capture_policy": policy, "capture_horizon_hours": horizon}
    group_id = digest(identity)
    group = next((g for g in groups if g["group_id"] == group_id), None)
    metrics = group["metrics"] if group else {}
    counts = {k: metrics.get(k, 0) for k in ("recorded", "settled", "pending", "excluded")}
    return {"group_id": group_id, "policy": policy, "horizon_hours": horizon, **counts,
            "target_settled": TARGET_SETTLED, "remaining": max(0, TARGET_SETTLED-counts["settled"]),
            "target_met": counts["settled"] >= TARGET_SETTLED}


def _competition(pipeline, competition, now, token):
    cfg = pipeline.settings
    result = {"competition": competition, "provider_code": service.CODES[competition],
              "archive_through": None, "rating_through": None, "model": None,
              "fingerprints": None, "coverage_ready": False, "required_seasons": [],
              "coverage_issues": [], "identity_review": [], "eligible_upcoming": None,
              "eligible_capture_window": None, "progress": [], "state": "unavailable",
              "next_action": "Verify or rebuild the local archive and frozen model artifacts."}
    try:
        (rows, _, report, fingerprints, snapshots, years, current, _, issues, _, state, latest) = service._prepare(competition, pipeline.store, now)
        selected = {s["season"]: s for s in snapshots if s["season"] in years}
        seasons = [_season_status(year, selected.get(year), now) for year in years]
        ledger = pipeline.store.ledger(competition, snapshots)
        groups = monitor.evaluate(competition, ledger, now)
        recorded = {e["fixture"]["id"] for e in ledger["entries"]}
        fixtures = selected.get(current, {}).get("fixtures", [])
        eligible = [f for f in fixtures if service._eligibility(f, issues, state, now, f["id"] in recorded, competition) is None]
        capture_window = [f for f in eligible if timedelta(minutes=15) <= timestamp(f["kickoff_utc"])-now <= timedelta(hours=cfg.forecast_hours)]
        fingerprints = {**fingerprints, "replay_code_sha256": service.sha(service.__file__)}
        model = report["recommended_label"]
        progress = [_progress(competition, model, fingerprints, groups, policy, horizon)
                    for policy, horizon in [("manual", None), ("scheduled", cfg.forecast_hours)]]
        identities = _identity_review(selected.values(), now)
        result.update(archive_through=rows[-1]["date"], rating_through=latest, model=model,
                      fingerprints=fingerprints, coverage_ready=not issues, required_seasons=seasons,
                      coverage_issues=issues, identity_review=identities, eligible_upcoming=len(eligible),
                      eligible_capture_window=len(capture_window), progress=progress)
        if not token:
            result.update(state="token_missing", next_action="Set FOOTBALL_DATA_TOKEN in the server environment, then synchronize this competition.")
        elif any(s["status"] != "complete" for s in seasons):
            result.update(state="sync_required", next_action="Synchronize all required seasons and verify the provider grants complete schedule access.")
        elif issues:
            result.update(state="coverage_blocked", next_action="Review coverage issues and confirm club identities or regulation-time results; do not relax coverage checks.")
        elif not eligible:
            result.update(state="waiting", next_action="Coverage passed; wait for eligible upcoming fixtures or for existing forecasts to settle.")
        else:
            result.update(state="ready", next_action="Coverage passed; record eligible forecasts manually or through the opt-in scheduled policy.")
    except (OSError, RuntimeError, KeyError, TypeError, ValueError, sqlite3.Error):
        # Never expose upstream payloads, paths, or secrets in a diagnostic response.
        return result
    return result


def audit(pipeline, competition=None):
    if competition is not None and competition not in service.CODES:
        raise ValueError("Unknown competition")
    now = pipeline.clock()
    token = service.configured()
    rows = [_competition(pipeline, c, now, token) for c in ([competition] if competition else service.CODES)]
    return {"checked_at": iso(now), "provider_configured": token,
            "provider_request_performed": False, "target_settled": TARGET_SETTLED,
            "competitions": rows, "coverage_ready_count": sum(c["coverage_ready"] for c in rows),
            "note": "Local audit of cached snapshots and current model artifacts, not a live credential test. The 100-settlement target is a descriptive sample milestone, not proof of model quality. Policies and model versions are never pooled."}
