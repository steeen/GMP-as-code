"""Verify that every file in source/official/ matches the SHA-256 recorded in its README table."""
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "source" / "official"


def main():
    rows = re.findall(r"^\| (\S+\.txt) \|.*\| ([0-9a-f]{64}) \|$", (ROOT / "README.md").read_text(), re.M)
    errors = []
    listed = {name for name, _ in rows}
    for name, expected in rows:
        path = ROOT / name
        if not path.exists():
            errors.append(f"{name}: listed but missing")
            continue
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            errors.append(f"{name}: SHA-256 {actual} differs from the recorded {expected}")
    for path in ROOT.glob("*.txt"):
        if path.name not in listed:
            errors.append(f"{path.name}: present but not listed in README.md")
    if errors:
        print("FAIL\n  - " + "\n  - ".join(errors))
        return 1
    print(f"PASS — {len(rows)} official texts match their recorded SHA-256")
    return 0


if __name__ == "__main__":
    sys.exit(main())
