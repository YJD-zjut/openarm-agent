#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys


def run(command: list[str]) -> dict:
    executable = shutil.which(command[0])
    if executable is None:
        return {"available": False, "command": command, "error": f"{command[0]} not found"}
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=8, check=False)
    except Exception as exc:
        return {"available": False, "command": command, "error": f"{type(exc).__name__}: {exc}"}
    return {
        "available": result.returncode == 0,
        "command": command,
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def python_modules() -> dict:
    modules = {}
    for name in ["torch", "pytorch3d", "nvdiffrast", "kaolin", "trimesh"]:
        try:
            module = __import__(name)
            payload = {"available": True, "version": str(getattr(module, "__version__", ""))}
            if name == "torch":
                payload["cuda_available"] = bool(module.cuda.is_available())
                payload["torch_cuda"] = str(module.version.cuda)
            modules[name] = payload
        except Exception as exc:
            modules[name] = {"available": False, "error": f"{type(exc).__name__}: {exc}"}
    return modules


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check local readiness for FoundationPose/MegaPose-style CAD pose backends.")
    parser.add_argument("--json", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    report = {
        "gpu": run(["nvidia-smi"]),
        "docker": run(["docker", "--version"]),
        "nvcc": run(["nvcc", "--version"]),
        "python": {
            "executable": sys.executable,
            "modules": python_modules(),
        },
        "foundationpose_readiness": {
            "docker_route": "requires docker plus NVIDIA container runtime",
            "conda_route": "requires CUDA toolkit nvcc plus PyTorch3D and NVDiffRast builds",
        },
    }
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"python: {sys.executable}")
        print(f"nvidia-smi: {'ok' if report['gpu']['available'] else report['gpu'].get('error', 'failed')}")
        print(f"docker: {'ok' if report['docker']['available'] else report['docker'].get('error', 'failed')}")
        print(f"nvcc: {'ok' if report['nvcc']['available'] else report['nvcc'].get('error', 'failed')}")
        for name, payload in report["python"]["modules"].items():
            suffix = ""
            if name == "torch" and payload.get("available"):
                suffix = f" cuda_available={payload.get('cuda_available')} torch_cuda={payload.get('torch_cuda')}"
            print(f"{name}: {'ok' if payload.get('available') else payload.get('error')}{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
