"""Recreate the local CPU-only decoder build on Apple silicon with Clang and Accelerate."""

import argparse
import concurrent.futures
import hashlib
import platform
import re
import subprocess
from pathlib import Path

from .choice import ENGINE


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=Path("runs/public/llama"))
    p.add_argument("--build", type=Path, default=Path("runs/reader"))
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--list", action="store_true", help="check the source list without compiling")
    args = p.parse_args()
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        p.error("use the CMake instructions for other systems")
    src = args.source.resolve()
    out = args.build.resolve()
    out.mkdir(parents=True, exist_ok=True)
    pin = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
    if pin != ENGINE:
        raise ValueError("incorrect llama.cpp revision")
    subprocess.run(
        [
            "git",
            "-C",
            str(src),
            "diff",
            "--quiet",
            "HEAD",
            "--",
            "include",
            "src",
            "ggml/include",
            "ggml/src",
        ],
        check=True,
    )
    g = src / "ggml/src"
    c = g / "ggml-cpu"
    for name, folder in [("ggml-version.h", g), ("llama-version.h", src / "src")]:
        s = (folder / (name + ".in")).read_text()

        def sub(m):
            key = m[1]
            if "COMMIT" in key:
                return "1579b025"
            if key.endswith("MAJOR"):
                return "1"
            if key.endswith("MINOR"):
                return "2"
            if key.endswith("PATCH"):
                return "0"
            if key.startswith("GGML"):
                return "1.2.0"
            return "1.1.1"

        (out / name).write_text(re.sub(r"@([^@]+)@", sub, s))
    files = list(sorted((src / "src").glob("*.cpp")))
    models = sorted((src / "src/models").glob("*.cpp"))
    for i in range(0, len(models), 16):
        grp = out / f"models{i}.cpp"
        grp.write_text("".join(f'#include "{f.resolve()}"\n' for f in models[i : i + 16]))
        files.append(grp)
    files += [
        g / name
        for name in [
            "ggml.c",
            "ggml.cpp",
            "ggml-alloc.c",
            "ggml-backend.cpp",
            "ggml-backend-meta.cpp",
            "ggml-opt.cpp",
            "ggml-threading.cpp",
            "ggml-quants.c",
            "gguf.cpp",
            "ggml-backend-dl.cpp",
            "ggml-backend-reg.cpp",
            "ggml-blas/ggml-blas.cpp",
        ]
    ]
    files += [
        c / name
        for name in re.findall(
            r"ggml-cpu/([a-zA-Z0-9_/-]+\.c(?:pp)?)\n",
            (c / "CMakeLists.txt").read_text().split("target_compile_features")[0],
        )
    ]
    files += [c / "arch/arm/quants.c", c / "arch/arm/repack.cpp"]
    flags = [
        "-O2",
        "-arch",
        "arm64",
        "-mcpu=native",
        "-DNDEBUG",
        "-DGGML_USE_CPU",
        "-DGGML_USE_CPU_REPACK",
        "-DGGML_USE_ACCELERATE",
        "-DGGML_USE_BLAS",
        "-DGGML_BLAS_USE_ACCELERATE",
        "-DACCELERATE_NEW_LAPACK",
        "-DACCELERATE_LAPACK_ILP64",
        "-D_DARWIN_C_SOURCE",
    ]
    flags += [
        "-I" + str(q) for q in [out, src / "include", src / "src", g.parent / "include", g, c]
    ]

    def compile(f):
        obj = out / (
            str(f.relative_to(out) if out in f.parents else f.relative_to(src)).replace("/", "_")
            + ".o"
        )
        if not obj.exists():
            log = Path(str(obj) + ".log")
            cmd = ["clang", "-std=gnu11"] if f.suffix == ".c" else ["clang++", "-std=c++17"]
            with log.open("w") as outlog:
                code = subprocess.call(
                    [*cmd, *flags, "-c", str(f), "-o", str(obj)], stdout=outlog, stderr=outlog
                )
            print(f, code, flush=True)
            if code:
                return None
        return obj

    if len(files) != 73 or not all(f.is_file() for f in files):
        raise RuntimeError("unexpected engine sources")
    print(len(files), "source units", flush=True)
    if args.list:
        return
    configuration = hashlib.sha256(
        repr((ENGINE, flags, subprocess.check_output(["clang", "--version"]))).encode()
    ).hexdigest()
    stamp = out / "configuration"
    if stamp.exists() and stamp.read_text() != configuration:
        raise RuntimeError("choose a clean build directory")
    stamp.write_text(configuration)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        objs = list(pool.map(compile, files))
    if not all(objs):
        raise RuntimeError("compilation failed")
    subprocess.run(["ar", "rcs", str(out / "liblocal.a"), *map(str, objs)], check=True)

    subprocess.run(
        [
            "clang++",
            "-std=c++17",
            "-O2",
            "-I" + str(src / "include"),
            "-I" + str(g.parent / "include"),
            "study/choice.cpp",
            str(out / "liblocal.a"),
            "-framework",
            "Accelerate",
            "-o",
            str(out / "choice"),
        ],
        check=True,
    )
    print("Decoder", out / "choice")


if __name__ == "__main__":
    main()
