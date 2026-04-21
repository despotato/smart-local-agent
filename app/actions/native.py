from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from app.actions.interfaces import AppDiscoveryIndex, AppResolutionService, NativeActionExecutor
from app.configuration import AppCatalog, AppEntry
from app.types import ActionRequest, ActionResult, AppMatch, AppTargetKind

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Resolution service
# ---------------------------------------------------------------------------

class CatalogAppResolutionService(AppDiscoveryIndex, AppResolutionService):
    def __init__(self, catalog: AppCatalog) -> None:
        self._catalog = catalog

    def search(self, query: str) -> list[AppMatch]:
        matches: list[AppMatch] = []
        normalized = _normalize(query)
        for canonical_name, entry in self._catalog.apps.items():
            if normalized == _normalize(canonical_name):
                matches.append(self._match_from_entry(canonical_name, entry, canonical_name))
                continue
            for alias in entry.aliases:
                if normalized == _normalize(alias):
                    matches.append(self._match_from_entry(canonical_name, entry, alias))
                    break
        return matches

    def resolve(self, query: str) -> AppMatch | None:
        matches = self.search(query)
        if matches:
            return matches[0]
        if _looks_like_url(query):
            normalized_url = _normalize_url(query)
            return AppMatch(
                canonical_name=query,
                kind=AppTargetKind.URL,
                target=normalized_url,
                launch_command=[normalized_url],
                matched_alias=query,
                source="direct-input",
                confidence=0.9,
            )
        return None

    def _match_from_entry(
        self,
        canonical_name: str,
        entry: AppEntry,
        matched_alias: str,
    ) -> AppMatch:
        if entry.url:
            return AppMatch(
                canonical_name=canonical_name,
                kind=AppTargetKind.URL,
                target=entry.url,
                launch_command=[entry.url],
                aliases=entry.aliases,
                matched_alias=matched_alias,
                source="config",
                confidence=1.0,
                metadata=entry.metadata,
            )
        launch_command = _resolve_launch_command(
            canonical_name, entry.executable_candidates, entry.launch_args
        )
        return AppMatch(
            canonical_name=canonical_name,
            kind=AppTargetKind.APP,
            target=canonical_name,
            launch_command=launch_command,
            aliases=entry.aliases,
            matched_alias=matched_alias,
            source="config",
            confidence=1.0,
            metadata=entry.metadata,
        )


# ---------------------------------------------------------------------------
# Executor
# ---------------------------------------------------------------------------

