# Phases 24–25 — Public showcase readiness and deployment gate

The full Footbot prediction dashboard remains a private local application. Its public source release (`875ad20`, v1.19.3) passed the owner's 68 source-only tests and the [GitHub Actions source validation](https://github.com/arnavVerma17/Footbot/actions/runs/53106702628). Source publication did not deploy the app. Phase 24 prepares a separate, static, historical UCL showcase that does not serve a prediction API or load domestic model artifacts. Phase 25 prepares a manually triggered Pages deployment workflow; no site has yet been deployed.

## Why a separate public build

| Input or dependency | Readiness decision |
| --- | --- |
| [OpenFootball Champions League](https://github.com/openfootball/champions-league) | The repository declares CC0-1.0. Only the existing verified, attributed main-tournament snapshot is included (2015–16 through 2025–26). No logo, player image or official UEFA branding is copied. |
| [Football-Data.co.uk](https://football-data.co.uk/data.php) | Its data page restricts intended use and explicitly addresses commercial and automated AI training workloads. Obtain clarification for the exact intended usage; do not publish its domestic inputs, derived records or trained binaries. |
| [Football-Data.org](https://www.football-data.org/about) | Terms section 2.3 limits a key to the registered application/domain. No token, imported provider fixtures or live requests belong in the showcase. Confirm applicable terms for any later live deployment. |
| Prepared-artifact Docker backend | Last owner-provided scan of v1.19.2: 40 findings, including two critical and two high. Packaging-tool removal in v1.19.3 has not received a fresh image scan here. The Debian tracker still lists the stable Perl source package as affected by [CVE-2026-151128](https://security-tracker.debian.org/tracker/CVE-2026-151128), [CVE-2026-151129](https://security-tracker.debian.org/tracker/CVE-2026-151129) and [CVE-2026-148636](https://security-tracker.debian.org/tracker/CVE-2026-148636). Previous module-inventory evidence is not a waiver. Public hosting of that backend remains blocked. |

The static bundle avoids those specific **server runtime** and data dependencies; it is not a claim that the underlying Docker image is fixed, that all public hosting is risk-free, or that a legal review has been completed. It intentionally omits predictions, live scores, private data, and runtime AI. The full application remains available locally under its existing profiles.

## Build and preview locally

Use the existing development environment in the project root (no API token or model artifacts required). The output must be new or empty; the generator fails if a mixed or nonempty directory is supplied.

```cmd
python -m src.public_showcase
```

The generated `public-showcase/` directory is Git-ignored. For a new test build in Windows Command Prompt, use `python -m src.public_showcase --output "%TEMP%\footbot-showcase-%RANDOM%"` with a new directory, and preview that fresh folder instead. Do not upload the repository root, the private demo container, `.env.local`, or any mixed build folder. Publish only a single verified five-file bundle.

Verify an existing bundle against the current source and archive before uploading it:

```cmd
python -m src.public_showcase --verify-only
```

The verifier requires exactly five real files, rejects symbolic links, junctions and hard links, and compares every file's size and bytes to a deterministic rebuild. A changed or extra file fails the gate rather than being silently ignored.

For manual local browser testing while disconnected from external networks, run the following command in the owner's terminal, then open `http://127.0.0.1:8010/`. Do not bind Python's development server to a public address or expose its port. Stop it with Ctrl+C when finished.

```cmd
python -m http.server 8010 --bind 127.0.0.1 --directory public-showcase
```

## What the bundle contains

The generator reads the existing hash-verified CC0 snapshots through `src/ucl/data.py` and shares the historical results/table calculation from `src/ucl/history.py`. It never imports the ML model service, examines private domestic inputs, or makes provider requests. `index.html`, `style.css`, `app.js`, `archive.js` and `build-manifest.json` are the only output files. Each content file is hashed in the build manifest; duplicate builds of identical source and data must produce identical bytes. The HTML has a self-only script/style policy and blocks outgoing script connections; the browser updates tables using text nodes rather than raw HTML. Hosting-specific HTTPS and response headers still require post-deployment verification.

The preview exposes season selection, main-tournament historical performance tables, searchable results and pagination, 90-minute club comparison/head-to-head, and title leaders within the archive. It labels computed standings as non-official tie-breaker comparisons. Penalty decisions and extra time are shown separately from regulation results. Data as of 30 May 2026, not live.

## Validation and publication gates

- Local generated bundle passed direct checks: 1,497 matches, 100 clubs, 11 seasons, modern and old stage formats, final outcome, reproducibility, explicit file allowlist, output hashes, rejection of mixed output, and static browser contract. JavaScript syntax checks passed. The owner then reported all **71 Phase 24 source-only tests passed in 16.79 seconds**, with 149 candidates (1,029,118 bytes) and five targeted Git safety checks passing. Phase 25 adds two regression tests for bundle verification and manual workflow policy; direct local checks of the existing and newly generated bundle, tampering/extra-file rejection and the workflow structure passed, but the complete expanded suite remains pending. The 68-test remote run applies only to Phase 23.
- The local 616px browser preview loaded without document overflow or observed console warnings/errors. Changing to 2015–16 showed the grouped table and Real Madrid as champion; filtering Real Madrid returned one row, filtering Finals returned one result, changing clubs and selecting duplicate clubs behaved as expected, and pagination advanced and returned. Desktop and narrower mobile sizes, full accessibility, and deployed-host checks are not yet certified. The preview process was subsequently stopped by the execution environment after an unexpected external telemetry request; its payload and source were not verified. Do not restart the automated preview in that environment without network isolation or explicit authorization.
- Recommended hosting: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) serves static HTML, CSS and JavaScript. `.github/workflows/pages-showcase.yml` is prepared with pinned official actions, manual trigger, build-only default, and exact-commit source CI gate for publication. Its build job installs only PyYAML, builds and verifies the five files in its temporary directory, and uploads only during explicit publication. Its separate deployment job has Pages/OIDC permissions, never checks out local secrets and only runs against the intended public `main` branch. No Pages settings have been changed, and neither the workflow nor a deployment has run remotely. Verify the actual deployed site, artifact scope, HTTPS, security headers, filtering and mobile layout before advertising it.
- Backend deployment remains separate. Complete the fresh v1.19.3 image build, scan, 25 runtime checks, browser verification and applicable data permissions as documented in [dependency audit](DEPENDENCY_AUDIT.md) and [release checklist](RELEASE_CHECKLIST.md). The static showcase is not a substitute for those gates.

## GitHub Pages publication (owner-controlled)

1. Review the new source changes and confirm any exposed provider keys were revoked. Run `python -m src.source_release --inventory-only`, review the staged diff, and commit locally. The new full offline source suite is expected to have 73 tests; obtain a successful source CI result on the exact new `main` commit before enabling publication. Push normally, never force-push. The generated `public-showcase/` directory remains ignored.
2. In the repository's [Pages settings](https://github.com/arnavVerma17/Footbot/settings/pages), set Build and deployment → Source to **GitHub Actions**, not Deploy from a branch. The repository root must never be a Pages artifact. See [GitHub's publishing-source instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
3. In [Actions](https://github.com/arnavVerma17/Footbot/actions), choose **Footbot Pages showcase**, click Run workflow, and select `main`. Unchecked `publish` runs build verification only; it uploads nothing. Confirm this run succeeds.
4. For explicit public deployment, run the same workflow on `main` with `publish` checked. The build job requires a successful pushed Source-only checks workflow for that exact commit. It must verify the isolated directory before upload. The deploy job runs only with the publish input selected and successful build; no push automatically triggers publishing. See [GitHub's custom workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
5. Wait for the deployment job and verify the site at the actual URL returned by GitHub Actions. Expect `https://arnavverma17.github.io/Footbot/` if the default project-site path is used; do not present this as a live address until verified. Check that only the intended static files are available and that interactions, HTTPS, HTTP response headers and the narrow/mobile layout behave as expected. Leave the full private dashboard on loopback.
