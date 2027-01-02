# Football Match Prediction & Analytics Engine

A Python machine-learning project for pre-match probabilities across the Premier League, La Liga, Serie A, Bundesliga, and Ligue 1. The local historical dataset contains **18,011 matches from August 2015 to May 2025**. This project is an analytics experiment, not a live score or betting system.

## Current milestone: Phase 36 - Multi-page public application (local candidate, validation pending)

The user requested full application navigation instead of the long Champions League-focused single-page showcase. Public API v1.6.0 now generates 15 distinct HTML workspaces at fixed routes: overview, match predictor, domestic league directory and five league pages, Champions League, team intelligence, fixture center, tactics, tournaments, model lab and monitoring. Each serves only its own interactive panels, with the existing shared verified archive and same-origin scripts. The default prediction and general-purpose analysis controls favor Premier League on the hosted pages; Champions League keeps its separate historical analysis and tournament scope. Existing hosted hash links resolve to the relevant new page. The static Pages showcase remains unchanged.

Team intelligence adds a read-only competition-scoped archive endpoint for Elo rankings, two distinct club profiles, recent form and head-to-head. The browser checks the selected clubs, snapshot, ranking membership and order, and the profile/rating agreement, and hides old output on selection change. No new dependencies, provider permissions, private artifacts, data collection, resource plans or deployment changes. Current-form results, live scores, prospective tracking and the private pipeline still require their own authorization and infrastructure.

The Phase 35 r3 browser smoke check passed on the owner-started preview. For Phase 36 the owner subsequently reported **117/117 isolated source tests** and all five targeted Git checks passing, and the running v1.6.0 preview returned all eleven readiness checks. All 15 new pages were visited, with successful team intelligence across six competitions, model predictions, score scenarios, both 1,000-trial simulations, model comparison, monitoring, historical league/UCL filters, disabled fixture state, legacy URL and browser history; representative desktop/mobile widths fit the document. See the release checklist for exact observations. The local automated syntax/preflight attempt was previously blocked by unexpected external Visual Studio telemetry with unknown payload; do not retry that execution or expose project data. Staged review, approved publication, Linux CI and deployed checks remain outstanding; the existing deployed v1.3.0 remains unaffected.

## Phase 35 - Historical tournament, scoreline and monitoring workstations (local candidate)

Public API v1.5.0 extends the Phase 34 hosted dashboard with four read-only scenario endpoints and three new workspaces. Six separate independent-Poisson models use the last 12 archived regulation-time scores per club with shrinkage toward the running competition goal rate and a historical venue adjustment. Scoreline and both-score/three-or-more-goal probabilities, baseline vs 80–120% hypothetical goal-intensity changes, and exact-score log loss, outcome accuracy and goal-error retrospective tests are included. They neither replace the classifier nor claim shot-level expected goals or learned tactical effects. Each test-day forecast precedes all same-day outcomes.

The custom UCL 4/8/16-club bracket simulates two-leg aggregate ties before a neutral single final, with independent extra-time goals and 50/50 penalties, no away-goals rule. A separate 36-club league-stage simulation reuses the verified 2024–25/2025–26 historical fixture identities and **only preseason goal state**, ranking by points, goal difference, goals scored and random residual ties. Trial budgets are 250/500/1,000, with an explicit reproducible seed; the service separately caps simulation requests to 20 global and 12 per transport peer per minute. This is not an official UEFA simulator or a current tournament prediction.

Monitoring compares each held-out season's logistic/boosted/ensemble accuracy, log loss and Brier scores, and computes feature-bucket total variation against fixed training quartiles with an explicit 30-match review sample indicator. There are no automatic drift alerts, live result ingestion, private-state exports or prospective accuracy claims. All new UI/server resources are in the existing exact public runtime and use verified CC0 data only; no added dependencies or cloud resources. The offline Pages UI stays unchanged.

Evidence: the corrected exact 41-file runtime package verified (901,731 bytes), and its standalone `--check` returned **11/11 readiness checks**, v1.5.0, 8 served files (912,194 bytes). All three JavaScript syntax checks passed. The owner's offline source regression passed **114/114 tests** in 28.72 seconds and all five targeted Git safety checks after fixing the fixture model identity contract. Browser QA, Linux runtime CI/dependency audit and resource measurements remain pending. No new publication or service has been triggered. Phase 36 is the combined validation, browser QA, resource/security gate and deployment of this public feature set only after both candidates pass; provider-derived current form and durable forecast history remain permission-gated.

## Phase 34 - Public workstation and multi-model prediction (local candidate)

The hosted-only v1.4.0 shell adopts the original dashboard's graphite surfaces, desktop side navigation and responsive match lab. It retains all Phase 33 sections and adds an actual model selector plus a Model Lab comparison across all six competitions. Inference supports the existing Elo/form logistic model, a deterministic 24-round multiclass gradient-boosted tree model, and a convex logistic/tree ensemble. Each uses the same verified CC0 archive, chronological splits and archived team state. Blend weight and recommendation are selected on three-way validation log loss; test metrics and conditional winner-only metrics are reported separately. All variants support both outcome modes, neutral-venue symmetry and exact five-factor probability-space explanations. Existing fixture-linked estimates and the Phase 33 performance view still use the original logistic models; the offline Pages build retains the original lightweight UI and inference.

No dependencies, private model binaries, provider calls or cloud services are added. This is the first step toward full public feature parity, not the private application itself. The original Random Forest, XGBoost and hybrid artifacts cannot be hosted by simply exposing the local application: data rights, generated-artifact licensing, security and host memory/startup remain separate gates. Phase 35 targets public-safe tournament, scoreline, tactical and monitoring workspaces; Phase 36 targets final resource/security testing and full public feature deployment where gates pass. Live result-derived feature state and prospective history still require explicit provider authorization.

The local v1.4.0 preflight passed nine readiness checks; the 38-file runtime package passed exact-byte verification. JavaScript syntax checks passed. The combined v1.5.0 owner-run offline regression subsequently passed 114 tests; the automated preview launch was stopped after an unexpected external Visual Studio telemetry connection was detected. Browser QA remains pending. Do not bypass that environment safeguard. No Phase 34 commit, push or deployment has been made.

## Phase 33 - Fixture-linked historical predictions & performance dashboard (deployed)