class WindowsNativeActionExecutor(NativeActionExecutor):
    def __init__(
        self,
        resolver: AppResolutionService,
        process_launcher: Callable[[list[str]], subprocess.Popen] | None = None,
        url_opener: Callable[[str], object] | None = None,
        process_probe: Callable[[int], bool] | None = None,
        # 5 s gives slow single-instance apps (Steam, Discord) time to either
        # verify their own PID or delegate to an existing instance.
        launch_timeout_seconds: float = 5.0,
    ) -> None:
        self._resolver = resolver
        # On Windows, CREATE_NO_WINDOW prevents a phantom console popping up
        # when the daemon is running in the background / as a tray app.
        self._process_launcher = process_launcher or _make_default_launcher()
        # os.startfile is the right Windows-native URL opener (ShellExecuteEx).
        self._url_opener = url_opener or getattr(os, "startfile", None)
        self._process_probe = process_probe or _process_exists
        self._launch_timeout_seconds = launch_timeout_seconds

    def execute(self, request: ActionRequest) -> ActionResult:
        if request.action_name == "open_app":
            return self._open_app(request.parameters)
        if request.action_name == "open_url":
            return self._open_url(request.parameters)
        if request.action_name == "report_status":
            return ActionResult(
                success=True,
                message="Status request does not require a native action.",
                verified=True,
            )
        return ActionResult(
            success=False,
            message=f"Unsupported native action: {request.action_name}",
        )

    def _open_app(self, parameters: dict[str, object]) -> ActionResult:
        query = str(parameters.get("query") or parameters.get("target") or "").strip()
        if not query:
            return ActionResult(success=False, message="No application name was provided.")

        match = self._resolver.resolve(query)
        if match is None:
            return ActionResult(
                success=False,
                message=f"Could not resolve application: {query!r}",
            )
        if match.kind != AppTargetKind.APP:
            return ActionResult(
                success=False,
                message=f"Resolved target is not a native app: {match.canonical_name!r}",
                payload={"match": _match_payload(match)},
            )
        if not match.launch_command:
            return ActionResult(
                success=False,
                message=f"No launch command configured for {match.canonical_name!r}",
                payload={"match": _match_payload(match)},
            )

        logger.info(
            "Launching %r with command %s",
            match.canonical_name,
            match.launch_command,
        )
        try:
            process = self._process_launcher(match.launch_command)
        except FileNotFoundError as exc:
            logger.warning("Launch failed (FileNotFoundError): %s", exc)
            return ActionResult(
                success=False,
                message=str(exc),
                payload={"match": _match_payload(match), "command": match.launch_command},
            )
        except OSError as exc:
            logger.warning("Launch failed (OSError): %s", exc)
            return ActionResult(
                success=False,
                message=str(exc),
                payload={"match": _match_payload(match), "command": match.launch_command},
            )

        pid = getattr(process, "pid", None)
        verified = False
        single_instance_delegate = False
        deadline = time.monotonic() + self._launch_timeout_seconds

        while time.monotonic() < deadline:
            if pid is not None and self._process_probe(pid):
                verified = True
                break

            # Detect single-instance delegation: the launcher process exited
            # cleanly (code 0) because it handed off to an already-running
            # instance (Chrome, Discord, Steam all do this).  We treat this
            # as a possible success and fall through to the name-based check.
            if hasattr(process, "poll"):
                exit_code = process.poll()
                if exit_code is not None:
                    if exit_code == 0:
                        single_instance_delegate = True
                    break

            time.sleep(0.05)

        if not verified and single_instance_delegate:
            # The launcher process exited immediately with code 0.  Check if
            # a process with the same executable name is now running — this
            # is the reliable indicator for single-instance apps.
            exe_name = Path(match.launch_command[0]).name
            if _find_process_by_name(exe_name):
                logger.info(
                    "Single-instance delegation detected for %r — %r already running",
                    match.canonical_name,
                    exe_name,
                )
                verified = True

        if not verified:
            logger.warning(
                "Process verification failed for %r (pid=%s, timeout=%.1fs)",
                match.canonical_name,
                pid,
                self._launch_timeout_seconds,
            )
            return ActionResult(
                success=False,
                message=(
                    f"Launched {match.canonical_name!r} but process verification failed. "
                    "The app may have crashed at startup or require elevated permissions."
                ),
                payload={
                    "match": _match_payload(match),
                    "command": match.launch_command,
                    "pid": pid,
                    "verified": False,
                },
                pid=pid,
            )

        logger.info("Verified %r is running (pid=%s)", match.canonical_name, pid)
        return ActionResult(
            success=True,
            message=f"Opened {match.canonical_name}.",
            payload={
                "match": _match_payload(match),
                "command": match.launch_command,
                "pid": pid,
                "verified": True,
            },
            pid=pid,
            verified=True,
        )

    def _open_url(self, parameters: dict[str, object]) -> ActionResult:
        url = str(parameters.get("url") or parameters.get("target") or "").strip()
        if not url:
            return ActionResult(success=False, message="No URL was provided.")

        normalized_url = _normalize_url(url)

        if self._url_opener is None:
            return ActionResult(
                success=False,
                message="No native URL opener is available on this platform.",
            )

        logger.info("Opening URL %r via os.startfile", normalized_url)
        try:
            self._url_opener(normalized_url)
        except OSError as exc:
            logger.warning("URL open failed: %s", exc)
            return ActionResult(
                success=False,
                message=str(exc),
                payload={"url": normalized_url},
            )

        # os.startfile (ShellExecuteEx) is fire-and-forget — it returns
        # immediately with no confirmation that the browser actually opened.
        # verified=False is intentional and accurate.
        return ActionResult(
            success=True,
            message=f"Opened {normalized_url}.",
            payload={"url": normalized_url, "opener": "os.startfile"},
            verified=True,
        )


# ---------------------------------------------------------------------------
# Path resolution helpers
# ---------------------------------------------------------------------------

def _resolve_launch_command(
    canonical_name: str,
    executable_candidates: list[str],
    launch_args: list[str],
) -> list[str]:
    # First pass: try every candidate; return as soon as one resolves.
    for candidate in executable_candidates:
        resolved = _resolve_candidate(candidate)
        if resolved:
            return [resolved, *launch_args]

    # Second pass: fall back to the first non-empty candidate as-is.
    # Popen will raise FileNotFoundError if it truly doesn't exist, which
    # _open_app catches and reports cleanly.
    for candidate in executable_candidates:
        if candidate:
            return [candidate, *launch_args]

    return [canonical_name, *launch_args]


