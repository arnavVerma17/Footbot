"""Validate the source-only release without private data, models or credentials.

Run from the Git project with its development dependencies installed:
    python -m src.source_release

The check copies only explicitly permitted Git candidates to a temporary
checkout-shaped directory and runs an artifact-independent regression subset.
It neither publishes files nor changes the working tree or Git index.
"""

import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile

from src.release_check import git_safety, _blocked_path, SECRET_FILE_LIMIT


ROOT_FILES = {
    ".dockerignore", ".env.example", ".gitattributes", ".gitignore", "Dockerfile",
    "README.md", "app.py", "config.yaml", "pyproject.toml", "requirements.txt",
    "requirements-bootstrap.txt", "requirements-dev.txt", "requirements-public.txt", "run_pipeline.py", "start_footbot.cmd",
}
UCL_FILES = {f"{year}-{(year+1)%100:02d}.txt" for year in range(2015, 2026)} | {"manifest.json"}
SOURCE_TESTS = (
    "tests/test_base_inventory.py", "tests/test_dependency_profiles.py", "tests/test_local_config.py",
    "tests/test_security_audit.py::test_all_api_routes_are_explicitly_classified",
    "tests/test_security_audit.py::test_sql_query_structure_is_static",
    "tests/test_security_audit.py::test_secret_path_policy", "tests/test_web_contract.py", "tests/test_verify_container.py",
    "tests/test_source_release.py",
    "tests/test_public_showcase.py", "tests/test_public_prediction.py", "tests/test_public_api.py", "tests/test_public_runtime.py", "tests/test_public_fixtures.py", "tests/test_public_scenarios.py",
    "tests/test_pipeline.py::test_expected_score", "tests/test_pipeline.py::test_poisson_pmf",
    "tests/test_pipeline.py::test_poisson_probabilities", "tests/test_pipeline.py::test_calculate_elo_dataframe",
    "tests/test_backtest.py::test_expanding_windows_do_not_overlap",
    "tests/test_backtest.py::test_class_order_and_probability_normalization",
    "tests/test_backtest.py::test_calibration_fits_valid_simplex",
    "tests/test_backtest.py::test_reliability_perfect_and_overconfident",
    "tests/test_backtest.py::test_draw_policy_changes_decisions_not_probabilities",
    "tests/test_phase3.py::test_strength_schema_and_prior",
    "tests/test_phase3.py::test_strength_current_result_leakage_and_inference_parity",
    "tests/test_phase3.py::test_same_day_league_priors_not_contaminated",
    "tests/test_phase3.py::test_base_feature_parity",
    "tests/test_phase3.py::test_draw_aware_classifier_probabilities",
    "tests/test_phase3.py::test_paired_interval_sign",
    "tests/test_phase3.py::test_refresh_archive_validation_and_isolation",
    "tests/test_phase4.py::test_league_calibration_shrinkage_and_fallback",
    "tests/test_phase5.py::test_policy_accuracy_budget_and_probabilities_unchanged",
    "tests/test_phase5.py::test_fresh_data_requires_unchanged_prefix_and_rejects_duplicates",
    "tests/test_phase6.py::test_distribution_stability_and_constant_reference",
    "tests/test_phase6.py::test_review_is_sample_gated_and_reference_fixed",
    "tests/test_phase6.py::test_forecast_validation_rejects_bad_probability_or_duplicates",
    "tests/test_phase6.py::test_score_distribution_is_separate_normalized",
    "tests/test_phase7.py::test_csv_timezone_and_atomic_validation",
    "tests/test_phase7.py::test_import_idempotence_identity_and_atomic_batch",
    "tests/test_phase7.py::test_csv_rejects_binary_invalid_encoding_bad_quoting_and_oversized_bytes",
    "tests/test_phase7.py::test_sql_metacharacters_are_stored_as_literal_identifier",
    "tests/test_phase7.py::test_write_once_forecast_and_source_separation",
    "tests/test_phase7.py::test_rescheduled_before_forecast_excluded_and_cross_source_dedup",
    "tests/test_pipeline_scheduler.py::test_settings_are_opt_in_and_validated",
    "tests/test_pipeline_scheduler.py::test_global_lock_pacing_recovery_and_persisted_due",
    "tests/test_pipeline_scheduler.py::test_rate_limit_delays_other_competitions_and_survives_restart",
    "tests/test_pipeline_scheduler.py::test_missing_token_does_not_make_a_fake_run",
    "tests/test_deployment.py::test_launch_profiles_fail_closed",
    "tests/test_deployment.py::test_local_blocks_off_machine_and_untrusted_hosts",
    "tests/test_deployment.py::test_demo_rejects_oversized_request_content_and_stream",
    "tests/test_deployment.py::test_demo_rate_limit_resets_and_health_is_excluded",
    "tests/test_deployment.py::test_demo_concurrency_limit_is_bounded",
    "tests/test_deployment.py::test_local_boundary_blocks_cross_site_and_undocumented_routes",
    "tests/test_deployment.py::test_local_json_body_budget_and_provider_pacing",
    "tests/test_deployment.py::test_demo_limits_each_client_without_trusting_forwarded_identity",
    "tests/test_deployment.py::test_prediction_schema_rejects_extra_properties_and_unbounded_fields",
    "tests/test_ucl.py::test_verified_snapshot_and_regulation_results",
    "tests/test_ucl.py::test_stage_formats", "tests/test_ucl.py::test_season_api_does_not_load_prediction_artifacts",
    "tests/test_ucl.py::test_same_date_features_precede_all_results",
)


