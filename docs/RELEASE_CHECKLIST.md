# Footbot v1.19.0 release checklist

Phase 19 is a **local release candidate**, not an announced public deployment. Run all commands from the project directory in PowerShell, using the existing Python 3.12 virtual environment and authorized prepared historical artifacts.

## 1. Offline validation

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m src.release_check --git-safety
.\.venv\Scripts\python.exe -m src.release_smoke
```

Require all tests and both reports to pass. The HTTP runner launches its own loopback demo, not the long-running application. Neither check certifies actual browser rendering, provider access or production security.

## 2. Fresh private-provider validation

Keep the token in the local ignored `.env.local` or process environment. Never add it to a command history, commit, screenshot, or release artifact. Run the following individually, continuing only if each command succeeds **and** its JSON `pipeline_run.status` is `success`. Pause between requests; obey provider retry/backoff and account limits. A degraded result or error must be diagnosed, not counted as a pass.

```powershell
.\.venv\Scripts\python.exe -m src.live sync --competition Premier_League
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition La_Liga
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Serie_A
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Bundesliga
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Ligue_1
Start-Sleep -Seconds 60
.\.venv\Scripts\python.exe -m src.live sync --competition Champions_League
.\.venv\Scripts\python.exe -m src.live doctor
```

All six competitions have been imported at least once in the owner’s environment. A reviewed canonical-name correction can be previewed with `python -m src.live review-identities --competition La_Liga` and applied with the additional `--apply` flag after stopping the server/worker. It appends a revision and does not refresh data age or resolve missing scores; restart before predicting, and rerun `doctor`. Inspect each audit's coverage, required seasons, freshness and exact identity gaps. Manual sync does not enable automatic prediction recording. Do not use historical results as prospective forecasts; keep all private data and diagnostics local.

## 3. Browser verification

**Observed on the running v1.16.2 Docker demo (30 December 2026):** all nine historical workspaces loaded; Liverpool–Chelsea prediction, Champions League historical dominance view, both 1,000-trial tournament simulations and tactical analysis returned results. Ratings, profile, head-to-head, model and monitoring reports rendered. At 320px and 390px the navigation had its own horizontal scroll and the document width stayed within the client width; at 1440px the document width also fit. The demo hid private navigation and the UCL imported-fixture panel. No console error was observed during the checked interactions. Full accessibility, keyboard, error/empty-state, export download and private local-mode browser verification remain outstanding.

Start `.\.venv\Scripts\python.exe app.py`. Open `http://127.0.0.1:8000/`. Verify each workspace, actual prediction inputs, tournament simulations, keyboard navigation, CSV exports where applicable, and the local data-provider credit. Inspect at desktop and at 390px and 320px mobile widths: all navigation buttons should be reachable, with the nav itself scrollable rather than widening the page. Test loading, errors and empty data. In demo mode confirm private tabs and the UCL imported-fixture panel are absent. Record screenshots only after confirming they contain no private data. Only the interactions recorded above are verified; do not infer the remaining checks passed.

## 4. Local container verification

**Observed in the owner's terminal on 30 December 2026:** `docker build -t footbot:1.16.2 .` finished all 18 build steps. The named `footbot-preview` container ran with its health status `healthy` and loopback-only port `127.0.0.1:8000`; `/readyz` returned `ready:true`, `mode:demo`, `version:1.16.2` and all 13 artifact checks passed. Browser testing used this running container. Inspect the effective runtime user, readonly flag and the private-route HTTP response separately before recording those as verified.

With Docker Desktop running, after successful preparation of authorized historical artifacts and review of data rights:

```powershell
docker build -t footbot:1.19.0 .
docker run --rm --name footbot-preview --read-only --tmpfs /tmp -p 127.0.0.1:8000:8000 footbot:1.19.0
```

Stop any existing server on port 8000 first. Check `/healthz`, `/readyz`, historical views and denied private endpoints in the running container. Confirm the non-root process and read-only filesystem work, and repeat the browser checks. Do not push the image or publish the demo merely because a local build passes.

## 5. Phase 19 security release gates

Review [the fourteen-item audit](SECURITY_AUDIT.md). The earlier container and browser observations refer to 1.16.2, not the hardened 1.19.0 image. Rebuild the latter, verify its non-root/read-only configuration and readiness and retest denied private routes and unexpected static files. Rotate the provider token previously shared outside the local environment; keep the replacement in ignored `.env.local`. Run the targeted Git check; also obtain a current vulnerability advisory scan of Python dependencies and the built image before any public hosting. Dependency consistency alone is not a vulnerability scan.

## 6. Source release and hosting are separate decisions

- Confirm intended use and redistribution permissions for [Football-Data.co.uk historical inputs](https://www.football-data.co.uk/data.php) and [Football-Data.org](https://www.football-data.org/client/register). The CC0 Champions League archive is separately attributed in its manifest. Do not publish domestic derived data, model artifacts or a hosted image without permission for the intended use. A source-only portfolio release does not grant data-use rights.
- Review the local diff, staged files and targeted Git safety report. Ensure local credentials, SQLite caches, domestic datasets, derived artifacts and model binaries remain excluded. A targeted scan is not a comprehensive security review.
- Commit the tested phase locally. Push only the reviewed source release after the owner explicitly approves it. Hosted deployment is a separate later decision requiring verified data rights, resources, container execution and browser checks.
- Continue gathering actual prospective predictions privately, grouped by version and recording policy. Avoid promising live accuracy on the basis of historical tests.

