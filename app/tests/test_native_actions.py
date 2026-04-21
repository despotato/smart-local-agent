from __future__ import annotations

import sys
import uuid
from pathlib import Path

from app.actions.native import CatalogAppResolutionService, WindowsNativeActionExecutor
from app.configuration import AppCatalog, AppEntry
from app.types import ActionRequest


def test_open_app_success_verifies_process() -> None:
    scratch_dir = _scratch_dir("open-app")
    script = scratch_dir / "run_demo.py"
    script.write_text("import time\ntime.sleep(2)\n", encoding="utf-8")

    catalog = AppCatalog(
        apps={
            "demo": AppEntry(
                canonical_name="demo",
                aliases=["demo"],
                executable_candidates=[sys.executable],
                launch_args=[str(script)],
            )
        }
    )
    executor = WindowsNativeActionExecutor(CatalogAppResolutionService(catalog), launch_timeout_seconds=3.0)

    result = executor.execute(ActionRequest(action_name="open_app", parameters={"query": "demo"}))

    assert result.success is True
    assert result.verified is True
    assert result.pid is not None
    assert result.payload["match"]["canonical_name"] == "demo"


def test_open_app_failure_returns_structured_result() -> None:
    catalog = AppCatalog(
        apps={
            "missing": AppEntry(
                canonical_name="missing",
                aliases=["missing"],
                executable_candidates=["__definitely_missing_executable__.exe"],
            )
        }
    )
    executor = WindowsNativeActionExecutor(CatalogAppResolutionService(catalog), launch_timeout_seconds=0.2)

    result = executor.execute(ActionRequest(action_name="open_app", parameters={"query": "missing"}))

    assert result.success is False
    assert result.verified is False
    assert result.message


def test_open_url_success_returns_structured_result() -> None:
    catalog = AppCatalog(apps={})
    opened: list[str] = []
    executor = WindowsNativeActionExecutor(
        CatalogAppResolutionService(catalog),
        url_opener=lambda url: opened.append(url),
    )

    result = executor.execute(ActionRequest(action_name="open_url", parameters={"url": "instagram"}))

    assert result.success is True
    assert result.verified is True
    assert opened == ["https://instagram"]


def _scratch_dir(label: str) -> Path:
    path = Path.cwd() / ".test_artifacts" / f"{label}-{uuid.uuid4().hex}"
    path.mkdir(parents=True, exist_ok=True)
    return path