def allowed_source_path(name):
    """Allowlist the intended release content beyond ordinary ignore rules."""
    p = PurePosixPath(name)
    if p.is_absolute() or str(p) != name or ".." in p.parts or "\\" in name or ":" in name or _blocked_path(name):
        return False
    if name in ROOT_FILES or name in {".github/workflows/source-ci.yml", ".github/workflows/pages-showcase.yml", ".github/workflows/public-runtime-ci.yml"}:
        return True
    if len(p.parts) == 4 and p.parts[:3] == ("data", "ucl", "raw"):
        return p.name in UCL_FILES
    if len(p.parts) == 3 and p.parts[:2] == ("data", "public_domestic"):
        return p.name in {"en.json", "es.json", "de.json", "it.json", "fr.json"}
    if len(p.parts) < 2 or any(part.startswith(".") for part in p.parts[1:]):
        return False
    return p.suffix in {"src": {".py"}, "tests": {".py"}, "docs": {".md"},
                        "web": {".html", ".css", ".js"}}.get(p.parts[0], set())


def clean_env(environ, home=None):
    # The child needs OS discovery/executable paths, not arbitrary inherited
    # configuration, tokens, package-index credentials or user tooling settings.
    permitted = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
                 "LANG", "LC_ALL", "TZ", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"}
    env = {k: v for k, v in environ.items() if k.upper() in permitted}
    if home is not None:
        env.update({"HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home),
                    "LOCALAPPDATA": str(home), "XDG_CONFIG_HOME": str(home), "XDG_CACHE_HOME": str(home)})
    env.update({"FOOTBALL_DATA_TOKEN": "", "FOOTBOT_MODE": "demo", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"})
    return env


def candidates(root):
    result = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                            cwd=root, capture_output=True, check=True)
    names = sorted(set(result.stdout.decode("utf-8").split("\0")) - {""})
    if not names or not all(allowed_source_path(name) for name in names):
        raise ValueError("Unexpected release paths; inspect git status before copying or publishing.")
    for name in names:
        path = root / name
        if (not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root)
                or path.stat().st_size > SECRET_FILE_LIMIT):
            raise ValueError("A release candidate is missing, linked outside the project or oversized.")
    return names


def run_source_release(root=None, inventory_only=False):
    root = (Path(root) if root is not None else Path(__file__).resolve().parents[1]).resolve()
    safety = git_safety(root)
    if not safety["ready"]:
        return {"ready": False, "git_safety": safety, "reason": "Targeted Git safety check failed."}
    try:
        names = candidates(root)
        # Work with an isolated copy that has no .git, credentials, private
        # datasets or model files. Never copy ignored files or modify the source.
        total_bytes = sum((root / name).stat().st_size for name in names)
        if inventory_only:
            return {"ready": True, "candidate_files": len(names), "candidate_bytes": total_bytes,
                    "git_safety": safety, "source_tests_run": False,
                    "scope": "Read-only source candidate inventory and targeted Git safety; no tests, copying or publication."}
        with tempfile.TemporaryDirectory(prefix="footbot-source-") as directory:
            snapshot = Path(directory)
            for name in names:
                dest = snapshot / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(root / name, dest)
            print(f"Validating {len(names)} source-only candidates in an isolated temporary directory.", flush=True)
            home = snapshot / ".test-home"
            home.mkdir()
            result = subprocess.run([sys.executable, "-m", "src.source_test_runner", "-q", *SOURCE_TESTS],
                                    cwd=snapshot, env=clean_env(os.environ, home), check=False, timeout=300)
        return {"ready": result.returncode == 0, "candidate_files": len(names), "candidate_bytes": total_bytes,
                "git_safety": safety, "source_test_exit_code": result.returncode,
                "scope": "Isolated source-only check; not full prepared-model tests, browser QA, vulnerability certification, publication or hosting."}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"ready": False, "git_safety": safety,
                "reason": "Source candidate allowlist, copy or regression process failed; inspect the working tree."}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-only", action="store_true", help="Check allowed paths and Git safety without copying or running tests.")
    args = parser.parse_args()
    report = run_source_release(inventory_only=args.inventory_only)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["ready"] else 1)
