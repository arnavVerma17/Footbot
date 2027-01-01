# Phases 24-28 - Public archive and prediction lab

## Phase 28 - Explainable match intelligence (local candidate)

Phase 27 was published from commit `b2e35da`, with [85 passing source tests](https://github.com/arnavVerma17/Footbot/actions/runs/53127487465) and a [successful Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53143052359). All six live competition selectors and winner-only outcomes were checked; no console warnings/errors were observed during those interactions.

Phase 28 adds exact probability-space Shapley feature contributions to the existing public logistic models, computed in the browser over all 32 subsets of five input factors (Elo difference, venue, smoothed points difference, smoothed goal difference and archive experience difference). The reference sets differences to zero and uses a neutral venue. Each subset is evaluated through the same inference function, including neutral orientation averaging and, if selected, winner-only conditioning. Contributions across the five factors add to the selected outcome probability minus the reference probability. The ordering is by absolute magnitude; positive/negative effects are percentage points, not feature importance measured across the training set. A missing/unused feature has zero contribution. These are reference-dependent model explanations, not causal claims or advice. The top-two probability gap is shown as a descriptive model margin, not calibrated confidence.

Historical reliability groups the fixed selected model's top-outcome probabilities into fixed-width intervals (0–40%, then ten-point intervals to 100%). It shows the count, mean predicted probability and observed accuracy in the current probability band, using only held-out matches. Winner-only uses the decisive-match test subset. Empty groups show unavailable; fewer than 30 samples are explicitly marked small. These empirical groups are not individual-match guarantees or new calibration training. Brier score is also exposed alongside the existing log loss and accuracy. No training, selection, forecast or winner-only mathematics was changed.

Connected team comparison shows the most recent up-to-eight archived 90-minute W/D/L results (oldest to newest), existing Elo and smoothed per-game inputs, archived match counts, and aggregate pairwise 90-minute head-to-head wins/draws/goals/last meeting date in the chosen competition. Head-to-head aggregates are descriptive, not model inputs. No meetings produces an explicit empty state. The bundle now includes these compact aggregate records and form sequences from the same verified CC0 sources, not private or live data, domestic raw fixture rows, or provider credentials. The six-file allowlist and security policy remain unchanged.

Build and verify in a new output directory, then preview manually on loopback:

```cmd
python -m src.public_showcase --output public-showcase-phase28
python -m src.public_showcase --verify-only --output public-showcase-phase28
python -m http.server 8013 --bind 127.0.0.1 --directory public-showcase-phase28
```

Open `http://127.0.0.1:8013/`. Verify all six leagues, both prediction modes, target explanation switching, venue and swap controls, duplicate selection, head-to-head empty state, keyboard and responsive layout. Use the isolated source test and the existing exact-commit CI / manual Pages gates before publishing. Phase 29 should address secure hosting, permissible data and live-provider readiness, and Phase 30 targets full-stack deployment **only after** these gates pass. Full backend functionality remains local; no new public server, paid service, live feed or credentials have been enabled.

Local validation evidence: the focused 20-test public prediction/showcase suite passed, including exact Shapley parity against an independent permutation-based Python oracle, chronological reliability reconstruction and six-competition head-to-head/form totals. The Phase 28 output was generated with six files (699,671 bytes); read-only checks confirmed all five content hashes and sizes match its manifest. Comparison with the existing Phase 27 output confirmed all six inference models' weights, feature columns, original club context values and test accuracy are unchanged. The automated broader source release/build-verification runs were stopped by the environment after an unexpected external telemetry attempt; no successful full source gate or fresh-process verifier result is claimed. The owner should complete those commands and browser checks locally before staging or publication.

Owner-started loopback preview browser QA subsequently passed all twelve competition/mode combinations: five feature rows, two team cards, head-to-head and probability-band reliability rendered for each. The draw explanation reset correctly in winner-only mode, a neutral swap preserved both teams' displayed probabilities, a pair without recorded meetings displayed an explicit empty state, duplicate clubs hid the stale result and showed a message, and restoring distinct clubs recovered normally. At effective client widths 305, 375 and 1425 pixels (320, 390 and 1440 viewport overrides) there was no document, driver-row or team-card horizontal overflow on the checked matchup. No console warning or error was observed; this is not a complete accessibility or browser-security audit. The owner's source-release and fresh-process verifier output have not yet been inspected.

## Phase 27 - Domestic models and winner-only mode

The [Phase 26 Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53113268210) succeeded at commit `ca1053e`; [source CI](https://github.com/arnavVerma17/Footbot/actions/runs/53112859587) passed 78 tests. The live site was browser-checked with home/neutral/swap controls and model metrics. Phase 27 is deployed, superseded locally by the Phase 28 candidate above.

The independent domestic models use normalized extracts of completed full-time results from [OpenFootball football.json](https://github.com/openfootball/football.json/tree/d2e7f3a19cc33c927bc094a6206e6251475cfa20), pinned to revision `d2e7f3a19cc33c927bc094a6206e6251475cfa20`. Its [license file](https://github.com/openfootball/football.json/blob/d2e7f3a19cc33c927bc094a6206e6251475cfa20/LICENSE.md) declares CC0 1.0. The five local JSON extracts retain original source paths and Git blob IDs, with normalized-file SHA-256 checks in `src/public_domestic.py`. The loader verifies full round robin schedules, valid dated results, no duplicate fixtures, and expected club counts. The French club aliases are explicitly enumerated. This is structural verification, not independent confirmation of every historical score or a legal opinion. No restricted Football-Data.co.uk data, provider data or private model artifact is used.

| Competition | Total results | Latest complete included season | 3-way historical test accuracy | Conditional winner accuracy (decisive test matches) |
| --- | ---: | --- | ---: | ---: |
| Premier League | 1,900 | 2024-25 | 53.42% | 70.73% (287) |
| La Liga | 1,900 | 2024-25 | 54.21% | 72.79% (283) |
| Bundesliga | 1,530 | 2024-25 | 49.67% | 66.38% (229) |
| Serie A | 1,520 | 2023-24 | 53.95% | 76.49% (268) |
| Ligue 1 | 1,752 | 2024-25 | 54.25% | 68.03% (244) |
| Champions League (existing) | 1,497 | 2025-26 | 59.79% | 71.07% (318) |

All domestic extracts start in 2020-21. The 2025-26 source exports and Serie A 2024-25 have missing full-time results at the pinned revision and are intentionally excluded; no data is imputed. Four models train on 2020-21 through 2022-23, validate on 2023-24 and test on 2024-25; Serie A trains through 2021-22, validates on 2022-23 and tests on 2023-24. Model selection uses only validation log loss. Cross-league comparisons are not supported: each competition uses its own Elo/form contexts, coefficients and report; its historical archive may contain relegated clubs. Current fixtures, rosters, injuries and transfers are not represented.

Winner-only mode computes home = P(home)/(P(home)+P(away)), away analogously and hides draw; the original draw probability remains visible. The conditional test uses only the historical matches with a 90-minute winner, with a separate baseline. A higher accuracy on this easier subset does **not** mean the three-way model improved or that a real match cannot draw. Equal probabilities remain a tie in model preference. This is not a knockout qualification, extra-time or penalty shootout model.

The public bundle still contains exactly six files; the domestic predictions export only numerical weights, club contexts and aggregate evaluations, not the raw domestic results. The UCL history is unchanged. At this phase the private FastAPI/Docker application is unchanged. New local output: `python -m src.public_showcase --output public-showcase-phase27-final`; verify with `python -m src.public_showcase --verify-only --output public-showcase-phase27-final` and preview manually on a new loopback port, e.g. `python -m http.server 8012 --bind 127.0.0.1 --directory public-showcase-phase27-final`. Use the exact-commit CI and manual Pages workflow publication gates below.

The following sections record earlier phase decisions and historical validation results; Phase 27 supersedes statements describing the static showcase as UCL-only.

The full Footbot prediction dashboard remains private. Phase 24-25's commit `a02149d` passed [source CI (73 tests)](https://github.com/arnavVerma17/Footbot/actions/runs/53108793993), the [build-only workflow](https://github.com/arnavVerma17/Footbot/actions/runs/53108996923) and [Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53109123909). The historical archive is live at https://arnavverma17.github.io/Footbot/ with HTTPS enforced. Phase 26 prepares a new static build with a real CC0-trained browser prediction model; this update is local and has not been deployed.

## Why a separate public build

| Input or dependency | Readiness decision |
| --- | --- |
| [OpenFootball Champions League](https://github.com/openfootball/champions-league) | The repository declares CC0-1.0. Only the existing verified, attributed main-tournament snapshot is included (2015–16 through 2025–26). No logo, player image or official UEFA branding is copied. |
| [Football-Data.co.uk](https://football-data.co.uk/data.php) | Its data page restricts intended use and explicitly addresses commercial and automated AI training workloads. Obtain clarification for the exact intended usage; do not publish its domestic inputs, derived records or trained binaries. |
| [Football-Data.org](https://www.football-data.org/about) | Terms section 2.3 limits a key to the registered application/domain. No token, imported provider fixtures or live requests belong in the showcase. Confirm applicable terms for any later live deployment. |
| Prepared-artifact Docker backend | Last owner-provided scan of v1.19.2: 40 findings, including two critical and two high. Packaging-tool removal in v1.19.3 has not received a fresh image scan here. The Debian tracker still lists the stable Perl source package as affected by [CVE-2026-151128](https://security-tracker.debian.org/tracker/CVE-2026-151128), [CVE-2026-151129](https://security-tracker.debian.org/tracker/CVE-2026-151129) and [CVE-2026-148636](https://security-tracker.debian.org/tracker/CVE-2026-148636). Previous module-inventory evidence is not a waiver. Public hosting of that backend remains blocked. |

The static bundle avoids those specific **server runtime** and data dependencies; it is not a claim that the underlying Docker image is fixed, that all public hosting is risk-free, or that a legal review has been completed. Phase 26 includes only a numeric model trained from the CC0 UCL archive and its derived club context. It intentionally omits live scores, domestic inputs, provider access, private artifacts and a public server. The full application remains available locally under its existing profiles.

## Build and preview locally

Use the existing development environment in the project root (no API token or model artifacts required). The output must be new or empty; the generator fails if a mixed or nonempty directory is supplied.

```cmd
python -m src.public_showcase --output public-showcase-phase26
```

The generated `public-showcase/` and `public-showcase-phase26/` directories are Git-ignored. The latter preserves the previous local preview. For a new test build in Windows Command Prompt, use `python -m src.public_showcase --output "%TEMP%\footbot-showcase-%RANDOM%"` with a new directory, and preview that fresh folder instead. Do not upload the repository root, the private demo container, `.env.local`, or any mixed build folder. Publish only a single verified six-file bundle.

Verify an existing bundle against the current source and archive before uploading it:

```cmd
python -m src.public_showcase --verify-only --output public-showcase-phase26
```

The verifier requires exactly six real files, rejects symbolic links, junctions and hard links, and compares every file's size and bytes to a deterministic rebuild. A changed or extra file fails the gate rather than being silently ignored.

For manual local browser testing while disconnected from external networks, run the following command in the owner's terminal, then open `http://127.0.0.1:8011/`. Do not bind Python's development server to a public address or expose its port. Stop it with Ctrl+C when finished.

```cmd
python -m http.server 8011 --bind 127.0.0.1 --directory public-showcase-phase26
```

## What the bundle contains

The generator reads the existing hash-verified CC0 snapshots through `src/ucl/data.py` and shares the historical results/table calculation from `src/ucl/history.py`. `src/ucl/public_prediction.py` trains a separate model without importing the local ML model service, examining private domestic inputs, making provider requests or loading model binaries. `index.html`, `style.css`, `app.js`, `prediction.js`, `archive.js` and `build-manifest.json` are the only output files. Each content file is hashed in the build manifest; duplicate builds of identical source and data in the same Python environment must produce identical bytes. The HTML has a self-only script/style policy and blocks outgoing script connections; the browser updates tables using text nodes rather than raw HTML. Hosting-specific HTTPS and response headers still require post-deployment verification.

The preview exposes season selection, main-tournament historical performance tables, searchable results and pagination, 90-minute club comparison/head-to-head, and title leaders within the archive. It labels computed standings as non-official tie-breaker comparisons. Penalty decisions and extra time are shown separately from regulation results. Data as of 30 May 2026, not live.

### Phase 26: actual trained ML inference

The fixed-step L2-regularized multinomial logistic classifier is trained from 994 regulation-time matches (2015-16 to 2022-23). It compares Elo-only and Elo + form candidates using 125 validation matches (2023-24), selects by validation log loss, and evaluates the selected fixed weights on 378 later matches (2024-25 and 2025-26). Each date's features are generated before any results on that date update state. There is no test-outcome refit; earlier completed matches update the context for later ones. The browser evaluates the softmax over numeric coefficients and latest UCL-only Elo, form and experience contexts. This is an independently trained public model, not a compressed version of the private scikit-learn model.

| Model | Test accuracy | Test log loss | Test Brier score |
| --- | ---: | ---: | ---: |
| Selected Elo + form logistic (v2) | 59.79% | 0.93683 | 0.55164 |
| Training class frequency | 50.53% | 1.01337 | 0.61177 |

Users can choose any two distinct archived clubs, swap home/away, or simulate neutral venues. Probabilities sum to 100% after display rounding; the panel shows the historical accuracy, baseline, evaluation period, ratings, last seen date, and limited/older history warnings. The held-out test is retrospective, not independent live performance; the data is frozen through 30 May 2026 and does not reflect squad changes, injuries or transfers. No wagering guidance or fixture qualification predictions are provided. The separate public model uses only a numeric JSON-compatible payload, no joblib, pickle, network calls or runtime AI service. Phase 26's initial direct build and separate-process verification both passed with exactly six files (398,271 bytes at that source revision). Direct Python/Node parity passed all 19,800 ordered distinct-club and venue combinations (maximum absolute probability error 2.22e-16); all rounded outputs summed to 100. The verifier rejected an extra file and a changed prediction script; same-day/prefix leakage checks, invalid club checks, JavaScript syntax and all five targeted Git inventory checks passed for 153 candidates. The owner passed the full 78-test source suite on the initial candidate. Browser QA exposed order sensitivity for a neutral venue: v2 averages the probabilities of both club orientations (after aligning outcome labels), and uses this exact inference policy in validation and historical testing. The updated parity check passed all 19,800 combinations, including the rounded neutral-swap checks; amended source validation and deployment are pending.

## Validation and publication gates

- Phase 24's local generated bundle passed direct checks and the owner's 71 source-only tests. Phase 25 passed 73 source-only tests in GitHub Actions. Phase 26 adds five source tests covering temporal separation, model constraints, benchmark, optimizer determinism and Python/JavaScript parity. The initial 78-test source-only gate passed in the owner's 17.21-second run; rerun the amended suite after the neutral-venue symmetry fix.
- The local 616px browser preview loaded without document overflow or observed console warnings/errors. Changing to 2015–16 showed the grouped table and Real Madrid as champion; filtering Real Madrid returned one row, filtering Finals returned one result, changing clubs and selecting duplicate clubs behaved as expected, and pagination advanced and returned. Desktop and narrower mobile sizes, full accessibility, and deployed-host checks are not yet certified. The preview process was subsequently stopped by the execution environment after an unexpected external telemetry request; its payload and source were not verified. Do not restart the automated preview in that environment without network isolation or explicit authorization.
- Hosting: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) serves static HTML, CSS and JavaScript. `.github/workflows/pages-showcase.yml` uses pinned official actions, manual trigger, build-only default, and exact-commit source CI gate for publication. Its build job installs only PyYAML, builds and verifies the six files in its temporary directory, and uploads only during explicit publication. Its separate deployment job has Pages/OIDC permissions, never checks out local secrets and only runs against the intended public `main` branch. Phase 25 deployment succeeded and the HTTPS site loaded; club search and season selection worked, with no observed browser warnings/errors. Phase 26 deployment is pending. Verify its actual deployed site, artifact scope, HTTPS, inference, security headers and mobile layout before advertising the new prediction feature.
- Backend deployment remains separate. Complete the fresh v1.19.3 image build, scan, 25 runtime checks, browser verification and applicable data permissions as documented in [dependency audit](DEPENDENCY_AUDIT.md) and [release checklist](RELEASE_CHECKLIST.md). The static showcase is not a substitute for those gates.

## GitHub Pages publication (owner-controlled)

1. Review the new source changes and confirm any exposed provider keys were revoked. Run `python -m src.source_release` and `python -m src.source_release --inventory-only`, review the staged diff, and commit locally. Phase 26's source suite is expected to have 78 tests with Node.js installed; obtain a successful source CI result on the exact new `main` commit before enabling publication. Push normally, never force-push. The generated showcase directories remain ignored.
2. In the repository's [Pages settings](https://github.com/arnavVerma17/Footbot/settings/pages), set Build and deployment → Source to **GitHub Actions**, not Deploy from a branch. The repository root must never be a Pages artifact. See [GitHub's publishing-source instructions](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site).
3. In [Actions](https://github.com/arnavVerma17/Footbot/actions), choose **Footbot Pages showcase**, click Run workflow, and select `main`. Unchecked `publish` runs build verification only; it uploads nothing. Confirm this run succeeds.
4. For explicit public deployment, run the same workflow on `main` with `publish` checked. The build job requires a successful pushed Source-only checks workflow for that exact commit. It must verify the isolated directory before upload. The deploy job runs only with the publish input selected and successful build; no push automatically triggers publishing. See [GitHub's custom workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
5. Wait for the deployment job and verify the site at the actual URL returned by GitHub Actions. Expect `https://arnavverma17.github.io/Footbot/` if the default project-site path is used; do not present this as a live address until verified. Check that only the intended static files are available and that interactions, HTTPS, HTTP response headers and the narrow/mobile layout behave as expected. Leave the full private dashboard on loopback.
