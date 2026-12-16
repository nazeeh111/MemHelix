"""Compile the public source ZIP from scratch with pdfLaTeX, then render every page."""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from pypdf import PdfReader

from memhelix.media import checksum

TEX = ("main.tex", "values.tex", "references.tex")


def pack(folder):
    archive = folder / "arxiv-source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for file in TEX:
            body = (folder / file).read_bytes()
            if b"TODO" in body or (str(Path.home()) + os.sep).encode() in body:
                raise ValueError("local-only content in source")
            member = zipfile.ZipInfo(file, (2026, 12, 15, 0, 0, 0))
            member.external_attr = 0o644 << 16
            z.writestr(member, body, compress_type=zipfile.ZIP_DEFLATED)
    return archive


def build(folder, render, strict=True):
    archive = pack(folder)
    render.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as stage:
        target = Path(stage)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() or tuple(z.namelist()) != TEX:
                raise ValueError("bundle does not match source list")
            for entry in z.namelist():
                (target / entry).write_bytes(z.read(entry))
        for run in range(3):
            proc = subprocess.run(
                [
                    "pdflatex",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "main.tex",
                ],
                cwd=target,
                env=dict(os.environ, SOURCE_DATE_EPOCH="1797292800", FORCE_SOURCE_DATE="1"),
                capture_output=True,
                text=True,
                errors="replace",
            )
            (render / f"compile-{run}.log").write_text(proc.stdout + proc.stderr)
            if proc.returncode:
                raise RuntimeError(proc.stdout[-1300:])
        log = (target / "main.log").read_text(errors="replace")
        bad = [
            s
            for s in log.splitlines()
            if re.search(
                r"Overfull|undefined|Missing character|multiply defined|Rerun to get|Label.s. may have changed",
                s,
                re.I,
            )
        ]
        if bad:
            print("Review typesetting:", bad)
            if strict:
                raise ValueError("Unresolved typesetting issues")
        output = folder / "paper.pdf"
        shutil.copyfile(target / "main.pdf", output)
    reader = PdfReader(output)
    pages = [p.extract_text() for p in reader.pages]
    if not pages or any(len(t) < 120 or "??" in t or "\x00" in t for t in pages):
        raise ValueError("blank page, null character or unresolved cross-reference")
    for n, t in enumerate(pages, 1):
        print(n, len(t), t[:40].replace("\n", " "), t[-45:].replace("\n", " "))
    (render / "text.txt").write_text("\n\f\n".join(pages))
    subprocess.run(
        ["pdftoppm", "-png", "-scale-to", "1400", str(output), str(render / "page")], check=True
    )
    if len(list(render.glob("page-*.png"))) != len(pages):
        raise ValueError("unexpected number of rasterized pages, use a fresh render directory")
    print("Zip and PDF SHA-256", checksum(archive.read_bytes()), checksum(output.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("paper"))
    parser.add_argument("--render", type=Path, default=Path(".local/pages"))
    parser.add_argument("--draft", action="store_true")
    opts = parser.parse_args()
    build(opts.source, opts.render, not opts.draft)
