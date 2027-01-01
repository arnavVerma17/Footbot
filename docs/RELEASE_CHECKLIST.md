# Footbot v1.19.3 release checklist

**Phase 30 public service gate is separate:** see [PUBLIC_BACKEND.md](PUBLIC_BACKEND.md) for the historical-only runtime package, server-integrated UI, local preflight, exact-commit Linux dependency audit and prospective hosting plan. The prepared-artifact gates below still govern the private app. Do not deploy the private `app.py` or its Docker image as the new public service.

Phase 23 successfully published the source at `875ad20` and passed the GitHub Actions source check. Phase 27 deployed the six-competition [CC0-only static prediction showcase](PUBLIC_SHOWCASE.md) and Phase 28 prepares explainable predictions and matchup analytics. These prepared-artifact and full backend hosting gates are still required before exposing the private prediction server. Static hosting does not remediate its remaining vulnerabilities. Phase 29 targets backend hosting readiness; Phase 30 is the conditional full-stack deployment target.

Phase 22 is **source-only release preparation**, not an announced public deployment. See [source release](SOURCE_RELEASE.md) for the separate source inventory, isolated tests and publication approval gates. Run the following hosting/prepared-artifact commands from the project directory in PowerShell, using the existing Python 3.12 virtual environment and authorized prepared historical artifacts. See [dependency audit](DEPENDENCY_AUDIT.md) for the baseline scan, fixes and unresolved findings.

## 1. Offline validation

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade -r requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip check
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

**Phase 20 runtime gate: passed on the owner's terminal (v1.19.0).** The freshly recreated `footbot-preview` container used `footbot:1.19.0`, was healthy, published only `127.0.0.1:8000`, and `python -m src.verify_container` returned `ready: true` with all 19 checks passing. This verifies the current tagged image, non-root process, read-only root, no privileged mode/extra capabilities, no persistent/host mounts or injected provider token, demo mode, all 13 historical artifacts, security headers and historical HTTP availability. The owner's server log independently shows startup completed, the health/readiness/homepage/overview returned HTTP 200, and all seven private/unlisted probes returned HTTP 403. An earlier image-identity failure was resolved by rebuilding and recreating the container; an immediate post-start check failed while it was initializing, then passed once healthy. Browser, advisory, provider and public deployment gates remain separate.

With Docker Desktop running, after successful preparation of authorized historical artifacts and review of data rights:

```powershell
docker build --pull -t footbot:1.19.3 .
docker run --rm --name footbot-preview --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges=true -p 127.0.0.1:8000:8000 footbot:1.19.3
```

Stop any existing server on port 8000 first. Once Docker reports the new container healthy, open a second terminal in the project directory and run:

```powershell
.\.venv\Scripts\python.exe -m src.verify_container
```

This read-only host-side command compares the container against the current tagged image and app version, checks its health, loopback-only port mapping, effective process UID, read-only root, dropped capabilities, no-new-privileges, mounts and absence of a provider token, verifies absence of pip, setuptools/pkg_resources, ensurepip and pytest in the runtime, confirms all 13 artifact readiness checks, and probes historical HTTP access and denied private endpoints (25 checks total for v1.19.3). It exits nonzero if any check fails; it never prints Docker environment variables or HTTP response bodies. Run it on the Docker host, not inside the image. A passing report is local runtime evidence only. Repeat the browser checks separately. Do not push the image or publish the demo merely because a local build passes.

## 5. Phase 21 dependency and security release gates

Review [the fourteen-item audit](SECURITY_AUDIT.md) and [dependency audit](DEPENDENCY_AUDIT.md). The hardened v1.19.0 container passed the owner's 19 runtime checks above but its image scan returned 44 findings (2 critical, 1 high, 13 medium, 28 low). The owner's v1.19.1 and v1.19.2 rescans both found 40 vulnerabilities (2 critical, 2 high, 8 medium, 28 low). The v1.19.2 build and Perl inventory passed; Module::Load and CPAN::Meta::YAML were not found in default search paths, but File::Path was present. The remaining findings are not waived. The patched local pip's vendor inventory still names setuptools 70.3.0; v1.19.3 eliminates the entire unused packaging tools from the serving filesystem rather than altering scanner metadata. It requires a fresh build, runtime check and scan. Use `--pull --no-cache` when explicitly reevaluating available base security updates. Previous detailed browser observations still refer to 1.16.2. Rotate the provider token previously shared outside the local environment; keep the replacement in ignored `.env.local`. Run the targeted Git check. Dependency consistency alone is not a vulnerability scan.

