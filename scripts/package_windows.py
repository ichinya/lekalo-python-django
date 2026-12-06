"""Stage this reader with the interpreter from an existing lekalo-python Windows package."""

import argparse
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def build(python_package, destination):
    base = json.loads((python_package / "lekalo.package.json").read_bytes())
    if base["id"] != "lekalo-python" or base["command"][0] != "cpython/python.exe":
        raise ValueError("expected the packaged lekalo-python Windows interpreter")
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "package"
        (stage / "runtime").mkdir(parents=True)
        (stage / "cpython").mkdir()
        manifest = json.loads((ROOT / "lekalo.package.json").read_bytes())
        for entry in manifest["files"]:
            shutil.copyfile(ROOT / entry, stage / entry)
        for entry in base["files"]:
            if not entry.startswith("cpython/"):
                continue
            name = entry.removeprefix("cpython/")
            if (
                not name
                or Path(name).name != name
                or name in {".", ".."}
                or ":" in name
                or "\\" in name
            ):
                raise ValueError("invalid interpreter filename")
            shutil.copyfile(python_package / entry, stage / entry)
            manifest["files"].append(entry)
        manifest["command"][0] = base["command"][0]
        (stage / "lekalo.package.json").write_bytes(
            (json.dumps(manifest, indent=2) + "\n").encode()
        )
        stage.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_package", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.python_package, args.destination)
