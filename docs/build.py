"""Build and test the docs, including the local Python demo runtime."""

import hashlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

DOCS = Path(__file__).resolve().parent
ROOT = DOCS.parent
BUILD = DOCS / "_build"
HTML = BUILD / "html"
PYODIDE = "314.0.8"


def download(url, path, digest):
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        return
    with urllib.request.urlopen(url, timeout=60) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected checksum for {url}")
    path.write_bytes(data)


def browser_runtime():
    """Keep the demo self-hosted. Fetch only at build time and verify both files."""
    runtime = HTML / "_static" / "pyodide"
    runtime.mkdir(exist_ok=True)
    package = BUILD / f"pyodide-{PYODIDE}.tgz"
    download(
        f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz",
        package,
        "9a52704e0ae5b07aaacb8e4fed9f1658e8024694a078695ea45ac79dee4cefcb",
    )
    download(
        f"https://raw.githubusercontent.com/pyodide/pyodide/{PYODIDE}/LICENSE",
        runtime / "LICENSE.txt",
        "1f256ecad192880510e84ad60474eab7589218784b9a50bc7ceee34c2b91f1d5",
    )
    with tarfile.open(package) as archive:
        for name in (
            "pyodide.mjs",
            "pyodide.asm.mjs",
            "pyodide.asm.wasm",
            "pyodide-lock.json",
            "python_stdlib.zip",
        ):
            with archive.extractfile(f"package/{name}") as src:
                with (runtime / name).open("wb") as out:
                    shutil.copyfileobj(src, out)
    with ZipFile(HTML / "_static" / "example.zip", "w") as archive:
        for source in sorted((ROOT / "patternmatching").glob("*.py")):
            archive.write(source, source.relative_to(ROOT))
        archive.write(ROOT / "examples" / "symbolic.py", "symbolic.py")
        archive.write(ROOT / "LICENSE", "LICENSE")


def main():
    for builder, destination in [("doctest", BUILD / "test"), ("html", HTML)]:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "sphinx",
                "-E",
                "-W",
                "--keep-going",
                "-b",
                builder,
                "-d",
                BUILD / f"trees-{builder}",
                DOCS,
                destination,
            ],
            check=True,
        )
    browser_runtime()


if __name__ == "__main__":
    main()
