# Phase 21 — Dependency vulnerability remediation

## Baseline: owner's v1.19.0 scans

The owner supplied the following results after the historical-only, loopback Docker preview passed all 19 runtime checks. Runtime health is not a vulnerability assessment.

| Scan | Reported result | Disposition |
| --- | --- | --- |
| pip-audit 2.10.1 (Windows) | 12 records affecting pip 25.0.1; six distinct advisory IDs | Upgrade the installer. The scanner warned that its interpreter differed from the active project environment; repeat against the explicit project interpreter. |
| Docker Scout (Linux/amd64) | 44 findings across 15 packages: 2 critical, 1 high, 13 medium, 28 low | Treat as a failed release gate. Review every remaining finding after a fresh build. |
| Docker Scout: pip 25.0.1 | 6 findings; fixes listed through 26.2.0 | Pin pip 26.3.1 in `requirements-bootstrap.txt`. |
| Docker Scout: pytest 8.0.2 | 1 medium finding (CVE-2025-71176; fix 9.0.3) | Move pytest to development-only requirements, pin 9.0.3. |
| Docker Scout: Debian Perl 5.40.1-6+deb13u1 | 2 critical, 1 high, 4 medium, 1 low | The scan lists no fixed version. Upgrade available Debian packages, investigate stable base-image alternatives, and rescan; do not claim these findings are fixed. |
| Remaining Debian packages | 29 findings, no fixed version listed in the supplied report | Refresh the base and package updates, review advisories and residual applicability. |

The Python audit duplicate rows are not twelve distinct flaws. Its warning about the interpreter means it is not a clean project-specific audit. Docker Scout's temporary archive cleanup warning appeared after indexing; the report still returned its vulnerability findings. Do not remove scanner files that may still be in use.

## First remediation: v1.19.1