Public API v1.3.0 adds explicit archive-club links on cached fixtures. Only a fresh, unchanged observation of a future fixture with two distinct archive clubs can be used in `/api/public/fixture-predict`; both outcome modes use exactly the existing fitted historical model. It does not fetch provider results, extrapolate missing seasons, guess unmatched clubs, or record prospective forecasts. The hosted UI displays the model snapshot age and club last-seen dates alongside the schedule. A new historical model-performance workspace compares the six models with the frequency baselines, displays chronological test windows/sample sizes, and includes per-competition calibration bands in both modes. Available in the offline archive as well; fixtures remain hosted-only. See [public backend](PUBLIC_BACKEND.md#phase-33---fixture-linked-historical-predictions-and-model-performance).

The owner has not confirmed permission for using completed provider results as derived features or keeping a forecast/result history. True recent-result state updates and durable prospective evaluation are deliberately deferred; no new provider request or cloud resource is introduced.

Commit `9831a17` passed 109 source-only tests and both GitHub workflows, including the installed-runtime advisory scan. Render deployed v1.3.0 with eight readiness checks and fixture access enabled. The production verification retrieved 59 upcoming fixtures (46 archive-linked), with Bundesliga unavailable during that observation, and verified three-way/winner-only fixture inference and the six-row performance and seven-bin calibration views.

## Phase 32 - Domestic season intelligence & upcoming fixtures (deployed)

Five domestic leagues now have 24 completed seasons with searchable computed standings, match/goal statistics, club venue splits and season-end last-five results. The data is derived from the same 8,602 verified CC0 match records used by the public models. A new optional upcoming-fixture worker uses the owner's confirmed authorized Render domain, fixed football-data.org competition endpoints, 15-minute refresh cycles, in-memory expiry, and a cache-only read endpoint. Commit `75865b7` passed 108 source tests and the Linux runtime and dependency audit. The Render v1.2.0 deployment passed eight historical checks; after the owner securely configured the credential, all six provider competition snapshots were fresh and 59 upcoming fixtures were returned in the seven-day window. The hosted Premier League fixture selector displayed 20 entries. This is a point-in-time verification, not a permanent coverage guarantee. See [public backend](PUBLIC_BACKEND.md#phase-32--domestic-season-intelligence-and-upcoming-fixture-feed).

## Phase 31 - Historical backend deployment (live)

Commit `8ce9de6` passed [source CI (102 tests)](https://github.com/arnavVerma17/Footbot/actions/runs/53155440089) and [Linux runtime CI](https://github.com/arnavVerma17/Footbot/actions/runs/53155439934), including the installed-runtime advisory scan. The approved Render Free service in Singapore is live at https://footbot-historical.onrender.com/ with Python 3.12.16, auto-deploy off and `/readyz`. The public browser verified all 12 competition/mode combinations, seven historical startup checks, and private `/admin` and `/api/live` route denials. No provider token or paid service was configured. Initial application startup took approximately 80 seconds; free cold starts and shared quotas remain limitations.

## Phase 30 - Full-stack historical prediction lab (deployed in Phase 31)

The public FastAPI service now serves a distinct seven-file UI bundle with same-origin server prediction requests, validated snapshot/selection binding, server-provided probabilities, Shapley effects, team context, head-to-head and reliability. Its browser archive excludes weights, column mapping, team feature states and prediction head-to-head state. Loading, cancellation, stale-response rejection, retry and fail-closed rendering prevent showing results for the wrong selections or masking API outages. The six-file offline Pages build keeps its no-connect policy and local ML engine. CI now has a separate fresh Linux runtime build, installed-dependency advisory audit, startup check and loopback HTTP smoke gate. See [public backend](PUBLIC_BACKEND.md). The owner passed all 102 source-only tests; local browser QA verified all 12 competition/mode combinations, neutral swap, identical-team rejection, mobile layout and no observed console warnings/errors. The exact-commit CI, owner approval and subsequent hosted deployment are recorded in Phase 31 above.

## Phase 29 - Historical public FastAPI service (local committed)

The owner selected a historical-only public backend first. Phase 29 prepares a minimal, read-only API running the six CC0 public models with server-calculated feature effects, team context, head-to-head, reliability, UCL history and the same frontend assets. The exact runtime package excludes the private app, prepared models, provider/ledger and scheduler; runtime launch, path and method allowlists, rate/budget checks and startup validation are separate from the private backend. Commit `62f6580` passed the owner's 98 source-only tests, targeted Git inventory, and `/readyz` with seven startup checks and live access disabled. Live integration remains blocked until the intended domain and data permissions are verified.

## Phase 28 - Explainable match intelligence (local committed)

The public six-competition prediction lab now adds exact browser-calculated Shapley probability effects for all five model factors, outcome-specific explanations in both prediction modes, a top-two probability gap, held-out reliability bands with observed sample counts, Brier score, archived recent W/D/L and smoothed strength comparison, and head-to-head aggregates for both domestic and UCL matchups. These are explanations of the existing models, not live evidence, confidence intervals or causal findings. The existing six-file static bundle and CC0 data boundary are preserved. See [Phase 28](PUBLIC_SHOWCASE.md#phase-28--explainable-match-intelligence-local-candidate). The full FastAPI backend remains local; Phase 29 targets permitted data, security and hosting readiness, then Phase 30 targets conditional full-stack deployment.

## Phase 27 - Public domestic models and winner-only mode (deployed)

Phase 26 was deployed from commit `ca1053e`: 78 source checks passed in [CI](https://github.com/arnavVerma17/Footbot/actions/runs/53112859587), and [Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53113268210) succeeded. Phase 27 expands the prediction panel to six independently fitted competition models. The five domestic snapshots contain 8,602 completed-match records from a pinned CC0-declared OpenFootball revision; incomplete seasons are excluded and six French naming transitions are explicitly mapped. Winner-only mode conditions the original model on a non-draw regulation outcome and shows separate held-out decisive-match metrics. It does not predict extra time or shootouts. The UCL archive tables remain unchanged. Commit `b2e35da` passed [85 source tests](https://github.com/arnavVerma17/Footbot/actions/runs/53127487465) and [Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53143052359); all six winner-only modes were verified live. Full backend hosting remains blocked. See [public showcase](PUBLIC_SHOWCASE.md#phase-27--domestic-models-and-winner-only-mode).

## Phase 26 - Public Champions League prediction lab (deployed)

Phase 25 published commit `a02149d` successfully: 73 source-only tests passed in [source CI](https://github.com/arnavVerma17/Footbot/actions/runs/53108793993), the build-only gate passed, and the [verified Pages deployment](https://github.com/arnavVerma17/Footbot/actions/runs/53109123909) completed. The [public archive](https://arnavverma17.github.io/Footbot/) loaded over HTTPS; search and season selection worked. The private application has not been hosted.

Phase 26 adds a separate build-trained, CC0-only multinomial logistic classifier, portable numerical weights and club contexts, browser inference for any two distinct archived clubs, venue switching, normalized outcome probabilities, last-seen/limited-history indicators and a chronological benchmark against training outcome frequencies. The selected Elo + form model scored 59.79% historical test accuracy and 0.93683 log loss on 378 matches, compared with 50.53% and 1.01337 for the training-frequency baseline. Models were selected on a separate 125-match validation period after training on 994 matches. These results are retrospective; the current club state is frozen at 30 May 2026. The six-file build and fresh-process verification passed, with no private artifact or provider access required. Direct Python/Node numerical parity passed all 19,800 valid combinations, as did same-day/prefix leakage, invalid input and tampered/extra-file checks; the source inventory passed all five targeted Git safety checks. The owner passed all 78 source tests (17.21s) on the initial candidate. Browser QA identified neutral-venue order sensitivity; model v2 averages both orientations at neutral venues and applies the same policy during validation and historical testing. Direct exhaustive Python/Node parity passed again, including all neutral swap and rounded-output checks. The amended 78-test source check and updated deployment remain pending. See [public showcase](PUBLIC_SHOWCASE.md). The domestic backend remains blocked by data-permission and dependency/image security gates.

## Phase 25 - Owner-controlled static hosting gate (published)

The owner supplied a successful Phase 24 offline recheck: 71 tests, all five targeted Git safety checks, 149 source candidates. Added an exact five-file static bundle verifier and a manually triggered, SHA-pinned GitHub Pages workflow for the intended main branch. Publication defaults off and requires successful source CI for the exact commit, verified bundle, and a separate Pages deployment job. Direct validation rejected altered and extra files; the workflow structure and restricted permissions passed local checks. Source CI and Pages deployment subsequently succeeded as documented above.

## Phase 24 - Public showcase preparation (local)

Phase 23 published v1.19.3 at commit `875ad20` to the owner's public GitHub repository. The source-only GitHub Actions job completed successfully. Phase 24 prepares a separate five-file static UCL archive showcase using only the hash-verified CC0 snapshots, with historical season review, searchable standings/results, club comparison and title history. The full dashboard stays private; no model, provider key, domestic data, or Python server is included in the static output. Local deterministic build and browser interaction checks passed; the owner then reported all 71 tests passing. Public-host deployment remains pending. See [public showcase](PUBLIC_SHOWCASE.md) for scope, data review and next gates.

## Phase 22 - Source-only release preparation (v1.19.3)

Added an explicit Git candidate allowlist and source-only validation command (`python -m src.source_release`), including a read-only inventory mode. It copies only approved source and attributed Champions League snapshots into an isolated temporary directory and selects artifact-independent tests. Prepared a least-privilege GitHub Actions source-validation workflow with pinned official actions. The initial agent-side test execution was interrupted by an unknown telemetry request; the strengthened child isolation uses a minimal environment, temporary home and Python network restrictions, and no native Git-commit fixture. The owner subsequently completed the offline test gate. The prior prepared-artifact checks passed before these tools were added; no new GitHub publication or deployment has occurred. See [source release](SOURCE_RELEASE.md) for the separate publication and hosting gates.

The owner's first offline source-only run passed 65 tests and failed two because historical UCL season views unnecessarily required trained artifacts. The season endpoint now uses the verified archive independently of predictions, with a regression test for unavailable prediction resources. The owner-reported recheck passed all 68 tests in 22.29 seconds, with all five targeted Git safety checks passing for 142 candidates (985,685 bytes before documentation-only status updates). Source validation is complete for the tested code; remote CI, publication and hosting remain separate.

## Phase 21 - Dependency vulnerability remediation (v1.19.3)

Phase 20 added a host-side container verification command (`python -m src.verify_container`) with four new unit tests, bringing the full suite to 156 passing tests. The owner rebuilt and recreated the tagged v1.19.0 historical demo. The supplied terminal report confirmed all 19 runtime checks passed, including all 13 artifact checks, loopback-only binding, non-root/read-only execution, no provider token, historical API access and seven denied routes. The supplied server log showed startup completed with the expected HTTP 200 and 403 responses.

Phase 21 received the owner's pip-audit and Docker Scout reports. The v1.19.0 image had 44 findings (2 critical, 1 high, 13 medium, 28 low). The Python audit found repeated pip advisory records and warned about interpreter selection. The v1.19.1 candidate separates test tools from runtime requirements, pins pip 26.3.1 and pytest 9.0.3, refreshes available Debian patches at build, and extends the runtime gate to 21 checks. All 159 local regression tests passed with the pre-upgrade installed environment. Fresh installation, image build, current scans and actual v1.19.1 runtime verification remain pending. Unfixed base-image findings remain release blockers. Detailed browser testing, token rotation, data-use permission verification and reviewed source publication also remain outstanding. See [dependency audit](DEPENDENCY_AUDIT.md) and [release checklist](RELEASE_CHECKLIST.md).

The owner's subsequent v1.19.1 image scan reported 40 findings (2 critical, 2 high, 8 medium, 28 low); pip and pytest were absent from the finding list but setuptools 70.3.0 had three findings. The base recommendation confirmed the existing slim image is current and suggested an incompatible Python 3.15 Alpine tag. v1.19.2 pins setuptools 84.1.0, extends the runtime gate to 24 checks including capability bounding and no-new-privileges, and adds a network-disabled read-only Perl component inventory. The Windows environment has pip 26.3.1 and pytest 9.0.3 with consistent dependencies; all 162 local regression tests passed using that environment. Fresh setuptools installation, project advisory scan, v1.19.2 build, component inventory and runtime verification are pending. No unresolved finding is waived.

The owner built v1.19.2 successfully on 1 January 2027, with the prepared-artifact check passing; image rescan remained at 40 findings. The Perl inventory found only perl-base, with neither Module::Load nor CPAN::Meta::YAML in default search paths; File::Path was present. Locally installed setuptools is 84.1.0, but the pip 26.3.1 bundled inventory names setuptools 70.3.0, a plausible explanation of that residual report. v1.19.3 removes the entire unused packaging tools from the running filesystem and extends the runtime gate to 25 checks. The HTTP smoke runner passed all 63 checks with packaging-tool imports explicitly blocked. Actual v1.19.3 Docker build, scan, runtime verification and the project advisory rescan are still required. Public hosting remains blocked until remaining findings are reviewed.

## Phase 19 - Security audit and release candidate (v1.19.0)

Completed the requested [14-point application security audit](SECURITY_AUDIT.md). Found and remediated the missing local boundary on the Champions League overview, overly broad static-file access, local HTTP resource bounds and provider HTTP pacing, weak CSV parsing/decoder behavior, and additional defense-in-depth gaps. Both server profiles now fail closed on unclassified paths and enforce defensive headers. The historical demo adds bounded client and tournament budgets; the local mode is still a single-owner loopback tool, not authenticated multi-user software. SQL parameterization and safe text rendering are regression-checked. Targeted Git inspection includes additional private paths and common credential signatures. No account or ecommerce features were added. Verified 152 regression tests and 63 real HTTP smoke checks; JavaScript syntax and installed dependency consistency checks passed. The older Docker image was verified locally; v1.19.0 requires a new Docker build, actual container runtime checks and browser verification before release. Current advisory/dependency and image vulnerability scans and data-use permissions remain outstanding.

## Phase 18 - Live onboarding identity reconciliation (v1.16.2)

The owner synchronized all six competitions. The follow-up audit identified 25 previously unmapped competition-specific provider identities (five in La Liga, three in Serie A, six in Bundesliga, four in Ligue 1 and seven in Champions League) in the completed schedules. The exact provider IDs, names and first observed seasons were reviewed against each competition's frozen historical catalog. Returning teams retain their archive identities; new archive identities start from the normal neutral replay state. The optional `review-identities` CLI defaults to a preview, and `--apply` appends immutable canonical-name-only revisions with their parent checksum and rule fingerprint. Original provider observation times stay unchanged, so the normal freshness and score requirements still apply. A previous persisted pipeline verdict cannot certify a revised snapshot.

Verified on copies of the current cache: Premier League, La Liga, Serie A, Bundesliga and Champions League pass full coverage after the reviewed additions. The preview fills 912 missing canonical fields, preserves original snapshot hashes, and produces 49 eligible upcoming fixtures across the five competitions at the audit time; actual eligibility changes with time. All 141 tests, 56 HTTP checks, 13 artifact checks and three targeted Git safety checks passed. After the owner stopped the server, the 912 fields were applied in nine append-only season revisions. The subsequent audit confirmed five of six competitions passed coverage, with 49 eligible upcoming fixtures in the preview window. Original snapshot hashes, observation timestamps and forecast record hashes were verified unchanged. Bundesliga and Champions League had no eligible upcoming fixtures at the audit time (coverage passed, awaiting fixtures), and Ligue 1 was still blocked by the awarded match.

Ligue 1 has a separate provider-awarded past fixture (Nantes vs Toulouse) with no regulation-time score. It remains blocked, independent of identity mapping. The owner successfully built the v1.16.2 Docker image and ran the historical demo with a healthy container and 13/13 readiness checks. All nine demo workspaces loaded in browser verification; match and tactical predictions, both tournament simulations and responsive navigation were exercised. Private UI controls were hidden. Remaining runtime inspection, local-mode browser, data-use and prospective evaluation gates are separate from live coverage. See [the release checklist](RELEASE_CHECKLIST.md).

## Phase 17 - Release candidate validation and privacy fixes (v1.16.1)

Added a real loopback HTTP smoke runner (`python -m src.release_smoke`) for the historical demo and static browser-document contract checks. Historical Champions League demo responses no longer instantiate local fixture storage or inspect provider-token configuration. The provider attribution is visible in local mode, and narrow-screen navigation uses its own horizontally scrollable row.

The user's cached Premier League 2025/26 and 2026/27 schedules revealed two real identity gaps. Exact provider-ID, normalized-name and season rules resolve Hull City AFC (322) to the archived Hull identity and admit Coventry City FC (1076) as an observed new team with neutral initial ratings. Replaying 553 prior-day completed matches on a copy of the cached schedules passed the coverage audit with no identity gaps; the original cache was unchanged. A successful fresh sync is needed to persist those mappings. Other competitions remain subject to the normal coverage checks. No live performance is claimed.

Local verification: 112 regression tests passed, 56 real HTTP smoke probes passed, 13 artifact checks and three targeted Git safety checks passed. JavaScript syntax checks passed. These checks do not verify visual rendering.

The historical demo is not yet a public release. The provider could not be reached from the development sandbox, Docker Desktop was unavailable, and visual browser checks remain outstanding. Source publication and hosting with historical artifacts are distinct; the domestic data provider's restrictions must be reviewed before distributing artifacts or hosting them. Follow [the release checklist](RELEASE_CHECKLIST.md).

## Phase 16 - Historical demo and release readiness (v1.16.0)

The server now has explicit local and demo profiles. Local launch is restricted to loopback; private fixture routes also reject nonlocal peers, untrusted host names and cross-origin requests. The demo uses a historical API allowlist, excludes live ledgers/exports and provider automation entirely, hides private local tabs, and caps analytical request size, rate and concurrency. It does not load the optional local credential file. The offline release preflight exercises the seven domestic model variants, Champions League inference, fingerprint checks and historical tournament/tactical options. Health endpoints distinguish process liveness from startup artifact readiness. A Git safety option performs a targeted scan for excluded paths and the locally configured token without disclosing it. A prepared-artifact Dockerfile builds a non-root, historical-only image with a narrow context allowlist and readiness health check. Container build, data rights, live provider coverage and external hosting must be separately verified before claiming a production release.

## Phase 15 - Live validation audit (v1.15.0)

The Pipeline Monitor now offers an on-demand local admission audit. Its CLI equivalent is `python -m src.live doctor [--competition COMPETITION]`. The inspection reports required season freshness and schedule completeness, full coverage issues, exact unmapped provider IDs and names, current artifact/replay fingerprints, upcoming eligibility, and progress toward a descriptive 100-settled-match target per competition and exact recording policy. Manual and scheduled horizons are separated; previously recorded versions and historical benchmark matches cannot inflate the target. No provider calls, forecasts, or retraining occur during inspection. A missing token and incomplete coverage are explicit blockers rather than successful validation. JSON inspection/export endpoints support reproducing the audit locally. Real provider onboarding and public deployment are not completed by this offline audit.

## Phase 14 - Backend pipeline monitor (v1.14.0)

Phase 14 replaces the browser-tab-only sync timer with an opt-in FastAPI lifespan worker. Configuration and run history are available through the **Pipeline monitor** workspace. SQLite leases coordinate manual, CLI and scheduled Live Center attempts across server processes; incomplete coverage is reported separately from transport success. The worker processes at most one due competition at a time, applies provider pacing, persists retry times and uses HTTP 429 provider-wide backoff. Expired running attempts are treated as interrupted, not successful.

Optional automatic recording is off by default. When enabled, a scheduled sync must succeed and coverage must pass before a forecast can be recorded. Only confirmed fixtures within the configured pre-kickoff capture window are eligible; the existing immutable live ledger prevents duplicates and excludes invalid settlements. The monitor reports real prospective metrics separately for each competition, exact artifact/replay fingerprints and recording policy; it does not combine different model versions or historical holdouts. No automatic retraining is performed.

Current limitations: the worker runs only while the local server is running, no provider token or live season coverage has been verified, and an empty live ledger is not evidence of predictive quality. See [the main README](../README.md#phase-14-optional-automatic-backend-pipeline) for configuration and API usage.

## Phase 13 - Live Center and score-only prospective forecasts (v1.13.0)

The **Live center** imports complete competition-season schedules directly from football-data.org into a separate SQLite cache. Select a league or Champions League and synchronize the required seasons since the historical archive ended. The app verifies season identity, full domestic home/away schedule or the UCL 36-club league-phase structure, unique fixture IDs, and response counts. UCL qualifying rounds are excluded, and score settlement uses the documented 90-minute [regularTime](https://docs.football-data.org/general/v4/overtime.html) field for extra-time or penalty matches, not the final shootout result. Provider source: [competition matches API](https://docs.football-data.org/general/v4/competition.html#_matches).

The existing historic archive and Phase 7 ledger are not modified. A new score-only domestic logistic model uses Elo and recent goal/points form, since the provider cannot supply the shot-level features of the frozen hybrid. Training: 12,681 matches (2015/16-2021/22); validation: 1,826 (2022/23); retrospective test: 3,504 (2023/24-2024/25). The validation-selected Elo + form model achieved 53.05% test accuracy, 0.98005 test log loss, compared with 42.55% and 1.07759 for outcome-frequency baseline. This is not measured live performance. The UCL model remains separate.

Ratings are replayed only after all missing seasons have been synchronized and mapped; only completed matches before the current UTC date enter rating updates. Missing scores, past unresolved fixtures, stale snapshots, incomplete schedules and unknown or conflicting completed-match club identities disable the live prediction workflow. Unknown provider clubs require explicit identity mapping; there is no fuzzy matching. Current season future fixtures must have confirmed kickoff times, recent team history, and fall within seven days. The distinct live ledger records immutable timestamped predictions, provider snapshot and model hashes, and settles against subsequent regulation results. Corrected kickoffs and missing regulation scores are excluded. The score-only model is not the same model as the historical Match Lab, and the live and manual/API Phase 7 ledger metrics are not pooled.

To connect the feed, set `FOOTBALL_DATA_TOKEN` in the server environment and restart Footbot. A provider account with access to every required season is needed. On-demand sync is bounded to one competition and up to four required seasons. Auto-sync is opt-in every 30 minutes while the Live center is open in the active browser tab; no background system task is installed. Manual CLI: `python -m src.live sync --competition Premier_League`. Live API: `GET /api/live?competition=La_Liga`, `POST /api/live/sync`, `POST /api/live/predict` and `GET /api/live/ledger/export?competition=La_Liga`. The score-only model can be rebuilt with `python -m src.live.model`.

## Phase 12 - Tactical Analysis Lab (v1.12.0)

The **Tactical analysis** workspace supports the five domestic competitions and Champions League. Compare model outcome probabilities, expected score-distribution goals, team attack/defence indices, Elo, recent form, goals scored and conceded, and available domestic shot statistics (with sample coverage). An interactive full scoreline heatmap includes the modal score, clean-sheet probabilities, both-teams-to-score and three-or-more-goals probabilities. Export the selected score matrix as CSV.

Domestic scoring rates use the existing Phase 3 regularized attack and defence strengths and venue-specific league rates. The outcome forecast uses the validation-selected Phase 4 model; the separately normalized Dixon-Coles score model does not necessarily agree. The score grid uses 0-8 goals per side. The goal-scoring stress test changes home, away or both input rates by 20%, clipping rates to 0.15-5.5; ML probabilities remain unchanged. The scorer explains the league-rate/attack/opponent-concession equation and model agreement without claiming causal attribution. UCL uses the existing dedicated outcome model, training-only conditional score frequencies, and symmetrized neutral-venue distribution. UCL descriptive strengths use smoothed recent goals relative to the archive mean and do not share the domestic model's multiplier scale. UCL does not offer shot statistics or hypothetical tactical changes.

Expected goals are statistical estimates rather than shot-level xG. The data has no player tracking, formations, shot location or lineups; the explanations are deterministic model-based summaries, not an external generative AI service. Both workspaces use the latest imported historical snapshot and do not forecast a live fixture.

API: `GET /api/tactical/options` and `POST /api/tactical/analyze` with `competition`, `home`, `away`, optional `neutral` (UCL only).

## Phase 11 - Champions League League-Stage Lab (v1.11.0)

Open **Tournament lab > League stage** to simulate either archived 36-club campaign (2024/25 or 2025/26) over 1,000-20,000 seeded trials. The real archived pairings provide 144 fixtures, four home and four away per club. All ratings are reconstructed strictly from earlier seasons and frozen at the start of the selected campaign; target-season scores are not used. The validation-selected UCL model and training-only outcome-conditioned score frequencies determine independent 90-minute scorelines. Clubs with no prior archive history receive 1500 Elo.

The lab reports expected rank and points, direct round-of-16 probability, playoff-entry probability, elimination probability, first-place probability, rank distributions, schedule difficulty (mean opponent Elo), individual fixture probabilities, 8th- and 24th-place points percentiles, one internally consistent sample season, and CSV export. Qualification uses the UEFA league-phase format and sporting tie-breaks through opponents' combined goals scored ([UEFA Article 18](https://documents.uefa.com/r/Reglement-de-l-UEFA-Champions-League-2025/26/Article-18-Egalite-de-points-lors-de-la-phase-de-ligue-Online)). Remaining ties use seeded random order because disciplinary points and club coefficients are unavailable. Playoff entry is not equivalent to qualifying for the round of 16. These historical schedule scenarios are neither actual historical standings nor live forecasts. Monte Carlo sampling margins exclude model uncertainty; league-stage qualification probabilities have not been separately calibrated.

API: `GET /api/champions-league/league-stage/options` and `POST /api/champions-league/league-stage` with `season`, `trials` and `seed`.

## Phase 10 - Champions League club ranking views (v1.10.0)

The Champions League workspace now provides three separate, searchable ranking views: **Current strength**, **Historical dominance**, and **Overall index**. Current strength preserves the UCL-only Elo ordering for clubs in the latest imported season (36 clubs). Historical dominance covers all 100 clubs from 2015/16–2025/26, awarding one achievement score per season based on its deepest finish: champion 12, runner-up 8, semi-finalist 5, quarter-finalist 3, round of 16 1, earlier exit 0. Titles and finals are based on actual decisive results, including penalty shootouts. Finals and semi-finals-or-better include champions. Ties on legacy points use titles, finals, semi-finals-or-better, regulation match wins, then club name.

The Overall index combines the latest-season Elo normalized to 0–100 within that season's club set and legacy points normalized to the archive's maximum. The default weights are 60% strength and 40% history; the dashboard slider lets users alter the balance (0–100% strength). The combined ranking includes the latest imported season's clubs only. Scores are unofficial descriptive indices, not UEFA coefficients or statistical win probabilities. Neither historical achievement points nor the slider is an input to the match prediction or tournament simulation. The archive is limited to 11 completed seasons, not all-time UEFA history.

## Phase 9 — Champions League Tournament Lab (v1.9.0)

Construct custom 4-, 8- or 16-club knockout brackets, simulate 1,000–20,000 tournaments with a reproducible seed, view round progression, trophy probabilities and a sample bracket, and export CSV. The simulator derives regulation scorelines from the Phase 8 validation-selected probability model and conditional training-only score frequencies. Two-legged ties have no away-goals rule; a single neutral final, heuristic extra-time model and equally likely penalties resolve the tournament. This is scenario analysis based on frozen historical ratings, not an official draw or a live-season forecast.

## Phase 8 — Champions League (v1.8.0)

A dedicated Champions League workspace now supports 1,497 matches, 100 distinct clubs and 11 completed seasons (2015/16–2025/26), using verified CC0 [OpenFootball Champions League](https://github.com/openfootball/champions-league) text snapshots. Source file checksums and origins are recorded in `data/ucl/raw/manifest.json`. The scope excludes qualifying rounds; the latest result is 30 May 2026. The season archive includes final results, champions, stage-filtered fixtures, and computed group/league-stage performance. Rankings use points, goal difference and goals scored, not official UEFA tie-breakers; the source does not identify groups in 2023/24, so that season uses a global performance comparison.

The UCL-only probability engine replays chronological ratings and recent form, with same-day matches evaluated before results are applied. A neutral-venue feature distinguishes finals and designated neutral 2019/20 knockout rounds. Elo uses designated home/away otherwise. Regulation outcomes are separate from extra time and penalties. There is no domestic-model substitution or qualification prediction.

| UCL benchmark | Validation accuracy | Validation log loss | Test accuracy | Test log loss |
|---|---:|---:|---:|---:|
| Training outcome frequencies | 48.00% | 1.0469 | 50.53% | 1.0134 |
| UCL Elo logistic (selected) | 58.40% | 0.9100 | 54.76% | 0.9792 |
| UCL Elo + form logistic | 59.20% | 0.9277 | 58.73% | 0.9475 |

Training: 994 matches, 2015/16–2022/23. Validation: 125 matches, 2023/24. Held-out retrospective test: 378 matches, 2024/25–2025/26. Selection is based on validation log loss, not test accuracy. The dedicated model can be rebuilt with `.\.venv\Scripts\python.exe -m src.ucl.model`. Both model artifact and data/code fingerprints are verified during resource loading. The sidebar's Champions League section offers historical match simulations, Elo rankings, a season archive, and benchmark results. UCL fixture imports are accepted for display, but the domestic prospective prediction ledger deliberately blocks UCL predictions. A current fixture provider token and recent data are required before a separate prospective UCL workflow could be evaluated. No 2026/27 matches or live feed are supplied with this snapshot.

## Phase 7 - fixture ingestion and prospective prediction ledger (v1.7.0)

The **Fixtures & ledger** workspace separates actual scheduled matches from historical Match Lab simulations. It supports five domestic leagues and UCL fixture display, optional Football-data.org v4 synchronization (fixtures and full-time results), and a normalized manual CSV fallback. Provider teams are matched to existing historical identities by exact names and explicit aliases; unmatched teams remain visible but cannot be forecast. The API token is read only from the server environment.

Each eligible forecast uses the validation-selected Phase 4 global hybrid and the known kickoff date. Before recording, the application requires a future fixture within seven days, an observed fixture schedule no older than 48 hours, league history within 14 days, both teams' histories within 30 days, and a completed-results dataset strictly before the current UTC date. Same-day history is blocked because the training dataset contains dates, not reliable kickoff timestamps. These freshness rules are deliberately conservative and do not guarantee model quality; forecasts assume no unknown intervening matches.

An append-only SQLite prediction table records the original fixture snapshot, server-generated UTC timestamp, three model probabilities, forecast diagnostics, model and dataset SHA-256 fingerprints, and a record digest. One record per league/home/away/season prevents overwriting or double-counting across sources. Fixture corrections are versioned in an append-only event log. Final scores are reconciled against the original record; cancelled/awarded matches, corrected kickoffs before the prediction, and kickoff moves over 24 hours are excluded. Accuracy, log loss and Brier score are computed only for settled records, separately for source API and unverified CSV entries. The ledger is a local audit aid with SQLite write-once triggers and digest checks, not a cryptographically trusted timestamping or tamper-proof external service.

### Connect the fixture feed

1. Obtain your own API token from [Football-data.org](https://www.football-data.org/client/register). Check account coverage for the five domestic leagues and Champions League.
2. Set the token in the PowerShell session and start the backend. Never commit the token or paste it into the browser.

```powershell
$env:FOOTBALL_DATA_TOKEN = "YOUR_TOKEN"
.\.venv\Scripts\python.exe app.py
# In another terminal with the token in its environment, run or schedule:
.\.venv\Scripts\python.exe -m src.fixtures sync
```

Use the dashboard's **Sync fixtures & results** button or schedule that CLI command. It fetches a bounded schedule (previous 30 days and next 14 days) and requests unresolved older predicted matches by ID. No background schedule is installed by default. The integration follows the [Football-data.org v4 match API](https://docs.football-data.org/general/v4/match.html). A live authenticated request has not been verified because no token is configured.

### CSV fallback and result reconciliation

Download the blank template inside the website, fill the eight columns with real fixture records, and import it. Use a stable fixture ID when updating a fixture; include a timezone in each kickoff (ISO 8601 with Z or explicit offset). Valid statuses include TIMED, SCHEDULED, FINISHED, POSTPONED, CANCELLED, SUSPENDED, IN_PLAY, PAUSED and AWARDED. Leave scores blank unless FINISHED; final scores must be integers and the kickoff must have passed. Use league names Premier_League, La_Liga, Serie_A, Bundesliga, Ligue_1 and Champions_League with exact historical team names where possible. A bad import fails atomically.

```powershell
.\.venv\Scripts\python.exe -m src.fixtures import "C:\path\to\fixtures.csv"
.\.venv\Scripts\python.exe -m src.fixtures ledger
```

The SQLite database lives at `data/fixtures/footbot.sqlite3` (ignored by Git). The audit JSON export includes forecast records, fixture revisions and synchronization history. Back up this database if you want to retain your prospective experiment. Fixture writes are restricted to the local dashboard/API; public deployment requires authentication, rate limiting and persistent storage.

For normal local use, double-click `start_footbot.cmd` in the project directory and leave its terminal open, then visit http://127.0.0.1:8000/. If port 8000 is already in use, stop the previous Footbot instance before starting a new one; the launcher never terminates another process automatically.

**Current limitation:** no live fixture token is configured, and completed historical model inputs still end on 25 May 2025. Scores imported into the fixture ledger are used for settlement only; they do not contain the historical feature dataset's match statistics and are not silently added to the model training history. Import newer official historical data with the existing refresh pipeline before recording prospective forecasts. Empty fixture/ledger states are intentional; no real fixtures or prospective performance are fabricated.

## Phase 6 - model monitoring and forecast diagnostics (v1.6.0)

Phase 6 measures the validation-selected model's performance, calibration and distribution shifts against a fixed 2022/23 validation reference, without refitting the models. It authenticates frozen forecasts, model artifacts and data using SHA-256 and reuses a verified feature cache (or rebuilds pre-match features by chronological replay). It compares 12 pre-match inputs and all three predicted outcome distributions with population stability index (PSI), tracks observed outcome shifts, reports reliability bins, and breaks performance down by month, league and season. Review flags use explicit heuristic thresholds and a 200-match minimum for both comparison populations; they are not significance tests or automatic retraining triggers.

| Metric | Validation reference (1,826 matches) | Historical test (3,504 matches) |
|---|---:|---:|
| Accuracy | 53.34% | 53.71% |
| Log loss | 0.98676 | 0.97611 |
| Brier score | 0.58805 | 0.58121 |
| Top-label calibration ECE | 2.00% | 1.94% |

The historical comparison contains one global high-PSI flag (`league_draw_rate`, PSI 0.371), but no global performance degradation threshold was crossed. The three forecast-probability PSI values are below 0.005. This is diagnostic evidence from previously evaluated matches, not a claim of production reliability. The report contains 21 nonempty historical monthly windows and separate league/season reviews. Fresh-data download again failed DNS resolution, leaving newer-season performance unverified.

The Monitoring tab exposes both historical and fresh-season reports, calibration tables and input-drift details. Match Lab now includes probability-margin/entropy indicators, descriptive Elo and recent-form comparisons, five most probable scorelines plus remaining probability, and separate Poisson probability estimates for both teams scoring or three-plus goals. These are not causal model explanations, confidence intervals or guarantees. The API serves `/api/monitoring` (alias `/api/phase6`) and extends `/api/predict` with diagnostics. Stale monitoring reports are rejected rather than displayed as current.

```powershell
# Build the monitoring report without retraining
.\.venv\Scripts\python.exe run_pipeline.py --phase6
# When downloading is available: import, evaluate frozen models, monitor; never refit
.\.venv\Scripts\python.exe run_pipeline.py --refresh-monitoring
# After manual ZIP/CSV import:
.\.venv\Scripts\python.exe run_pipeline.py --phase5 --phase6
# Stop the old VS Code server with Ctrl+C, then start the current version
.\.venv\Scripts\python.exe app.py
```

Report: `models/phase6/monitoring_report.json`.

### Remaining portfolio upgrades after Phase 7

1. Obtain fresh completed-match data and configure the fixture provider; collect real pre-kickoff predictions.
2. Monte Carlo league-table simulation from recorded fixture schedules; publish title/relegation distributions instead of a single deterministic table.
3. Model explanation lab with component probabilities and validated, appropriately limited local feature attribution.
4. Versioned model registry, reproducible Docker deployment, CI checks, and scheduled data-quality/monitoring reports.

## Phase 5 - frozen evaluation, draw decisions and team profiles (v1.5.0)

Phase 5 does not refit the prediction models. It verifies the Phase 2/3/4 artifact hashes, preserves the historical dataset, exports frozen predictions and independently scores new seasons when an imported dataset is available. The new optional draw-sensitive decision mode multiplies the draw decision score by 1.375, selected on 2022/23 validation macro F1 subject to a maximum two-percentage-point validation accuracy loss. It leaves all forecast probabilities and the default predicted outcome unchanged.

| Period | Decision rule | Accuracy | Macro F1 | Draw recall |
|---|---|---:|---:|---:|
| 2022/23 validation | Default | 53.34% | 0.4000 | 0.90% |
| 2022/23 validation | Draw-sensitive | 51.53% | 0.4679 | 24.38% |
| 2023-2025 historical test | Default | 53.71% | 0.4070 | 0.33% |
| 2023-2025 historical test | Draw-sensitive | 52.17% | 0.4739 | 20.56% |

This is a classification trade-off, not an improvement to calibrated probability forecasts. Historical test results are retrospective. The Phase 4 global hybrid remains the default probability model. The dataset still contains 18,011 matches through May 2025, and an attempted refresh again failed DNS resolution; zero 2025/26 or later matches have been evaluated.

The dark dashboard adds a **Team profile** with recent 5/10/20-match form, Elo rank among teams appearing in the latest recorded league season, home/away performance, goals, shots with missing-data coverage, and fixture history. Teams that have not appeared in the latest recorded season are explicitly identified. Model Lab shows the draw decision trade-off and new-season evaluation status. `/api/team-profile`, `/api/phase5`, and the optional `draw_sensitive` field in `/api/predict` power these features.

```powershell
# Build Phase 5 from frozen Phase 4 artifacts (no model training)
.\.venv\Scripts\python.exe run_pipeline.py --phase5

# When the source becomes accessible, import the newer seasons first
.\.venv\Scripts\python.exe -m src.data.refresh_phase3 --seasons 2526 2627
# Alternatively, import the official season ZIP archives as described below.
# Score the new season with frozen models BEFORE any retraining.
.\.venv\Scripts\python.exe run_pipeline.py --phase5
```

The report and probability exports are in `models/phase5/prospective_report.json` and `models/phase5/frozen_forecasts.csv`. Importing a new dataset does not make a stale report valid: rerun Phase 5 to evaluate and update it. Keep original frozen model artifacts until the fresh-season results have been examined.

## Phase 4 - hybrid benchmarking and dashboard redesign (v1.4.0)

Phase 4 blends the established and strength-feature predictors using chronological out-of-fold predictions, with an optional regularized league-specific probability adjustment. The two new models are available as **Global Hybrid (Phase 4)** and **League Calibrated (Phase 4)**. The global hybrid is selected using validation log loss only.

| Model | Validation accuracy | Validation log loss | Historical test accuracy | Historical test log loss |
|---|---:|---:|---:|---:|
| Phase 2 calibrated ensemble | 53.34% | 0.98735 | 53.45% | 0.97928 |
| Phase 3 strength ensemble | 52.96% | 0.98813 | 53.71% | 0.97645 |
| Phase 4 global hybrid | **53.34%** | **0.98676** | **53.71%** | **0.97611** |
| Phase 4 league calibrated | 52.96% | 0.98856 | 53.54% | 0.97624 |

League-specific calibration did not improve validation log loss and remains experimental. The global hybrid's historical test log-loss difference versus Phase 2 was -0.00318 (95% paired date-cluster bootstrap interval [-0.00555, -0.00066]). This is a retrospective benchmark: the historical test period was already examined in previous milestones. Genuine new-season performance is still unknown because the newer-season download remains blocked.

The redesigned dashboard includes a restrained graphite-and-sage theme, pitch-inspired match forecasts, independent head-to-head comparisons, searchable team ratings, and a model lab showing chronological benchmark results. `/api/overview` supplies dataset freshness and the validation-selected model; `/api/phase4` supplies the detailed benchmark. The benchmark report and per-match probability CSV are saved in `models/phase4/`.

```powershell
.\.venv\Scripts\python.exe run_pipeline.py --phase4
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe app.py
```

## Phase 3 - strength modelling and draw-aware evaluation (v1.3.0)

Phase 3 adds **46 additional pre-match features (104 total)** without changing the Phase 1/2 feature contract. These include shrunk venue-specific scoring and conceding rates, longer-term and exponentially weighted form, opponent Elo and performance residuals, fast Elo, league-specific scoring and draw priors, and an online multiplicative attack/defence goal model. The new ensemble compares strengthened logistic regression, XGBoost, histogram gradient boosting, a two-stage draw classifier, and statistical goal models. The weights and temperature are learned using the same 5,377 out-of-fold training matches as Phase 2.

| Chronological period | Phase 2 accuracy | Phase 3 accuracy | Phase 2 log loss | Phase 3 log loss |
|---|---:|---:|---:|---:|
| 2022/23 validation (1,826) | **53.34%** | 52.96% | **0.98735** | 0.98813 |
| 2023–2025 historical test (3,504) | 53.45% | **53.71%** | 0.97928 | **0.97645** |

The historical test log-loss difference (Phase 3 minus Phase 2) was -0.00283; a 95% date-cluster bootstrap interval was [-0.00599, 0.00054]. It crosses zero. Phase 3 did not win on validation log loss, so **Phase 2 remains the recommended model**; the new model is an optional challenger, not a proven upgrade. The draw-aware classifier received essentially zero ensemble weight from OOF calibration. The Phase 3 ensemble did identify 8 of 900 historical draws by default (0.89% recall), compared with 2 for Phase 2. Its experimental draw-weighted classification identified 270/900 (30% recall), with 51.23% accuracy versus 53.71% for default argmax. It does not change probability forecasts.

### Newer-season data refresh

The tested dataset still ends on 2025-05-25 because direct download DNS failed and the browser blocked the season archive. No 2025/26 or 2026/27 match results have been added or evaluated. The refresh tool is ready and preserves the original Phase 1/2 dataset. It validates season dates, all five league files, uniqueness, and 2025/26 match counts before writing a separate Phase 3 master. The current season is allowed to be incomplete.

```powershell
# Attempt downloading the 2025/26 and 2026/27 seasons
.\.venv\Scripts\python.exe -m src.data.refresh_phase3 --seasons 2526 2627

# Or import official ZIP files from https://football-data.co.uk/downloadm.php
.\.venv\Scripts\python.exe -m src.data.refresh_phase3 --seasons 2526 2627 --archive '2526=C:\path\to\2526.zip' --archive '2627=C:\path\to\2627.zip'

# Or place E0_2526.csv, SP1_2526.csv, I1_2526.csv, D1_2526.csv, F1_2526.csv and matching 2627 files in data/raw_phase3
.\.venv\Scripts\python.exe -m src.data.refresh_phase3 --seasons 2526 2627 --local-only

# Evaluate the fresh seasons using existing frozen Phase 2/3/4 artifacts first
.\.venv\Scripts\python.exe run_pipeline.py --phase5
```

The validation and historical test periods remain fixed. Newly imported seasons are scored separately by frozen models to avoid tuning on that holdout. The API exposes `/api/phase3` and the dashboard shows the validation-selected model, per-league results, confidence interval, and data freshness. Select **Strength Ensemble (Phase 3)** to experiment with the challenger.

## Phase 2 — model evaluation and probability calibration

Phase 1 established a shared, strictly pre-match feature pipeline and Logistic Regression, Random Forest, and XGBoost models. Phase 2 adds:

- Three expanding-window backtests (2019–2022), with 5,377 out-of-fold matches used to learn ensemble weights and temperature.
- A persisted calibrated ensemble with nonnegative weights summing to one. Training uses only matches before each scoring period. Validation and historical test labels do not fit its calibration.
- Comparison against an independent Poisson probability baseline and a training-class-frequency baseline.
- Reported accuracy, macro precision/recall/F1, multiclass log loss, Brier score, top-label expected calibration error (ECE), confusion matrices, class-specific recall and per-league test performance.
- An experimental draw-sensitive decision rule, selected using out-of-fold macro F1. It is reported separately and does **not** change the default model probabilities or the standard argmax prediction.
- FastAPI `/api/backtest`, model selection in the web dashboard, and additional automated tests.

### Verified chronological evaluation

| Partition | Matches | Dates |
|---|---:|---|
| Training | 12,681 | 2015-08-07 – 2022-05-22 |
| Validation | 1,826 | 2022-08-05 – 2023-06-04 |
| Historical test | 3,504 | 2023-08-11 – 2025-05-25 |

| Model | Test accuracy | Test log loss | Test Brier score |
|---|---:|---:|---:|
| Calibrated ensemble | 53.45% | **0.9793** | **0.5833** |
| Logistic Regression | 53.22% | 0.9806 | 0.5843 |
| Random Forest | 53.31% | 0.9822 | 0.5852 |
| XGBoost | 53.14% | 0.9834 | 0.5855 |
| Poisson | 50.91% | 1.0099 | 0.6044 |
| Training class prior | 42.55% | 1.0776 | 0.6525 |

The ensemble also had the lowest validation log loss (0.9874), but its gains over individual models are small. It did not have the lowest historical-test ECE. The historical test period was already evaluated during Phase 1, so this is a retrospective benchmark, not an untouched prospective holdout.

### Known limitation: draws

There were 900 actual draws in the test period. The default calibrated ensemble selected only five draws, correctly identifying two (0.22% recall). An experimental draw-weighted decision rule tuned on the out-of-fold training predictions selected 886 draws, correctly identifying 252 (28.00% recall). Macro F1 increased from 0.4030 to 0.4731, but overall accuracy fell from 53.45% to 50.57%. The alternative is not deployed as the default decision rule. Goal estimates are rolling historical Poisson estimates, not shot-level expected-goals data.

## Quick start (Windows PowerShell)

Python 3.12 is required by the project's package metadata. If the existing `.venv` is working, use its interpreter directly:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe app.py
```

Open http://127.0.0.1:8000. Restart any older server process before loading the redesigned dashboard. Choose teams and use the recommended model, **Global Hybrid (Phase 4)**. The Model lab shows the chronological benchmarks and past reports. Predictions are based on the latest available historical data, not live team news or upcoming fixture data.

For a new environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Reproduce the pipeline

```powershell
# All local data preparation, models, backtesting, and example prediction
.\.venv\Scripts\python.exe run_pipeline.py --all

# Phase 2 only, using the existing chronological feature splits
.\.venv\Scripts\python.exe run_pipeline.py --backtest

# Phase 4 hybrid and league calibration benchmark
.\.venv\Scripts\python.exe run_pipeline.py --phase4

# Optional network refresh of raw historical inputs
.\.venv\Scripts\python.exe run_pipeline.py --download
```

Individual processing flags: `--clean`, `--features`, `--split`, `--train`, `--backtest`, `--phase3`, `--phase4`, `--phase5`, `--phase6`, and `--predict`. Run `--refresh-monitoring` alone to import and evaluate without retraining.

Run inference from the command line:

```powershell
.\.venv\Scripts\python.exe -m src.prediction.predict --home Arsenal --away Chelsea --league Premier_League --model phase4_global --json
```

## Architecture

```text
Raw league CSVs -> clean historical matches -> pre-match feature state
  -> chronological train / validation / test partitions
  -> expanding-window model training and OOF predictions
  -> probability blending and temperature calibration
  -> fixed ensemble + historical test evaluation
  -> FastAPI, CLI, analytics dashboard
```

Pre-match features include Elo ratings, team form, venue history, head-to-head records, recent shot and goal statistics, rest days, and rolling Poisson goals and outcome probabilities. Same-day matches never influence one another. The same feature contract serves training and inference.

## Important paths

| Path | Purpose |
|---|---|
| `src/features/prematch.py` | Shared leakage-aware pre-match feature generation |
| `src/models/train_advanced_models.py` | Phase 1 base models |
| `src/models/calibrated_ensemble.py` | Probability blend and temperature calibration |
| `src/evaluation/backtest.py` | Expanding-window evaluation and report generation |
| `models/phase2/backtest_report.json` | Full metrics, per league, reliability bins, and protocol |
| `models/phase2/calibrated_ensemble_model.joblib` | Saved Phase 2 model |
| `src/features/strength.py` | Phase 3 team strength feature state |
| `src/models/strength_ensemble.py` | Draw-aware classifier and Phase 3 ensemble |
| `src/evaluation/phase3.py` | Phase 3 walk-forward comparison and evaluation |
| `src/data/refresh_phase3.py` | Verified, isolated latest-season refresh and ZIP import |
| `models/phase3/strength_report.json` | Phase 3 metrics, model weights and date-cluster confidence interval |
| `src/models/league_ensemble.py` | Global hybrid and league probability calibration |
| `src/evaluation/phase4.py` | Phase 4 chronological training and benchmarking |
| `models/phase4/benchmark_report.json` | Metrics, validation selection and paired uncertainty |
| `models/phase4/benchmark_predictions.csv` | Per-match probability exports |
| `src/evaluation/phase5.py` | Frozen artifact validation, draw-sensitive decisions, prospective scoring |
| `src/evaluation/team_profile.py` | Team form, season/venue summaries and historical ratings |
| `models/phase5/prospective_report.json` | Draw decision benchmark and fresh-season evaluation status |
| `models/phase5/frozen_forecasts.csv` | Frozen per-fixture predictions for available evaluation periods |
| `src/evaluation/phase6.py` | Fixed-reference performance, calibration and drift monitoring |
| `models/phase6/monitoring_report.json` | Versioned monitoring report and review flags |
| `src/prediction/match_predictor.py` | Inference engine |
| `app.py`, `web/` | API and dashboard |
| `tests/` | Leakage, calibration, inference, and API checks |

The generated artifacts are local files and are excluded by `.gitignore`; regenerate them when the training data changes. The report includes SHA-256 fingerprints of the splits for reproducibility.

## Next milestone

Validate Phase 33 locally, then commit and require exact-commit source/runtime CI before manually deploying to the existing Render Free service. After deployment, verify fresh cached fixture links and both forecast modes, unknown-club exclusions, model age labels and performance comparisons. For real-time team-state updates, first confirm the permitted result coverage and derived-data use, obtain the uninterrupted post-archive results, and plan durable write-once pre-kickoff forecasts with result reconciliation. Do not describe historical model probabilities as live forecasts.
