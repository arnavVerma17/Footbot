"""Inventory the Debian Perl components named in the image advisory report.

Run only inside the prepared demo image, with networking disabled. This
reports component presence; it neither executes the affected modules nor
certifies that a CVE is inapplicable. No packages or files are modified.
"""

import json
from pathlib import Path, PurePosixPath
import subprocess


MODULES = {
    "Module::Load": {"file": "Module/Load.pm", "advisories": ["CVE-2026-151128", "CVE-2026-151129"]},
    "CPAN::Meta::YAML": {"file": "CPAN/Meta/YAML.pm", "advisories": ["CVE-2026-148636"]},
    "File::Path": {"file": "File/Path.pm", "advisories": ["CVE-2026-139845"]},
}


def _run(args):
    # Do not load user-controlled Perl library paths or startup options.
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=15,
                          env={"PATH": "/usr/local/bin:/usr/bin:/bin", "LANG": "C"}).stdout


def _is_file(path):
    return Path(path).is_file()


def inventory(run=_run, is_file=_is_file):
    packages = []
    package_status = "checked"
    try:
        rows = run(["dpkg-query", "-W", "-f=${binary:Package}\t${source:Package}\t${Version}\t${db:Status-Status}\\n"])
        for row in rows.splitlines():
            package, source, version, status = row.split("\t")
            if status == "installed" and source == "perl":
                packages.append({"package": package, "source": source, "version": version})
    except (OSError, subprocess.SubprocessError, ValueError):
        package_status = "unavailable"

    # Read Perl's normal search paths without importing any affected module.
    search_status = "checked"
    paths = []
    try:
        paths = [PurePosixPath(p) for p in run(["perl", "-e", 'print join("\\n", @INC), "\\n"']).splitlines()
                 if PurePosixPath(p).is_absolute()]
        if not paths:
            search_status = "unavailable"
    except (OSError, subprocess.SubprocessError):
        search_status = "unavailable"

    modules = []
    for name, spec in MODULES.items():
        matches = []
        status = "unknown"
        if search_status == "checked":
            try:
                matches = [str(p / spec["file"]) for p in paths if is_file(p / spec["file"])]
                status = "present" if matches else "not_found_in_default_search_path"
            except OSError:
                status = "unknown"
        modules.append({"module": name, "advisories": spec["advisories"], "status": status, "paths": matches})

    return {"package_inventory": package_status, "perl_search_paths": search_status,
            "perl_source_packages": sorted(packages, key=lambda row: row["package"]),
            "modules": modules,
            "scope": "Component presence in default Perl search paths only. No affected module was executed; not a CVE waiver or vulnerability scan."}


if __name__ == "__main__":
    report = inventory()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["package_inventory"] == "checked" and report["perl_search_paths"] == "checked" else 1)
