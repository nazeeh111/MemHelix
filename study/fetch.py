"""Download only the pinned public inputs to an untracked data directory."""

import argparse
import subprocess
from pathlib import Path

from .choice import ENGINE
from .data import REPOS


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, text=True, stdout=subprocess.PIPE
    ).stdout


def checkout(dest, repo, version, *, engine=False):
    if not dest.exists():
        dest.mkdir(parents=True)
    if not any(dest.iterdir()):
        git(dest, "init", "--quiet")
        git(dest, "remote", "add", "origin", f"https://github.com/{repo}.git")
    if not (dest / ".git").is_dir():
        raise ValueError(f"choose a new location for {repo}")
    current = git(dest, "remote", "get-url", "origin").strip().removesuffix(".git")
    if current != f"https://github.com/{repo}":
        raise ValueError(f"directory belongs to another repository: {repo}")
    present = subprocess.run(
        ["git", "-C", str(dest), "rev-parse", "--verify", "HEAD"], text=True, capture_output=True
    )
    if present.returncode == 0:
        if present.stdout.strip() != version:
            raise ValueError(f"existing revision differs: {repo}. Use a new directory.")
        return
    git(dest, "fetch", "--no-tags", "--depth=1", "origin", version)
    if engine:
        git(dest, "sparse-checkout", "init", "--no-cone")
        git(
            dest,
            "sparse-checkout",
            "set",
            "--no-cone",
            "/include/",
            "/src/",
            "/ggml/include/",
            "/ggml/src/",
            "/LICENSE",
        )
    git(dest, "checkout", "--detach", "--quiet", version)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("runs/public"))
    p.add_argument("--engine", action="store_true")
    args = p.parse_args()
    for name, (repo, version) in REPOS.items():
        checkout(args.data / name, repo, version)
        print(name, version)
    if args.engine:
        checkout(args.data / "llama", "ggml-org/llama.cpp", ENGINE, engine=True)
        print("llama.cpp", ENGINE)


if __name__ == "__main__":
    main()
