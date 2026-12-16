"""Check the distributed wheels, paper sources and release checksums."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
import zipfile
from base64 import urlsafe_b64encode
from pathlib import Path

from pypdf import PdfReader

from .seal import sha

WHEEL = "downloads/memhelix-0.2.0-py3-none-any.whl"
PILOT = "downloads/memhelix-0.1.0-py3-none-any.whl"
SUBMISSION = ("main.tex", "values.tex", "references.tex")
PRIMARY = (
    WHEEL,
    "downloads/decisions.html",
    "downloads/evaluation.html",
    "paper/paper.pdf",
    "paper/arxiv-source.zip",
    "memhelix/evolution/prior.json",
)
EARLIER = (
    PILOT,
    "downloads/walkthrough.html",
    "pilot/arxiv-source.zip",
    "pilot/paper.pdf",
    "results/checkpoints.json.gz",
    "results/training.json.gz",
    "results/scores.csv",
)
LEGACY_EXCLUSIONS = (
    "memhelix/evolution/",
    "memhelix/workbench.",
    "memhelix/strategy.py",
    "memhelix/reward_bits.py",
    "memhelix/canonical.py",
    "memhelix/spectrum.py",
)


def check_wheel(file, version, legacy=False):
    suffixes = {".py", ".css", ".html", ".json"}
    members = {
        str(p.as_posix())
        for p in Path("memhelix").rglob("*")
        if p.suffix in suffixes
        and p.is_file()
        and not (legacy and p.as_posix().startswith(LEGACY_EXCLUSIONS))
    }
    info = f"memhelix-{version}.dist-info/"
    extras = {
        "licenses/NOTICE",
        "licenses/LICENSE",
        "METADATA",
        "WHEEL",
        "RECORD",
        "entry_points.txt",
        "top_level.txt",
    }
    with zipfile.ZipFile(file) as z:
        if (
            z.testzip()
            or set(z.namelist()) != members | {info + k for k in extras}
            or len(z.namelist()) != len(members) + len(extras)
        ):
            raise ValueError("wheel membership")
        manifest = list(csv.reader(io.StringIO(z.read(info + "RECORD").decode())))
        if len(manifest) != len(z.namelist()) or {k for k, _, _ in manifest} != set(z.namelist()):
            raise ValueError("wheel RECORD membership")
        for name, entry, size in manifest:
            raw = z.read(name)
            if name == info + "RECORD":
                if entry or size:
                    raise ValueError("wheel RECORD self-reference")
                continue
            key = urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
            if entry != "sha256=" + key or size != str(len(raw)):
                raise ValueError(f"wheel member digest {name}")
            if name in members and Path(name).read_bytes() != raw:
                raise ValueError(f"wheel source drift {name}")
        if not legacy:
            for doc in ("NOTICE", "LICENSE"):
                if z.read(info + "licenses/" + doc) != Path(doc).read_bytes():
                    raise ValueError("wheel license mismatch")
            if Path("README.md").read_text().strip() not in z.read(info + "METADATA").decode():
                raise ValueError("wheel description differs from repository")
    return len(members)


def check_paper(folder):
    with zipfile.ZipFile(folder / "arxiv-source.zip") as z:
        if tuple(z.namelist()) != SUBMISSION or z.testzip():
            raise ValueError("unexpected TeX inputs")
        for name in SUBMISSION:
            if z.read(name) != (folder / name).read_bytes():
                raise ValueError(f"stale submission source {name}")
    tex = "\n".join((folder / k).read_text() for k in SUBMISSION)
    expected = set(re.findall(r"\\href\{(https?://[^}]*)\}", tex))
    reader = PdfReader(folder / "paper.pdf")
    actual = set()
    for page in reader.pages:
        for annotation in page.get("/Annots") or []:
            url = annotation.get_object().get("/A", {}).get("/URI")
            if url:
                actual.add(str(url))
    if not expected or actual != expected:
        raise ValueError(f"{folder}: source and PDF links differ")


def sums(names, path, write):
    content = "".join(f"{sha(Path(p).read_bytes())}  {p}\n" for p in names)
    if write:
        path.write_text(content)
    elif content != path.read_text():
        raise ValueError(f"release checksum drift {path}")


def validate(write=False):
    for p in ("paper", "pilot"):
        check_paper(Path(p))
    print(
        "Packaged sources",
        check_wheel(WHEEL, "0.2.0"),
        "current,",
        check_wheel(PILOT, "0.1.0", True),
        "pilot",
    )
    archived = tuple(
        p.as_posix()
        for p in sorted(Path("evidence").iterdir())
        if p.is_file() and p.suffix in (".csv", ".json", ".gz")
    )
    sums(PRIMARY + archived, Path("downloads/SHA256SUMS"), write)
    sums(EARLIER, Path("downloads/PILOT-SHA256SUMS"), write)
    print("Checksums", len(PRIMARY + archived), len(EARLIER))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    validate(p.parse_args().write)
