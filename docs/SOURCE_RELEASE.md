# Phase 22 — Source-only release preparation

Phase 23 follow-up: the owner pushed commit `875ad20` to public `main`. The [source-only GitHub Actions run](https://github.com/arnavVerma17/Footbot/actions/runs/53106702628) completed successfully, and its log reported 142 source candidates and exit code 0. This document records Phase 22 preparation; subsequent changes and the separate static showcase are covered in [public showcase](PUBLIC_SHOWCASE.md). No live backend deployment has been certified.

The current local source candidate is Footbot v1.19.3. The public GitHub `main` branch was independently checked and still pointed to commit `214ec17` (Phase 13) at the time of this review. The newer work is local. The source release and a hosted, trained-model demo are two different deliverables.

## What the public source should include

- Python application and ML pipeline code, dashboard assets, dependency manifests, tests, documentation, and the historical-demo Dockerfile.
- The existing attributed CC0 Champions League text snapshots and their verification manifest, plus the five exact Phase 27 normalized CC0 domestic JSON extracts under `data/public_domestic/`. No private domestic inputs, private derived domestic datasets, trained model files, API credentials, private fixture/prediction data, or generated Docker image.
- A narrow `.github/workflows/source-ci.yml` workflow with read-only repository permissions, pinned official checkout/Python actions, no persisted checkout credentials, no provider token, and no artifact upload or deployment. It checks a source-only subset because the full regression suite requires prepared private artifacts. The workflow has not yet run on GitHub.

## Validation

With the development Python 3.12 environment active, run the inventory-only check before staging:

```cmd
python -m src.source_release --inventory-only
```

This checks Git candidates and reachable history for targeted credential/path signatures, validates an explicit source allowlist, reports candidate files/bytes, and does not copy files, execute tests, mutate Git or publish anything. An inventory-only pass is **not** a source test pass.

Run the full source-only validation in a network-isolated environment where permitted:

```cmd
python -m src.source_release
```

It copies only explicitly approved source candidates into a temporary checkout-shaped directory (no `.git`, credentials, private databases or model files), starts a child with a minimal environment and temporary home, disables Python external socket connections and Requests HTTP access, and executes the artifact-independent test subset. The Git history check remains separate; the subset does not create Git commits. Python network restrictions are defense in depth, not an OS network sandbox. A first agent-side validation attempt was interrupted by the execution environment because an unexpected external telemetry request was detected; neither the request source nor payload was verified. The isolation was subsequently strengthened, and the owner completed the offline source-only test run. The existing full local prepared-artifact validation was successful before these source-release tools were added (162 tests, 63 HTTP checks, 13 artifact checks, five targeted Git safety checks).

## Offline validation follow-up

The owner's initial offline validation of 142 source candidates reported 65 passing tests and two failures, with all five targeted Git safety checks passing. Both failures revealed that the historical Champions League season endpoint loaded the trained-model resources even though its results and standings use only the verified archive. The season view now reads `load_snapshot()` directly; the model and forecast code, artifact checks, model fingerprints, and forecast behavior are unchanged. A separate regression test exercises the season API with prediction resources deliberately unavailable. No private model or dataset was added to solve the failures.

The owner-reported offline recheck returned `ready: true` and exit code 0: **68 passed in 22.29 seconds**, 142 candidates (985,685 bytes before documentation-only status updates), five of five targeted Git safety checks passed. The subsequent agent-side read-only inventory matched the tested file count and byte total before these documentation updates. The result is a source-only pass, not a full prepared-artifact, Docker, browser, dependency or live-provider certification.

For future source changes, run the validator from the existing development virtual environment while disconnected from external networks (including VPNs). The agent's Docker and WSL access is denied, so the owner must run offline validation in their terminal.

## Local commit and publication are separate

The agent cannot write the repository's protected `.git` directory. In the owner's terminal, after reviewing the inventory and every changed file:

```cmd
git status --short
git add -A
git diff --cached --stat
git -c core.whitespace=cr-at-eol diff --cached --check
python -m src.source_release --inventory-only
git commit -m "Phase 21-22: Dependency hardening and source release preparation"
```

Stop if the inventory or diff check fails. The command stages all nonignored changes; use explicit paths instead if there are unrelated modifications. Keep this commit local until the review is complete. The previously exposed provider token must be rotated by the owner; use only an ignored local `.env.local` and never send the replacement in chat. Confirm intended use and redistribution rights for all data providers; do not publish derived domestic artifacts or an image. Review unresolved advisory findings and the source-only test result, then obtain explicit owner approval before any public source push. Verify the current remote branch and use a normal fast-forward Git operation; never force-push.

## Remaining hosting gates

The v1.19.3 image build/scan/runtime validation and detailed browser verification have not been supplied. The most recent measured image findings (v1.19.2) remain 40, including two critical and two high. Component-presence evidence helps review applicability but is not a waiver. Public hosting requires a separate security, resource and data-permission review. Source publication does not deploy the application or establish live prediction quality.
