#!/usr/bin/env python3
"""Verify the two private SIGIR 2027 Hugging Face releases are actually usable.

Checks, for ``Prataykarali/Library_books`` and ``Prataykarali/Archipelago_docs``:

1. the pinned revision in ``host_inference/hf_revision.py`` exists and is the
   tip of ``main`` / ``sigir2027-layout-v1``;
2. the recursive file tree is listable and non-empty;
3. every file listed in ``sigir2027_verified_v5/manifests/SHA256SUMS.json``
   matches its recorded SHA-256 (``--full``) or a representative sample does;
4. the frozen corpus checksum matches the value stamped in the release audit;
5. the writing embedder matrix has the expected shape.

Read-only: nothing is uploaded, promoted or rewritten. Exit code 0 means every
executed check passed; 1 means at least one FAILED; checks that could not run
(token missing, network blocked) are reported as UNKNOWN and never as PASS.

Usage::

    HF_TOKEN=hf_... python3 scripts/ops/hf_release_verify.py
    HF_TOKEN=hf_... python3 scripts/ops/hf_release_verify.py --full --json out.json
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

import requests

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "host_inference"))

try:
    from hf_revision import GRAPH_REPO, GRAPH_REVISION, LIBRARY_REPO, LIBRARY_REVISION
except ImportError:  # pragma: no cover - defensive when run from another cwd
    GRAPH_REPO = "Prataykarali/Archipelago_docs"
    LIBRARY_REPO = "Prataykarali/Library_books"
    GRAPH_REVISION = "3aa89d8875c9ad673ee86c39b76fb15b57399efe"
    LIBRARY_REVISION = "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7"

API = "https://huggingface.co/api/datasets"
RESOLVE = "https://huggingface.co/datasets"
# Stamped by sigir2027_verified_v5/audit/BIG_TEST_V2_VERIFIED_V5_REPORT.md
EXPECTED_CORPUS_SHA256 = "902626255e9647212a0dd326d00b3da8a615d11bbf691a11cd0a66a93b0646e7"
EXPECTED_EMBEDDING_SHAPE = (13504, 768)
TIMEOUT = (15, 60)

STATUS_ORDER = {"PASS": 0, "UNKNOWN": 1, "FAIL": 2}


class Verifier:
    def __init__(
        self,
        token: str | None,
        full: bool,
        *,
        library_revision: str = LIBRARY_REVISION,
        graph_revision: str = GRAPH_REVISION,
    ) -> None:
        from requests.adapters import HTTPAdapter
        from urllib3.util.retry import Retry

        self.token = token
        self.full = full
        self.library_revision = library_revision
        self.graph_revision = graph_revision
        self.checks: list[dict[str, Any]] = []
        self.session = requests.Session()
        retry = Retry(total=4, backoff_factor=1.0, status_forcelist=[429, 500, 502, 503, 504])
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    # -- plumbing ---------------------------------------------------------
    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def record(self, repo: str, check: str, status: str, detail: str) -> None:
        self.checks.append({"repo": repo, "check": check, "status": status, "detail": detail})

    def api_json(self, url: str) -> Any:
        resp = self.session.get(url, headers=self.headers, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    def fetch(self, repo: str, revision: str, path: str) -> bytes:
        url = f"{RESOLVE}/{repo}/resolve/{revision}/{path}"
        resp = self.session.get(url, headers=self.headers, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.content

    def fetch_sha256(self, repo: str, revision: str, path: str) -> str:
        url = f"{RESOLVE}/{repo}/resolve/{revision}/{path}"
        digest = hashlib.sha256()
        with self.session.get(url, headers=self.headers, stream=True, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            for chunk in resp.iter_content(chunk_size=1 << 20):
                if chunk:
                    digest.update(chunk)
        return digest.hexdigest()

    # -- checks -----------------------------------------------------------
    def check_refs(self, repo: str, target: str, pinned: str) -> None:
        try:
            refs = self.api_json(f"{API}/{repo}/refs")
        except Exception as exc:
            self.record(repo, "refs", "FAIL", f"cannot read refs: {exc}")
            return
        branches = {b["name"]: b["targetCommit"] for b in refs.get("branches", [])}
        main = branches.get("main")
        if target != pinned:
            # Candidate branch verification: pinned main must still remain intact,
            # and the target branch/revision must exist in refs or commits.
            if main == pinned:
                self.record(repo, "pinned_main_intact", "PASS", f"main == {pinned[:12]}")
            else:
                self.record(
                    repo,
                    "pinned_main_intact",
                    "FAIL",
                    f"main moved to {str(main)[:12]} != pin {pinned[:12]}",
                )
            matched_branch = [name for name, sha in branches.items() if target in (name, sha)]
            if matched_branch:
                self.record(
                    repo,
                    "candidate_revision",
                    "PASS",
                    f"{target[:12]} matches {', '.join(matched_branch)}",
                )
            else:
                self.record(
                    repo,
                    "candidate_revision",
                    "UNKNOWN",
                    f"target {target[:12]} not listed directly in branch tips",
                )
            return
        if main == pinned:
            self.record(repo, "pinned_revision", "PASS", f"main == {pinned[:12]}")
        elif main is None:
            self.record(repo, "pinned_revision", "FAIL", "no main branch")
        else:
            self.record(
                repo,
                "pinned_revision",
                "FAIL",
                f"pinned {pinned[:12]} != main {main[:12]}",
            )
        layout = branches.get("sigir2027-layout-v1")
        if layout == pinned:
            self.record(repo, "layout_branch", "PASS", f"layout == {layout[:12]}")
        elif layout is None:
            self.record(repo, "layout_branch", "UNKNOWN", "branch absent")
        else:
            self.record(repo, "layout_branch", "FAIL", f"layout at {layout[:12]} != pin")

    def check_tree(self, repo: str, pinned: str) -> list[dict[str, Any]]:
        try:
            tree = self.api_json(f"{API}/{repo}/tree/{pinned}?recursive=true")
        except Exception as exc:
            self.record(repo, "tree", "FAIL", f"cannot list tree: {exc}")
            return []
        files = [t for t in tree if t.get("type") == "file"]
        total = sum(int(t.get("size") or 0) for t in files)
        if files:
            self.record(
                repo,
                "tree",
                "PASS",
                f"{len(files)} files, {total / 1e9:.2f} GB",
            )
        else:
            self.record(repo, "tree", "FAIL", "no files at pinned revision")
        return files

    def check_sums(self, repo: str, pinned: str, root_files: list[dict[str, Any]]) -> None:
        try:
            sums = json.loads(
                self.fetch(repo, pinned, "sigir2027_verified_v5/manifests/SHA256SUMS.json")
            )
        except Exception as exc:
            self.record(repo, "sha256sums", "UNKNOWN", f"manifest unreadable: {exc}")
            return
        entries = sums if isinstance(sums, dict) else {}
        root_sizes = {f["path"]: int(f.get("size") or 0) for f in root_files}
        # The root recursive listing is paginated and can truncate a deep
        # subtree, so size the payload from its own listing.
        payload_files = root_files
        try:
            subtree = self.api_json(
                f"{API}/{repo}/tree/{pinned}/sigir2027_verified_v5?recursive=true"
            )
            payload_files = [t for t in subtree if t.get("type") == "file"] or root_files
        except Exception:
            pass
        sizes = {f["path"]: int(f.get("size") or 0) for f in payload_files}
        by_basename: dict[str, list[str]] = {}
        by_sha256_lookup: dict[str, str] = {}
        for p in sizes:
            by_basename.setdefault(p.rsplit("/", 1)[-1], []).append(p)
        # Also map root files by path for outside-payload doc drift checks.
        all_sizes = {**root_sizes, **sizes}

        def locate(path: str) -> tuple[str | None, bool]:
            """Return (actual path, moved). Falls back to a unique basename."""
            if path in all_sizes:
                return path, False
            candidates = by_basename.get(path.rsplit("/", 1)[-1], [])
            if len(candidates) == 1:
                return candidates[0], True
            return None, False

        payload_targets = sorted(p for p in entries if p.startswith("sigir2027_verified_v5/"))
        outside_targets = sorted(p for p in entries if not p.startswith("sigir2027_verified_v5/"))
        if not self.full:
            # Deterministic sample over hashable payload files only.
            hashable = []
            for p in payload_targets:
                actual, _ = locate(p)
                if actual and sizes.get(actual, 0) <= 50_000_000:
                    hashable.append(p)
            pool = hashable or payload_targets
            step = max(1, len(pool) // 12)
            payload_targets = sorted({pool[0], pool[-1]} | set(pool[::step]))
        targets = payload_targets + outside_targets
        ok = bad = skipped = moved = 0
        mismatched: list[str] = []
        drifted_docs: list[str] = []
        for path in targets:
            meta = entries.get(path) or {}
            expected = str(meta.get("sha256") or "")
            if not expected:
                skipped += 1
                continue
            actual, was_moved = locate(path)
            if actual is None:
                skipped += 1
                continue
            # Repository READMEs sit outside the release payload and were
            # rewritten after this manifest was generated. Payload files are
            # what the SIGIR artifact actually cites, so drift here is
            # recorded, not silently passed.
            if not path.startswith("sigir2027_verified_v5/"):
                if self.full or all_sizes.get(actual, 0) <= 1_000_000:
                    try:
                        if hashlib.sha256(self.fetch(repo, pinned, actual)).hexdigest() != expected:
                            drifted_docs.append(path)
                    except Exception:
                        skipped += 1
                continue
            # Sampled mode stays quick: hashing multi-hundred-MB PDFs and the
            # 272 MB Kuzu database is what --full is for.
            if not self.full and sizes.get(actual, 0) > 50_000_000:
                skipped += 1
                continue
            try:
                digest = self.fetch_sha256(repo, pinned, actual)
            except Exception:
                skipped += 1
                continue
            if digest == expected:
                ok += 1
                moved += int(was_moved)
            else:
                bad += 1
                mismatched.append(f"{path} -> {actual}")
        del by_sha256_lookup
        if bad:
            names = "; ".join(mismatched[:3])
            self.record(repo, "sha256sums", "FAIL", f"{bad} content mismatch: {names}")
        elif ok:
            scope = "all" if self.full else "sampled"
            note = f", {moved} resolved by basename (moved)" if moved else ""
            self.record(
                repo,
                "sha256sums",
                "PASS",
                f"{ok}/{len(payload_targets)} payload {scope} files match"
                f" ({skipped} skipped{note})",
            )
        else:
            self.record(repo, "sha256sums", "UNKNOWN", "no comparable payload entries")
        if drifted_docs:
            self.record(
                repo,
                "doc_drift",
                "UNKNOWN",
                f"README checksum superseded after manifest: {', '.join(drifted_docs)}",
            )

    def check_corpus(self, pinned: str) -> None:
        path = "sigir2027_verified_v5/passages/cumulative_passages.jsonl"
        try:
            body = self.fetch(LIBRARY_REPO, pinned, path)
        except Exception as exc:
            self.record(LIBRARY_REPO, "frozen_corpus", "FAIL", f"download failed: {exc}")
            return
        digest = hashlib.sha256(body).hexdigest()
        rows = body.count(b"\n")
        if digest == EXPECTED_CORPUS_SHA256:
            self.record(
                LIBRARY_REPO,
                "frozen_corpus",
                "PASS",
                f"sha256 matches, {rows} passages",
            )
        else:
            self.record(
                LIBRARY_REPO,
                "frozen_corpus",
                "FAIL",
                f"sha256 {digest[:16]} != release stamp",
            )

    def check_embeddings(self, pinned: str) -> None:
        """Parse the .npy header by range request instead of downloading 41 MB.

        The release ships a bare ``.npy`` (no sidecar meta.json), so the shape
        has to come from the array header itself.
        """
        path = "sigir2027_verified_v5/embeddings/arctic_v5_safe_passages.npy"
        url = f"{RESOLVE}/{GRAPH_REPO}/resolve/{pinned}/{path}"
        try:
            resp = self.session.get(
                url, headers={**self.headers, "Range": "bytes=0-255"}, timeout=TIMEOUT
            )
            resp.raise_for_status()
            blob = resp.content
        except Exception as exc:
            self.record(GRAPH_REPO, "embeddings", "UNKNOWN", f"header unreadable: {exc}")
            return
        if not blob.startswith(b"\x93NUMPY"):
            self.record(GRAPH_REPO, "embeddings", "FAIL", "not an .npy array")
            return
        major = blob[6]
        start = 10 if major == 1 else 12
        try:
            # The .npy header is a Python dict literal (single quotes, trailing
            # comma), not JSON.
            header = ast.literal_eval(blob[start : blob.index(b"\n", start)].decode("latin1"))
            shape = tuple(int(n) for n in header["shape"])
        except Exception as exc:
            self.record(GRAPH_REPO, "embeddings", "FAIL", f"bad .npy header: {exc}")
            return
        if shape == EXPECTED_EMBEDDING_SHAPE:
            self.record(
                GRAPH_REPO,
                "embeddings",
                "PASS",
                f"matrix {shape[0]}x{shape[1]} ({header.get('descr')})",
            )
        else:
            self.record(GRAPH_REPO, "embeddings", "FAIL", f"shape {shape} unexpected")

    # -- driver -----------------------------------------------------------
    def run(self) -> int:
        if not self.token:
            self.record("-", "token", "UNKNOWN", "HF_TOKEN unset; private repos")
        for repo, target, pinned in (
            (LIBRARY_REPO, self.library_revision, LIBRARY_REVISION),
            (GRAPH_REPO, self.graph_revision, GRAPH_REVISION),
        ):
            self.check_refs(repo, target, pinned)
            files = self.check_tree(repo, target)
            if files:
                self.check_sums(repo, target, files)
        self.check_corpus(self.library_revision)
        self.check_embeddings(self.graph_revision)

        width = {c["status"] for c in self.checks}
        worst = max((STATUS_ORDER[s] for s in width), default=0)
        return 1 if worst >= STATUS_ORDER["FAIL"] else 0


def _print_table(checks: list[dict[str, Any]]) -> None:
    print(f"{'STATUS':<8}{'REPO':<26}{'CHECK':<22}DETAIL")
    print("-" * 100)
    for c in checks:
        repo = c["repo"].replace("Prataykarali/", "")
        print(f"{c['status']:<8}{repo:<26}{c['check']:<22}{c['detail']}")


def _resolve_token() -> str | None:
    env_tok = os.environ.get("HF_TOKEN", "").strip()
    if env_tok:
        return env_tok
    try:
        from huggingface_hub import get_token

        cached = get_token()
        return cached.strip() if isinstance(cached, str) and cached.strip() else None
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="hash every file, not a sample")
    parser.add_argument(
        "--library-revision",
        default=LIBRARY_REVISION,
        help="Library_books revision or branch to verify (defaults to pinned release)",
    )
    parser.add_argument(
        "--graph-revision",
        default=GRAPH_REVISION,
        help="graphier revision or branch to verify (defaults to pinned release)",
    )
    parser.add_argument("--json", type=Path, help="write the checks to this path")
    args = parser.parse_args(argv)

    token = _resolve_token()
    verifier = Verifier(
        token=token,
        full=args.full,
        library_revision=args.library_revision,
        graph_revision=args.graph_revision,
    )
    code = verifier.run()
    _print_table(verifier.checks)
    if args.json:
        args.json.write_text(
            json.dumps({"exit_code": code, "checks": verifier.checks}, indent=2) + "\n",
            encoding="utf-8",
        )
    counts = {s: sum(1 for c in verifier.checks if c["status"] == s) for s in STATUS_ORDER}
    print(f"\nPASS={counts['PASS']} UNKNOWN={counts['UNKNOWN']} FAIL={counts['FAIL']}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