- `requirements.txt` contains runtime-only packages; `requirements-dev.txt` includes that file and the patched pytest pin. Runtime ML library versions are unchanged to preserve compatibility with prepared model artifacts.
- `requirements-bootstrap.txt` pins pip to 26.3.1. [PyPI pip 26.3.1](https://pypi.org/project/pip/26.3.1/) and [pytest 9.0.3](https://pypi.org/project/pytest/9.0.3/) are published versions. A fresh advisory scan is required; pins alone do not prove absence of vulnerabilities.
- Docker uses the explicit Python 3.12 slim Trixie family, updates available Debian packages, upgrades pip before installing runtime packages, runs `pip check` and asserts that pytest is absent. Rebuild with `--pull --no-cache` for the audit. The runtime verifier now checks the installer pin and absence of pytest as well as the prior 19 checks.
- The [Debian tracker for CVE-2026-151128](https://security-tracker.debian.org/tracker/CVE-2026-151128), [CVE-2026-151129](https://security-tracker.debian.org/tracker/CVE-2026-151129) and [CVE-2026-148636](https://security-tracker.debian.org/tracker/CVE-2026-148636) identifies the affected Perl source package. The two critical entries list stable Trixie and Bookworm as affected, so changing to Bookworm or forcing removal of a base-system package is not a verified fix. Package-level presence is not proof of remotely reachable exploitation in Footbot. The app does not intentionally execute Perl. Do not waive the findings on that basis; obtain a supported base/update or a documented risk review before public hosting. Review [Docker Scout recommendations](https://docs.docker.com/reference/cli/docker/scout/recommendations) and verify Python 3.12/ML wheel compatibility before changing base families.

## Owner's v1.19.1 rescan and second remediation: v1.19.2

The owner supplied a completed image scan (digest prefix `0393dcde26c6`, linux/amd64) and base recommendation report. The total fell from 44 to 40 findings: the previous six pip and one pytest findings were no longer listed, but three findings appeared in setuptools 70.3.0. No critical finding was removed; the high count rose from one to two. The new report lists 14 vulnerable packages (2 critical, 2 high, 8 medium, 28 low). The report again contains the temporary archive cleanup warning after indexing.

| Severity | v1.19.0 | v1.19.1 |
| --- | ---: | ---: |
| Critical | 2 | 2 |
| High | 1 | 2 |
| Medium | 13 | 8 |
| Low | 28 | 28 |
| Total | 44 | 40 |

The setuptools findings are CVE-2025-47273 (high, fix 78.1.1), CVE-2026-59890 (medium, fix 83.0.0) and GHSA-xmj3-9gf7-h52w (low, fix 84.1.0). v1.19.2 pins [setuptools 84.1.0](https://pypi.org/project/setuptools/84.1.0/) in the packaging bootstrap and build-system requirements; the image and local bootstrap apply it before runtime/development requirements. The runtime verifier checks it explicitly. The owner's Windows environment now has pip 26.3.1 and pytest 9.0.3, and `pip check` passed; setuptools is not yet installed in that environment and the dependency advisory rescan is still outstanding. No ML dependencies were changed.

The Scout recommendation confirms the current slim base is up to date. Its suggested Alpine tag is Python 3.15.3, which is incompatible with the project's explicit Python 3.12 version and prepared ML dependencies. Do not switch blindly. Docker Hardened Images provides a candidate Python 3.12 Debian 13 family, but requires a registry login and separate compatibility validation of its runtime libraries, package inventory, model artifacts and image scan. It has not been selected or tested. The stable Debian Perl source package remains affected according to the [Debian security tracker](https://security-tracker.debian.org/tracker/source-package/perl).

For component-level evidence, run the new read-only inventory **after building v1.19.2**:

```cmd
docker run --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges=true footbot:1.19.2 python -m src.base_inventory
```

It queries the Debian package inventory, records installed binary packages from the `perl` source package, and looks for the named Perl module files in the interpreter's default search directories without importing those modules. The [Debian perl-base file list](https://packages.debian.org/trixie/amd64/perl-base/filelist) does not list `Module/Load.pm` or `CPAN/Meta/YAML.pm`, but the actual image inventory is needed to establish whether full Perl modules are installed. `not_found_in_default_search_path` is evidence for a risk assessment, not an assertion that the whole container is unaffected. A failed inventory is unknown, never a clean result. No vulnerability exceptions or VEX suppressions are created.

For additional runtime containment, the v1.19.2 preview command drops all Linux capabilities and sets no-new-privileges. The host-side gate verifies both configuration and the running application's kernel status, bringing the runtime gate to 24 checks. These are defensive limits, not fixes for base-image CVEs.

## Owner's v1.19.2 build and rescan; packaging-tool-free candidate v1.19.3

On 1 January 2027 the owner supplied a successful v1.19.2 build (digest prefix `b8b6a775ff24`, linux/amd64), including the prepared-artifact release check. Scout still reported 40 findings (2 critical, 2 high, 8 medium, 28 low), including setuptools 70.3.0. The non-networked Perl inventory ran successfully and reported:

| Component | Evidence from v1.19.2 | Preliminary interpretation |
| --- | --- | --- |
| Perl binary package | Only `perl-base` from the `perl` source package, version 5.40.1-6+deb13u1 | Scout reports at the source-package level. |
| `Module::Load` | Not found in default search paths | Relevant to both reported critical CVEs (CVE-2026-151128 and CVE-2026-151129). No vulnerable module file found in the checked paths. |
| `CPAN::Meta::YAML` | Not found in default search paths | Relevant to high-severity CVE-2026-148636. No vulnerable module file found in the checked paths. |
| `File::Path` | Present under `/usr/lib/x86_64-linux-gnu/perl-base/File/Path.pm` | Relevant to medium-severity CVE-2026-139845. Further applicability review required. |

This is evidence about the specific image and default search paths; it does not prove that all vulnerable code is absent or that the CVEs are fixed. No exception or suppression was added. The remaining Debian source-package findings stay in the raw report, and public hosting remains blocked pending residual-risk review or a supported, verified base change.

The local installed Python environment was inspected: setuptools 84.1.0 and pip 26.3.1 are present as actual distributions, but pip's own `_vendor/vendor.txt` lists `setuptools==70.3.0`, and `_vendor/bom.cdx.json` contains the PURL `pkg:pypi/setuptools@70.3.0`. The vendored directory contains `pkg_resources`, not the full setuptools module. This explains a plausible source for the unchanged Scout finding, even when the top-level setuptools distribution is patched. The actual container package location has not been confirmed; the owner can inspect it without rebuilding using the [Scout location option](https://docs.docker.com/reference/cli/docker/scout/cves/):

```cmd
docker scout cves --locations --only-package-type pypi local://footbot:1.19.2
```

The v1.19.3 Dockerfile intentionally excludes the actual unused packaging tools from the serving filesystem. It retains the cached, patched dependency installation step and removes setuptools, checks the remaining dependencies, then uninstalls pip (including all vendored code) and removes the stdlib ensurepip bootstrap package. It asserts that pip, setuptools, pkg_resources, ensurepip and pytest cannot be imported and that pip, setuptools and pytest distribution metadata are absent. This is runtime attack-surface reduction, not an edit to a vulnerability database, SBOM, or scanner exception. Inherited image layers may still contain packaging files; fresh scanning is necessary to establish the report for the final filesystem. The local development/build environment still uses the patched pins. The 63-check HTTP smoke test also passed locally with imports of all five excluded tools blocked; the build's actual artifact preflight must still pass in the stripped image.

The host release gate now checks absence of these tools rather than requiring their installed versions, and has 25 checks. Rebuild with `--pull` using the normal cache to reuse the known-good dependency installation; a new image scan remains pending. Do not treat the expected reduction of three setuptools advisory rows as a verified count.

## Verification gates

Follow [the release checklist](RELEASE_CHECKLIST.md) for the local packaging-tool upgrade, development dependency installation, regression tests, fresh image build, inventory and scan against the explicit project interpreter. The new candidate is not a passing security release until these commands have completed in the owner's environment, the findings are reviewed and residual risks addressed. Do not automatically ignore unfixed vulnerabilities, publish model artifacts or deploy publicly. The previously verified running v1.19.0 demo is a separate local image.