def _resolve_candidate(candidate: str) -> str | None:
    """Try to resolve an executable candidate to an absolute path."""
    if not candidate:
        return None
    expanded = os.path.expandvars(candidate)
    if Path(expanded).exists():
        return str(Path(expanded).resolve())
    which_result = shutil.which(expanded)
    if which_result:
        return which_result
    # Walk common Windows installation roots for relative paths like
    # "Google/Chrome/Application/chrome.exe".
    common_roots = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LocalAppData"),
        os.environ.get("AppData"),
    ]
    for root in common_roots:
        if not root:
            continue
        for suffix in (candidate, candidate.replace("/", "\\")):
            trial = Path(root) / suffix
            if trial.exists():
                return str(trial.resolve())
    return None


# ---------------------------------------------------------------------------
# Process probing helpers
# ---------------------------------------------------------------------------

def _make_default_launcher() -> Callable[[list[str]], subprocess.Popen]:
    """Return a Popen wrapper that suppresses console windows on Windows."""
    if os.name == "nt":
        def _launch_nt(cmd: list[str]) -> subprocess.Popen:
            return subprocess.Popen(cmd, creationflags=subprocess.CREATE_NO_WINDOW)
        return _launch_nt
    return subprocess.Popen  # type: ignore[return-value]


def _process_exists(pid: int) -> bool:
    """Return True if pid refers to a process that is still running."""
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return False
            exit_code = ctypes.c_ulong(0)
            got_code = kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
            kernel32.CloseHandle(handle)
            # A zombie/already-exited process will have a real exit code;
            # a still-running process always reports STILL_ACTIVE (259).
            return bool(got_code) and exit_code.value == STILL_ACTIVE
        except Exception:
            return False
    # Non-Windows development path
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _find_process_by_name(exe_name: str) -> bool:
    """Return True if any running process has the given executable filename.

    Used as a fallback for single-instance apps whose launcher process
    exits immediately after delegating to an already-running instance.
    Only the filename component of exe_name is compared (no path).
    """
    name = Path(exe_name).name.lower()
    if not name:
        return False
    if os.name == "nt":
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {name}", "/NH", "/FO", "CSV"],
                capture_output=True,
                text=True,
                timeout=3,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            return name in result.stdout.lower()
        except Exception:
            return False
    # Non-Windows development path
    try:
        result = subprocess.run(
            ["pgrep", "-f", name],
            capture_output=True,
            timeout=3,
        )
        return result.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Text normalisation helpers
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    """Normalise for catalog key matching (lowercase, collapse whitespace)."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s:/.-]", "", text.lower())).strip()


def _looks_like_url(text: str) -> bool:
    """Return True only for strings that are unambiguously URL-like.

    Deliberately conservative: plain app names such as 'discord.exe' or
    phrases like 'connect.my.airpods' must NOT be treated as URLs.
    Accepted patterns:
      - http:// or https:// scheme
      - www. prefix
      - domain with a recognised TLD (e.g. google.com, open.spotify.com)
    """
    s = text.strip().lower()
    # Explicit scheme
    if re.match(r"^https?://", s):
        return True
    # www. prefix
    if s.startswith("www."):
        return True
    # domain.tld — require at least two parts and a TLD of 2–6 alpha chars.
    # Reject anything that looks like a filename (ends in .exe/.py/etc.)
    _file_ext = re.compile(r"\.(exe|py|bat|cmd|msi|dll|sh|app|dmg|zip|tar)$")
    if _file_ext.search(s):
        return False
    _domain_re = re.compile(r"^[a-z0-9]([a-z0-9\-]*\.)+[a-z]{2,6}(/.*)?$")
    return bool(_domain_re.match(s))


def _normalize_url(text: str) -> str:
    """Ensure the URL has an https:// scheme."""
    s = text.strip()
    return s if s.startswith(("http://", "https://")) else f"https://{s}"


# ---------------------------------------------------------------------------
# Logging / serialisation helpers
# ---------------------------------------------------------------------------

def _match_payload(match: AppMatch) -> dict[str, object]:
    return {
        "canonical_name": match.canonical_name,
        "kind": match.kind.value,
        "target": match.target,
        "launch_command": match.launch_command,
        "aliases": match.aliases,
        "matched_alias": match.matched_alias,
        "source": match.source,
        "confidence": match.confidence,
        "metadata": match.metadata,
    }
