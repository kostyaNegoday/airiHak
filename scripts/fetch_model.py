"""Install the selected, checksum-pinned detector from the repository release."""
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main():
    release = json.loads((ROOT / "ml/model-release.json").read_text())
    target = ROOT / "var/artifacts/models" / release["asset"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as directory:
        subprocess.run(["gh", "release", "download", release["tag"], "--repo",
                        release["repository"], "--pattern", release["asset"], "--dir", directory], check=True)
        weights = Path(directory) / release["asset"]
        with weights.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != release["sha256"]:
            raise SystemExit("Model checksum mismatch; existing weights were not replaced.")
        weights.replace(target)
    print(f"Installed {target.relative_to(ROOT)} ({actual})")


if __name__ == "__main__":
    main()
