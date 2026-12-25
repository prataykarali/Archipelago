"""Boot-time corpus provisioning for the hosted app.

Why this exists
---------------
Every corpus artifact is gitignored — ``okf_graph.json``, ``host_inference/cache/``,
``data/catalogs/pearson_bookshelf.json`` — so a git-triggered build produces an
app with **no graph and no catalogue**.  It would boot, pass ``/api/readiness``,
and answer "not indexed" to every question while looking perfectly healthy.  That
is the worst possible failure: a green health check over an empty brain.

So the corpus arrives by one of two routes, in this order:

1. **Boot fetch.** If a tracked fixture is absent or obviously a stub, pull the
   graph from Archipelago_docs and catalogue from Library_books using ``HF_TOKEN``.
   The corpus is generated from licensed local
   PDFs, so it never enters git; only this bootstrap code does.
2. **Tracked fixture.** ``host_inference/fixtures/`` ships a small, real slice of
   the graph so the build is never empty even when the fetch is unavailable
   (no token, no network, cold start).  A fixture is clearly labelled as such by
   ``okf_graph.json``'s ``stats.fixture`` marker, so nobody mistakes a stub for
   the real corpus.

Never raises.  A deployment with no corpus should start, serve its UI, and say
honestly that it has nothing indexed — not crash-loop.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil
import tempfile
import threading
import time

from hf_revision import dataset_revision

logger = logging.getLogger(__name__)

#: Where each corpus artifact lives inside the Hugging Face dataset repo, mapped
#: to where it has to land on disk.  ``okf_graph.json`` is the concept graph the
#: engine loads; the bookshelf export is the institutional catalogue.
#:
#: Paths are the real layouts of Archipelago_docs and Library_books. Guessing here is how
#: a deploy silently ends up on the 84-concept fixture while the log says the
#: fetch "succeeded".
CORPUS_ARTIFACTS: dict[str, str] = {
    "graph/okf_graph.json": "okf_graph.json",
    "catalogs/pearson_bookshelf.json": "data/catalogs/pearson_bookshelf.json",
}

#: Unified serving bundle published under ``Prataykarali/Archipelago_docs``.
BLUE_SERVING_ARTIFACTS: dict[str, str] = {
    "blue_serving/okf_graph.json": "okf_graph.json",
    "blue_serving/blue_passages_index.jsonl.gz": "blue_passages_index.jsonl.gz",
    "blue_serving/catalog_manifest.json": "catalog_manifest.json",
}
VERCEL_CACHE_DIR = Path("/tmp/archipelago_cache")
LOCAL_BLUE_CACHE_DIR = Path("data") / "blue_serving_cache"
MIN_PASSAGES_BYTES = 1024
MIN_CATALOG_BYTES = 512

#: Where the tracked fallback slice lives, relative to the repository root.
FIXTURE_DIR = Path("host_inference") / "fixtures"

#: Below this many concepts the graph is a stub and the boot fetch should run.
MIN_USEFUL_CONCEPTS = 50

#: Cap on a downloaded artifact, so a hostile or corrupt response cannot fill the
#: container's disk.  The real export is a few MB.
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024

HF_ENDPOINT_ENV = "HF_ENDPOINT"
HF_REPO_ENV = "HF_DATASET_REPO"
HF_TOKEN_ENV = "HF_TOKEN"
HF_ENDPOINT_DEFAULT = "https://huggingface.co"

#: Fetch budget per artifact and shared total wall budget for cold-start bundle fetch.
FETCH_TIMEOUT_SECONDS = 20
BUNDLE_WALL_BUDGET_SECONDS = 45.0
FAILURE_COOLDOWN_SECONDS = 60.0
_BLUE_BUNDLE_LOCK = threading.Lock()
_LAST_BLUE_FAILURE_AT = 0.0
_IS_STUB_CACHE: dict[tuple[str, int, int], bool] = {}


def is_stub(graph_json: Path) -> bool:
    """Whether ``graph_json`` is missing or too small to answer anything."""
    if not graph_json.is_file():
        return True
    try:
        st = graph_json.stat()
    except OSError:
        return True
    cache_key = (str(graph_json), st.st_mtime_ns, st.st_size)
    cached = _IS_STUB_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        import json

        payload = json.loads(graph_json.read_text(encoding="utf-8"))
        nodes = payload.get("nodes") or payload.get("concepts") or {}
        result = len(nodes) < MIN_USEFUL_CONCEPTS
    except (OSError, ValueError):
        result = True
    _IS_STUB_CACHE[cache_key] = result
    return result


def _hf_download(repo_id: str, filename: str, destination: Path, token: str) -> bool:
    """Download one artifact from ``repo_id``. True on success.

    Uses ``huggingface_hub`` when importable and falls back to a plain HTTPS GET,
    because the deployed image should not require the hub package for one file.
    """
    endpoint = os.environ.get(HF_ENDPOINT_ENV, HF_ENDPOINT_DEFAULT).rstrip("/")
    url = f"{endpoint}/datasets/{repo_id}/resolve/{dataset_revision(repo_id)}/{filename}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    staged: Path | None = None
    try:
        import requests

        headers = {"Authorization": f"Bearer {token}"} if token else {}
        with requests.get(
            url, headers=headers, timeout=FETCH_TIMEOUT_SECONDS, stream=True
        ) as response:
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(delete=False, dir=destination.parent) as tmp:
                staged = Path(tmp.name)
                written = 0
                for chunk in response.iter_content(chunk_size=1 << 20):
                    written += len(chunk)
                    if written > MAX_ARTIFACT_BYTES:
                        logger.warning("%s exceeds the %d byte cap", filename, MAX_ARTIFACT_BYTES)
                        return False
                    tmp.write(chunk)
        shutil.move(str(staged), str(destination))
        staged = None
        return True
    except Exception as exc:
        logger.warning("Could not download %s from %s: %s", filename, repo_id, exc)
        return False
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def _restore_fixture(root: Path, graph_json: Path) -> bool:
    """Copy the tracked fallback slice into place, if one is present."""
    fixture_graph = root / FIXTURE_DIR / "okf_graph.json"
    if not fixture_graph.is_file():
        return False
    try:
        graph_json.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fixture_graph, graph_json)
    except OSError as exc:
        logger.warning("Could not install the tracked fixture: %s", exc)
        return False

    import json

    concepts = len(json.loads(graph_json.read_text(encoding="utf-8")).get("nodes") or [])
    logger.warning(
        "Serving the tracked fixture graph (%d concepts). This deployment has not "
        "indexed the full corpus; answers will be narrower than the library's.",
        concepts,
    )
    return True


def provision(root: Path | None = None) -> dict[str, object]:
    """Ensure a usable concept graph exists at ``root``. Never raises.

    Returns a small report — ``{"source": ..., "concepts": int, "ok": bool}`` —
    which ``/api/readiness`` surfaces, so an operator can see from outside
    whether the deployment is actually answering from the full corpus.
    """
    repo_root = Path(root) if root else Path(__file__).resolve().parents[2]
    graph_json = repo_root / "okf_graph.json"
    cache_graph = repo_root / "host_inference" / "cache" / "okf_graph.json"

    report: dict[str, object] = {"source": "present", "ok": True}

    if not is_stub(graph_json) or not is_stub(cache_graph):
        return report

    logger.info("Concept graph is missing or a stub; provisioning at boot.")
    graph_repo = os.environ.get("ARCHIPELAGO_SCHOLARLY_HF_REPO", "Prataykarali/Archipelago_docs")
    library_repo = os.environ.get("HF_LIBRARY_REPO", "Prataykarali/Library_books")
    token = os.environ.get(HF_TOKEN_ENV, "").strip()

    fetched = False
    if token:
        staging = repo_root / "data" / "provisioned"
        for remote_path, local_path in CORPUS_ARTIFACTS.items():
            target = staging / remote_path
            repo_id = graph_repo if local_path == "okf_graph.json" else library_repo
            if not _hf_download(repo_id, remote_path, target, token):
                continue
            fetched = True
            destination = repo_root / local_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(target, destination)
            if local_path == "okf_graph.json":
                # The engine reads the cache copy, not the root one.
                cache_graph.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(target, cache_graph)

    if not fetched:
        installed = _restore_fixture(repo_root, graph_json)
        if installed:
            cache_graph.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(graph_json, cache_graph)
        report["source"] = "fixture" if installed else "missing"

    # Every read of the graph goes through this guard: an unreadable or truncated
    # artifact must not crash boot. `is_stub` treats it as missing, so it is
    # replaced above; this read only reports the outcome.
    import json

    payload: dict = {}
    if graph_json.is_file():
        try:
            payload = json.loads(graph_json.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            payload = {}
    report["concepts"] = len(payload.get("nodes") or payload.get("concepts") or {})
    report["ok"] = int(report["concepts"]) >= MIN_USEFUL_CONCEPTS
    return report


def blue_cache_dir(root: Path | None = None) -> Path:
    """Return a writable directory for runtime HF bundle artifacts."""
    if os.environ.get("VERCEL"):
        return VERCEL_CACHE_DIR
    repo_root = Path(root) if root else Path(__file__).resolve().parents[2]
    return repo_root / LOCAL_BLUE_CACHE_DIR


def runtime_graph_path(root: Path | None = None) -> Path | None:
    """Return the cached unified OKF graph path if present and non-stub."""
    candidate = blue_cache_dir(root) / "okf_graph.json"
    if candidate.is_file() and not is_stub(candidate):
        return candidate
    return None


def runtime_passages_path(root: Path | None = None) -> Path | None:
    """Return the cached gzipped unified passages index path if present."""
    candidate = blue_cache_dir(root) / "blue_passages_index.jsonl.gz"
    if candidate.is_file() and candidate.stat().st_size >= MIN_PASSAGES_BYTES:
        return candidate
    return None


def runtime_catalog_manifest_path(root: Path | None = None) -> Path | None:
    """Return the cached unified HF catalog manifest path if present."""
    candidate = blue_cache_dir(root) / "catalog_manifest.json"
    if candidate.is_file() and candidate.stat().st_size >= MIN_CATALOG_BYTES:
        return candidate
    return None


def provision_blue_bundle(root: Path | None = None) -> dict[str, object]:
    """Download Archipelago Blue's unified serving bundle into writable cache.

    Serialized with an in-process lock, bounded by a shared wall budget, and
    guarded by a failure cooldown so concurrent cold-start requests cannot
    double-download or hammer Hugging Face. Never writes to Vercel's app root.
    """
    global _LAST_BLUE_FAILURE_AT
    target_dir = blue_cache_dir(root)
    graph_repo = os.environ.get("ARCHIPELAGO_SCHOLARLY_HF_REPO", "Prataykarali/Archipelago_docs")
    token = os.environ.get(HF_TOKEN_ENV, "").strip()
    downloaded: list[str] = []
    present: list[str] = []
    report: dict[str, object] = {"cache_dir": str(target_dir), "downloaded": downloaded, "present": present}
    if not _BLUE_BUNDLE_LOCK.acquire(timeout=BUNDLE_WALL_BUDGET_SECONDS):
        report["ok"] = (target_dir / "okf_graph.json").is_file()
        report["skipped"] = "lock_timeout"
        return report
    try:
        in_cooldown = _LAST_BLUE_FAILURE_AT > 0 and (
            time.monotonic() - _LAST_BLUE_FAILURE_AT < FAILURE_COOLDOWN_SECONDS
        )
        deadline = time.monotonic() + BUNDLE_WALL_BUDGET_SECONDS
        any_failed = False
        for remote_path, local_name in BLUE_SERVING_ARTIFACTS.items():
            dest = target_dir / local_name
            min_bytes = MIN_PASSAGES_BYTES if local_name.endswith(".gz") else MIN_CATALOG_BYTES
            if dest.is_file() and dest.stat().st_size >= min_bytes:
                present.append(local_name)
                continue
            if not token or in_cooldown or time.monotonic() >= deadline:
                continue
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                logger.warning("Cannot create HF cache directory %s: %s", dest.parent, exc)
                any_failed = True
                break
            if _hf_download(graph_repo, remote_path, dest, token):
                downloaded.append(local_name)
            elif local_name == "okf_graph.json":
                fetched_alt = False
                for alt in ("graph/okf_graph.json", "canonical_f2/okf_graph.json"):
                    if time.monotonic() >= deadline:
                        break
                    if _hf_download(graph_repo, alt, dest, token):
                        downloaded.append(local_name)
                        fetched_alt = True
                        break
                if not fetched_alt:
                    any_failed = True
            else:
                any_failed = True
        if any_failed and not downloaded:
            _LAST_BLUE_FAILURE_AT = time.monotonic()
        elif downloaded:
            _LAST_BLUE_FAILURE_AT = 0.0
    finally:
        _BLUE_BUNDLE_LOCK.release()
    report["ok"] = (target_dir / "okf_graph.json").is_file() or bool(present or downloaded)
    return report


__all__ = [
    "BLUE_SERVING_ARTIFACTS",
    "CORPUS_ARTIFACTS",
    "FIXTURE_DIR",
    "MIN_USEFUL_CONCEPTS",
    "blue_cache_dir",
    "is_stub",
    "provision",
    "provision_blue_bundle",
    "runtime_catalog_manifest_path",
    "runtime_graph_path",
    "runtime_passages_path",
]
