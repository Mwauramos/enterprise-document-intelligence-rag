"""Audit installed packages and attest the source-pinned Pillow build separately."""
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

PATCHED = "13.1.0.dev0"
REVISION = "f1d7ae17507a9131ee5f7599dd045a6ef4d40e08"
SOURCE_DIGEST = "df52016021bf423b62e56a09d5feb303d3ff429c320df4b2dbe7dff6bff25e05"


def patch_provenance():
    actual = version("Pillow")
    marker = Path("/build-provenance/pillow-wheel.sha256")
    pinned = f"Pillow @ https://codeload.github.com/python-pillow/Pillow/tar.gz/{REVISION}#sha256={SOURCE_DIGEST}"
    if actual != PATCHED or pinned not in Path("/build-provenance/requirements.txt").read_text():
        raise SystemExit("Pillow security source pin does not match the vetted revision")
    wheel_digest, filename = marker.read_text().strip().split(maxsplit=1)
    if len(wheel_digest) != 64 or not Path(filename).name.startswith("pillow-13.1.0.dev0-"):
        raise SystemExit("Missing Pillow build provenance")
    return {
        "version": actual, "upstream_revision": REVISION, "source_sha256": SOURCE_DIGEST,
        "wheel_sha256": wheel_digest, "fix": "GHSA-rr9w-vmjp-9cg9",
        "verification": "Upstream archive hash enforced by pip; build wheel hash recorded before installation",
    }


def main():
    provenance = patch_provenance()
    command = subprocess.run([sys.executable, "-m", "pip_audit", "--local",
                              "--format", "json", "--progress-spinner", "off"],
                             check=False, capture_output=True, text=True)
    audit = json.loads(command.stdout)
    rows = audit["dependencies"]
    advisory_rows = [row for row in rows if row.get("vulns")]
    unverified = [row for row in rows if row.get("skip_reason")]
    separately_verified = [row for row in unverified
                           if row["name"].lower() == "pillow" and PATCHED in row["skip_reason"]
                           and "not found on pypi" in row["skip_reason"].lower()]
    remaining = [row for row in unverified if row not in separately_verified]
    print(json.dumps(dict(dependencies=len(rows), scanner_findings=advisory_rows,
                          scanner_skips=unverified, unreviewed_skips=remaining,
                          source_verified_pillow=provenance, pip_audit_exit=command.returncode), indent=2))
    if command.returncode or advisory_rows or remaining or not any(row["name"].lower() == "pillow" for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
