"""Zip a built library (lib.json + glyphs/*.png) for private storage, to be fetched by the API at start-up.

    python scripts/pack_library.py data/lib out/lib.zip

The zip holds your handwriting: keep it out of the repository (out/ is git-ignored) and upload it only
to a private bucket. See src/inkhand_api/remote_lib.py and deploy/README.md.
"""
from __future__ import annotations

import argparse
import zipfile
from pathlib import Path


def pack(lib_dir: Path, out: Path) -> int:
    if not (lib_dir / "lib.json").is_file():
        raise SystemExit(f"{lib_dir} has no lib.json: build the library first")
    out.parent.mkdir(parents=True, exist_ok=True)
    files = [lib_dir / "lib.json", *sorted((lib_dir / "glyphs").glob("*.png"))]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(lib_dir).as_posix())
    return len(files)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("lib_dir", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    print(f"{pack(a.lib_dir, a.out)} files -> {a.out} ({a.out.stat().st_size // 1024} KB)")
