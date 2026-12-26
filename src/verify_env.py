"""Stage 1 dependency and configuration verification for InterCheck.

Why this exists: verifies each required and optional package independently
in an isolated subprocess so a Windows Application Control DLL block on one
package (such as RDKit) cannot mask or abort checks for other packages.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from src.config_utils import PROJECT_ROOT, load_config, resolve_project_path

# (display_name, import_name, required_by_project)
DEPENDENCY_SPECS: list[tuple[str, str, bool]] = [
    ("pandas", "pandas", True),
    ("numpy", "numpy", True),
    ("scikit-learn", "sklearn", True),
    ("xgboost", "xgboost", True),
    ("lightgbm", "lightgbm", True),
    ("rdkit", "rdkit", True),
    ("requests", "requests", True),
    ("rapidfuzz", "rapidfuzz", True),
    ("shap", "shap", True),
    ("matplotlib", "matplotlib", True),
    ("fastapi", "fastapi", True),
    ("uvicorn", "uvicorn", True),
    ("pydantic", "pydantic", True),
    ("pyyaml", "yaml", True),
    ("pytest", "pytest", True),
    # Listed in STAGES.md Stage 1, but optional because AGENTS.md uses FastAPI + React.
    ("streamlit", "streamlit", False),
]


def check_single_import(display_name: str, import_name: str, required: bool) -> dict[str, Any]:
    """Import one package in a fresh subprocess and capture version or exact error."""
    probe = (
        "import importlib, importlib.metadata, json; "
        f"mod = importlib.import_module({import_name!r}); "
        "ver = getattr(mod, '__version__', None); "
        "ver = ver or importlib.metadata.version(" + repr(display_name) + "); "
        "print(json.dumps({'version': str(ver), 'file': getattr(mod, '__file__', '')}))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0:
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        return {
            "package": display_name,
            "import_name": import_name,
            "required": required,
            "status": "ok",
            "version": payload.get("version"),
            "module_file": payload.get("file"),
            "error": None,
        }

    stderr = proc.stderr.strip()
    stdout = proc.stdout.strip()
    error_text = stderr or stdout or f"Exited with return code {proc.returncode}"
    status = "not_installed" if "ModuleNotFoundError" in error_text else "import_error"
    return {
        "package": display_name,
        "import_name": import_name,
        "required": required,
        "status": status,
        "version": None,
        "module_file": None,
        "error": error_text,
    }


def main() -> int:
    """Run Stage 1 checks, save JSON report, and print concise summary."""
    config = load_config()
    reports_dir = resolve_project_path(config["paths"]["reports"])
    reports_dir.mkdir(parents=True, exist_ok=True)

    results = [
        check_single_import(display_name, import_name, required)
        for display_name, import_name, required in DEPENDENCY_SPECS
    ]

    required_failures = [
        item for item in results if item["required"] and item["status"] != "ok"
    ]
    report = {
        "stage": "Stage 1 - Setup & Dependency Verification",
        "python_executable": sys.executable,
        "python_version": sys.version,
        "config_path": str(PROJECT_ROOT / "config.yaml"),
        "seeds": config.get("seeds"),
        "results": results,
        "required_failures": [item["package"] for item in required_failures],
    }

    out_path = reports_dir / "stage1_env_check.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Python: {sys.version.splitlines()[0]}")
    print(f"Executable: {sys.executable}")
    print(f"Seeds in config.yaml: {config.get('seeds')}")
    print("-" * 72)
    for item in results:
        tag = "REQUIRED" if item["required"] else "OPTIONAL"
        if item["status"] == "ok":
            print(f"[{tag}] {item['package']:<14} OK      v{item['version']}")
        else:
            first_line = item["error"].splitlines()[-1] if item["error"] else item["status"]
            print(f"[{tag}] {item['package']:<14} {item['status'].upper():<12} {first_line}")
    print("-" * 72)
    print(f"Saved report: {out_path}")

    return 1 if required_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
