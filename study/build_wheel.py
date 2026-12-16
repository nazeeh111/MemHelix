"""Rebuild the local wheel from tracked package inputs, then test it in isolation."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .distribution import WHEEL, check_wheel
from .seal import sha

EPOCH = "1797292800"
VERSION = "0.2.0"
PIP = [sys.executable, "-m", "pip", "--disable-pip-version-check", "--no-cache-dir"]
INPUTS = ("memhelix", "README.md", "pyproject.toml", "LICENSE", "NOTICE")
CHECK = """
from importlib.metadata import version
from pathlib import Path

import memhelix
from memhelix.canonical import inspect_questions
from memhelix.spectrum import queue_budget
from memhelix.evolution import Manager
from memhelix.workbench import preview

assert version("memhelix") == "0.2.0"
assert Path(memhelix.__file__).resolve().is_relative_to(Path("installed").resolve())
with Manager("example.sqlite") as m:
    assert m.validate()
    assert m.answer("finish", scope="tomorrow")["value"] == "orange"
    assert m.answer("finish", scope="today")["value"] == "lilac"
    assert not inspect_questions(m,"finish",scope="today")["fixed"]
    assert queue_budget(m, [("finish", "tomorrow"),("finish", "today")]).upper == 0
preview("demo.html")
assert "Ask next" in Path("demo.html").read_text()
"""


def stage(path):
    files = subprocess.check_output(["git", "ls-files", "-z", "--", *INPUTS]).decode().strip("\0")
    if not files or "pyproject.toml" not in files.split("\0"):
        raise ValueError("run from the root of a Git checkout")
    for name in files.split("\0"):
        src = Path(name)
        if src.is_symlink() or not src.is_file() or not src.resolve().is_relative_to(Path.cwd()):
            raise ValueError(f"invalid package input {src}")
        target = path / src
        target.parent.mkdir(exist_ok=True, parents=True)
        target.write_bytes(src.read_bytes())


def build(out, verify):
    env = {**os.environ, "SOURCE_DATE_EPOCH": EPOCH, "PYTHONHASHSEED": "0"}
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        stage(root / "src")
        subprocess.run(
            [
                *PIP,
                "wheel",
                "--no-build-isolation",
                "--no-index",
                "--no-deps",
                "--wheel-dir",
                str(root),
                ".",
            ],
            cwd=root / "src",
            env=env,
            check=True,
        )
        wheel = root / Path(WHEEL).name
        check_wheel(wheel, VERSION)
        subprocess.run(
            [*PIP, "install", "--no-deps", "--no-index", "--target", "installed", str(wheel)],
            cwd=root,
            env=env,
            check=True,
        )
        env["PYTHONPATH"] = str(root / "installed")
        subprocess.run(
            [sys.executable, "-m", "memhelix.evolution", "demo", "--db", "example.sqlite"],
            cwd=root,
            env=env,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        subprocess.run([sys.executable, "-c", CHECK], cwd=root, env=env, check=True)
        new = wheel.read_bytes()
        if verify:
            if new != out.read_bytes():
                raise ValueError("wheel bytes differ. Check the release toolchain in docs/run.md")
        else:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(new)
        print("Verified" if verify else "Built", out, len(new), "bytes", sha(new))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--write",
        action="store_true",
        help="replace the wheel after a successful build and smoke test",
    )
    p.add_argument("--folder", type=Path, default=Path(WHEEL).parent)
    args = p.parse_args()
    build(args.folder / Path(WHEEL).name, not args.write)