Run the [PyPA pip-audit](https://github.com/pypa/pip-audit) scanner in an isolated temporary environment to avoid changing Footbot's dependencies. These commands require network access to the package and advisory services:

```powershell
$auditEnv = Join-Path $env:TEMP ('footbot-audit-' + [guid]::NewGuid().ToString('N'))
.\.venv\Scripts\python.exe -m venv $auditEnv
& "$auditEnv\Scripts\python.exe" -m pip install --upgrade -r requirements-bootstrap.txt
& "$auditEnv\Scripts\python.exe" -m pip install pip-audit
$env:PIPAPI_PYTHON_LOCATION = (Resolve-Path .\.venv\Scripts\python.exe).Path
& "$auditEnv\Scripts\python.exe" -m pip_audit --strict --path "$PWD\.venv\Lib\site-packages"
Remove-Item Env:PIPAPI_PYTHON_LOCATION
docker scout cves --exit-code local://footbot:1.19.3
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges=true footbot:1.19.3 python -m src.base_inventory
docker scout recommendations local://footbot:1.19.3
```

For Windows Command Prompt (`cmd.exe`) with the project `.venv` active, use these equivalent commands instead of the PowerShell block:

```cmd
set "FOOTBOT_AUDIT_ENV=%TEMP%\footbot-audit-%RANDOM%-%RANDOM%"
python -m venv "%FOOTBOT_AUDIT_ENV%"
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip install --upgrade -r requirements-bootstrap.txt
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip install pip-audit
set "PIPAPI_PYTHON_LOCATION=%CD%\.venv\Scripts\python.exe"
"%FOOTBOT_AUDIT_ENV%\Scripts\python.exe" -m pip_audit --strict --path "%CD%\.venv\Lib\site-packages"
set "PIPAPI_PYTHON_LOCATION="
docker scout cves --exit-code local://footbot:1.19.3
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges=true footbot:1.19.3 python -m src.base_inventory
docker scout recommendations local://footbot:1.19.3
```

The first audit explicitly targets the installed Windows Python environment; [Docker Scout](https://docs.docker.com/reference/cli/docker/scout/cves) checks the built local Linux image, including its base packages. Confirm the target interpreter and review all findings and skipped packages; scanner errors or ambiguity, missing advisory data, and remaining unfixed findings are **not** passing results. Do not automatically upgrade or ignore findings: review compatibility, rebuild and rerun tests after fixes. Do not upload or publish the container image or raw data to an external service to obtain an audit. If Scout requires an unavailable service or account, keep the image gate pending. The prior reported Perl findings still block public hosting until patched or formally reviewed; source-only release and public hosting are separate decisions.

## 6. Source release and hosting are separate decisions

- Confirm intended use and redistribution permissions for [Football-Data.co.uk historical inputs](https://www.football-data.co.uk/data.php) and [Football-Data.org terms](https://www.football-data.org/about). The historical source describes private use and restrictions on commercial or heavy automated AI training usage; the API terms apply a key to one application. Do not assume free access means unrestricted redistribution, training or hosting. Obtain clarification on the exact training and public demonstration use before expanding downloads or publishing artifacts. The CC0 Champions League archive is separately attributed in its manifest. Do not publish domestic derived data, model artifacts or a hosted image without permission for the intended use. A source-only portfolio release does not grant data-use rights.
- Review the local diff, staged files and targeted Git safety report. Ensure local credentials, SQLite caches, domestic datasets, derived artifacts and model binaries remain excluded. A targeted scan is not a comprehensive security review.
- Commit the tested phase locally. Push only the reviewed source release after the owner explicitly approves it. Hosted deployment is a separate later decision requiring verified data rights, resources, container execution and browser checks.
- Continue gathering actual prospective predictions privately, grouped by version and recording policy. Avoid promising live accuracy on the basis of historical tests.

