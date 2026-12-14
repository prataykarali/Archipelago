"""Hugging Face Link Resolver using huggingface_hub with File Verification & Caching."""

from __future__ import annotations

import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse as _urlparse

from .hf_enumerate import enumerate_hf_resources as _enumerate_hf_resources

try:
    from huggingface_hub import HfApi, hf_hub_url

    try:
        from huggingface_hub import parse_hf_uri
    except ImportError:
        parse_hf_uri = None
    _HAS_HF_HUB = True
except ImportError:
    HfApi = None
    hf_hub_url = None
    parse_hf_uri = None
    _HAS_HF_HUB = False

logger = logging.getLogger("archipelago.resolver.huggingface")

DEFAULT_HF_REPO = os.environ.get("HF_LIBRARY_REPO", "Prataykarali/Library_books")
DEFAULT_REPO_TYPE = "dataset"
# Pinned to the verified SIGIR 2027 release commit (main == sigir2027-layout-v1).
# Resolving "main" made links mutable and pointed them at the pre-layout tree.
LIBRARY_REVISION = os.environ.get("HF_LIBRARY_REVISION", "0bd19a9b115ddf76cb9d0a918243e5bf3a2603c7")
DEFAULT_REVISION = LIBRARY_REVISION
DOCUMENTS_ROOT = "sigir2027_verified_v5/documents"

# Memory cache for repository file listings: repo_key -> (set_of_filenames, timestamp)
_REPO_FILES_CACHE: dict[str, tuple[set[str], float]] = {}
_CACHE_TTL_SEC = 3600.0  # 1 hour
_BUNDLED_MANIFEST = (
    Path(__file__).resolve().parents[2] / "data" / "catalogs" / "hf_dataset_manifest.json"
)

# Canonical alias mapping for common book IDs to their exact repo file path
HF_CANONICAL_PATHS: dict[str, str] = {
    "deisenroth_math_for_ml.pdf": f"{DOCUMENTS_ROOT}/books/Deisenroth_Math_For_ML.pdf",
    "deisenroth_math_for_ml": f"{DOCUMENTS_ROOT}/books/Deisenroth_Math_For_ML.pdf",
    "book_math_for_machine_learning_2020": f"{DOCUMENTS_ROOT}/books/Deisenroth_Math_For_ML.pdf",
    "math_for_ml": f"{DOCUMENTS_ROOT}/books/Deisenroth_Math_For_ML.pdf",
    "attention_is_all_you_need": f"{DOCUMENTS_ROOT}/papers/Vaswani2017_Attention_Is_All_You_Need.pdf",
    "vaswani2017_attention_is_all_you_need.pdf": f"{DOCUMENTS_ROOT}/papers/Vaswani2017_Attention_Is_All_You_Need.pdf",
    "paper_attention_is_all_you_need_2017": f"{DOCUMENTS_ROOT}/papers/Vaswani2017_Attention_Is_All_You_Need.pdf",
    "bert_paper": f"{DOCUMENTS_ROOT}/papers/Devlin2018_BERT.pdf",
    "devlin2018_bert.pdf": f"{DOCUMENTS_ROOT}/papers/Devlin2018_BERT.pdf",
    "hu2021_lora.pdf": f"{DOCUMENTS_ROOT}/papers/Hu2021_LoRA.pdf",
    "lora_paper": f"{DOCUMENTS_ROOT}/papers/Hu2021_LoRA.pdf",
    "dettmers2023_qlora.pdf": f"{DOCUMENTS_ROOT}/papers/Dettmers2023_QLoRA.pdf",
    "lewis2020_rag.pdf": f"{DOCUMENTS_ROOT}/papers/Lewis2020_RAG.pdf",
    "rag_paper": f"{DOCUMENTS_ROOT}/papers/Lewis2020_RAG.pdf",
    "edge2024_graphrag.pdf": f"{DOCUMENTS_ROOT}/papers/Edge2024_GraphRAG.pdf",
    "graphrag_ms": f"{DOCUMENTS_ROOT}/papers/Edge2024_GraphRAG.pdf",
    "goodfellow2014_gan.pdf": f"{DOCUMENTS_ROOT}/papers/Goodfellow2014_GAN.pdf",
    "deep_learning_goodfellow": f"{DOCUMENTS_ROOT}/papers/Goodfellow2014_GAN.pdf",
    "book_deep_learning_goodfellow_2016": f"{DOCUMENTS_ROOT}/papers/Goodfellow2014_GAN.pdf",
    "book_deep_learning_goodfellow_2016.pdf": f"{DOCUMENTS_ROOT}/papers/Goodfellow2014_GAN.pdf",
    "kwon2023_vllm.pdf": f"{DOCUMENTS_ROOT}/papers/Kwon2023_vLLM.pdf",
    "brown2020_gpt3.pdf": f"{DOCUMENTS_ROOT}/papers/Brown2020_GPT3.pdf",
    "bahdanau2014_attention.pdf": f"{DOCUMENTS_ROOT}/papers/Bahdanau2014_Attention.pdf",
    "hochreiter1997_lstm.pdf": f"{DOCUMENTS_ROOT}/papers/Hochreiter1997_LSTM.pdf",
}


def _get_hf_token(provided_token: str | None = None) -> str | None:
    if provided_token:
        return provided_token
    token = os.environ.get("HF_TOKEN")
    if token:
        return token
    # Check .env file in repo root
    from pathlib import Path

    for parent in [Path.cwd(), Path(__file__).resolve().parents[2]]:
        env_file = parent / ".env"
        if env_file.is_file():
            try:
                with open(env_file, encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line.startswith("HF_TOKEN="):
                            t = line.split("=", 1)[1].strip().strip('"').strip("'")
                            if t:
                                return t
            except Exception:
                pass
    return None


def _bundled_repo_files(repo_id: str) -> set[str]:
    """Return the last known dataset inventory when Hub access is unavailable."""
    if repo_id != DEFAULT_HF_REPO or not _BUNDLED_MANIFEST.is_file():
        return set()
    try:
        payload = json.loads(_BUNDLED_MANIFEST.read_text(encoding="utf-8"))
        return {str(path) for path in payload.get("files", []) if str(path)}
    except (OSError, ValueError) as exc:
        logger.warning("Unable to read bundled HF dataset manifest: %s", exc)
        return set()


def get_hf_repo_files(
    repo_id: str = DEFAULT_HF_REPO,
    repo_type: str = "dataset",
    hf_token: str | None = None,
    force_refresh: bool = False,
) -> set[str]:
    """Retrieve and cache the full set of files present in the HF repository."""
    now = datetime.datetime.now(datetime.UTC).timestamp()
    cache_key = f"{repo_type}:{repo_id}"

    if not force_refresh and cache_key in _REPO_FILES_CACHE:
        cached_set, cached_time = _REPO_FILES_CACHE[cache_key]
        if now - cached_time < _CACHE_TTL_SEC:
            return cached_set

    # The bundled manifest is a last-known-good snapshot of the private
    # dataset.  It makes reader links and the showcase available at startup
    # without blocking the UI on a Hub round trip.  Operators can opt into a
    # live refresh for newly ingested files.
    bundled_files = _bundled_repo_files(repo_id)
    if bundled_files and not force_refresh and os.environ.get("ARCHIPELAGO_HF_REFRESH") != "1":
        _REPO_FILES_CACHE[cache_key] = (bundled_files, now)
        return bundled_files

    token = _get_hf_token(hf_token)

    if _HAS_HF_HUB:
        try:
            api = HfApi(token=token)
            file_list = api.list_repo_files(repo_id=repo_id, repo_type=repo_type)
            file_set = set(file_list)
            _REPO_FILES_CACHE[cache_key] = (file_set, now)
            return file_set
        except Exception as exc:
            logger.warning("Failed to list files via HfApi for %s: %s", repo_id, exc)

    # Fallback to direct HTTP request via requests
    try:
        import requests

        headers = {"Authorization": f"Bearer {token}"} if token else {}
        tree_url = f"https://huggingface.co/api/{repo_type}s/{repo_id}/tree/main?recursive=true"
        resp = requests.get(tree_url, headers=headers, timeout=10)
        if resp.status_code == 200:
            items = resp.json()
            file_set = {x["path"] for x in items if "path" in x}
            _REPO_FILES_CACHE[cache_key] = (file_set, now)
            return file_set
    except Exception as exc:
        logger.debug("Failed to list files via HTTP for %s: %s", repo_id, exc)

    if cache_key in _REPO_FILES_CACHE:
        return _REPO_FILES_CACHE[cache_key][0]
    bundled_files = _bundled_repo_files(repo_id)
    if bundled_files:
        _REPO_FILES_CACHE[cache_key] = (bundled_files, now)
    return bundled_files


def verify_hf_repo_file(
    repo_id: str = DEFAULT_HF_REPO,
    filename: str = "README.md",
    repo_type: str = "dataset",
    hf_token: str | None = None,
) -> bool:
    files = get_hf_repo_files(repo_id=repo_id, repo_type=repo_type, hf_token=hf_token)

    clean_name = filename.lstrip("/")
    lower_name = clean_name.lower()
    base_lower = clean_name.split("/")[-1].lower()

    if files:
        if clean_name in files:
            return True
        for f in files:
            f_lower = f.lower()
            if f_lower in (lower_name, base_lower) or f_lower.endswith("/" + base_lower):
                return True
        return False

    # Offline fallback: check known manifest and local storage
    if base_lower in HF_CANONICAL_PATHS or lower_name in HF_CANONICAL_PATHS:
        return True

    # Check local files under pdfs/ or cache using basename + containment guards
    from pathlib import Path

    if ".." in clean_name or "\x00" in clean_name:
        return False
    base_dir = Path(__file__).resolve().parents[2]
    pdfs_root = (base_dir / "pdfs").resolve()
    safe_base = Path(clean_name).name
    if not safe_base or safe_base in {".", ".."}:
        return False
    candidate = (pdfs_root / safe_base).resolve()
    if candidate.is_relative_to(pdfs_root) and candidate.is_file():
        return True
    if pdfs_root.is_dir():
        for p in pdfs_root.glob(f"**/{base_lower}"):
            if p.resolve().is_relative_to(pdfs_root) and p.is_file():
                return True

    cache_root = (Path.home() / ".cache" / "archipelago" / "library_books").resolve()
    cache_candidate = (cache_root / safe_base).resolve()
    return bool(cache_candidate.is_relative_to(cache_root) and cache_candidate.is_file())


def enumerate_hf_resources(
    repo_id: str = DEFAULT_HF_REPO,
    repo_type: str = "dataset",
    revision: str | None = None,
    hf_token: str | None = None,
) -> list[dict[str, Any]]:
    """Enumerate PDF resources through the current repository file provider."""
    return _enumerate_hf_resources(
        repo_id, repo_type, revision or DEFAULT_REVISION, hf_token, get_hf_repo_files
    )


def resolve_huggingface_url(
    input_str: str,
    filename: str | None = None,
    repo_id: str | None = None,
    repo_type: str = "dataset",
    revision: str | None = None,
    hf_token: str | None = None,
    verify_existence: bool = True,
) -> dict[str, Any]:
    """Resolve a Hugging Face resource URL or URI to canonical blob (browser) and resolve (download) URLs."""
    target_repo = repo_id or DEFAULT_HF_REPO
    target_revision = revision or DEFAULT_REVISION
    token = _get_hf_token(hf_token)
    now_iso = datetime.datetime.now(datetime.UTC).isoformat()

    clean_input_lower = (filename or input_str).lower().strip()
    if clean_input_lower in HF_CANONICAL_PATHS:
        target_file = HF_CANONICAL_PATHS[clean_input_lower]
    else:
        if input_str.startswith("hf://"):
            rem = input_str[5:]
            p_type = repo_type
            if rem.startswith("datasets/"):
                p_type = "dataset"
                rem = rem[len("datasets/") :]
            elif rem.startswith("models/"):
                p_type = "model"
                rem = rem[len("models/") :]
            elif rem.startswith("spaces/"):
                p_type = "space"
                rem = rem[len("spaces/") :]

            parts = rem.split("/", 2)
            if len(parts) >= 2:
                p_repo = f"{parts[0]}/{parts[1]}"
                rel_path = parts[2] if len(parts) > 2 else ""
            else:
                p_repo = target_repo
                rel_path = rem

            p_rev = target_revision
            if "@" in p_repo:
                p_repo, p_rev = p_repo.split("@", 1)

            if (
                not rel_path
                or ".." in rel_path.split("/")
                or ".." in p_repo
                or ".." in p_rev
                or any(ch in p_rev for ch in ("?", "#", " ", "\t", "\n"))
            ):
                return {
                    "working": False,
                    "status": "invalid",
                    "url": None,
                    "source": "huggingface",
                    "error": "Invalid hf:// URI path or revision.",
                }

            blob_url = f"https://huggingface.co/{p_type}s/{p_repo}/blob/{p_rev}/{rel_path}"
            raw_resolve_url = (
                f"https://huggingface.co/{p_type}s/{p_repo}/resolve/{p_rev}/{rel_path}"
            )

            exists = True
            if verify_existence:
                exists = verify_hf_repo_file(
                    repo_id=p_repo, filename=rel_path, repo_type=p_type, hf_token=token
                )

            return {
                "working": exists,
                "status": "resolved" if exists else "missing",
                "url": blob_url,
                "blob_url": blob_url,
                "resolve_url": raw_resolve_url,
                "canonical_url": blob_url,
                "source": "huggingface",
                "repo_id": p_repo,
                "repo_type": p_type,
                "revision": p_rev,
                "filename": rel_path,
                "target_blank": True,
                "last_verified": now_iso,
                "error": None if exists else f"File not found in HF repo {p_repo}: {rel_path}",
            }

        parsed_hf = (
            _urlparse(input_str.strip()) if input_str.startswith(("http://", "https://")) else None
        )
        if (
            parsed_hf
            and parsed_hf.scheme == "https"
            and parsed_hf.hostname
            in {
                "huggingface.co",
                "www.huggingface.co",
            }
        ):
            clean_input = input_str.strip()
            blob_url = clean_input.replace("/resolve/", "/blob/")
            raw_resolve_url = clean_input.replace("/blob/", "/resolve/")
            extracted_filename = filename or clean_input.split("/")[-1]

            return {
                "working": True,
                "status": "resolved",
                "url": blob_url,
                "blob_url": blob_url,
                "resolve_url": raw_resolve_url,
                "canonical_url": blob_url,
                "source": "huggingface",
                "repo_id": target_repo,
                "repo_type": repo_type,
                "revision": target_revision,
                "filename": extracted_filename,
                "target_blank": True,
                "last_verified": now_iso,
            }

        target_file = filename or (
            input_str if not input_str.startswith("http") else input_str.split("/")[-1]
        )

    if "/" not in target_file:
        tf_lower = target_file.lower()
        if "paper" in tf_lower or any(
            p in tf_lower
            for p in [
                "lstm",
                "bert",
                "gpt",
                "rag",
                "lora",
                "attention",
                "vllm",
                "gan",
                "dpo",
                "moe",
            ]
        ):
            target_file = f"{DOCUMENTS_ROOT}/papers/{target_file}"
        else:
            target_file = f"{DOCUMENTS_ROOT}/books/{target_file}"

    exists = True
    if verify_existence:
        exists = verify_hf_repo_file(
            repo_id=target_repo, filename=target_file, repo_type=repo_type, hf_token=token
        )

    if _HAS_HF_HUB:
        try:
            raw_resolve_url = hf_hub_url(
                repo_id=target_repo,
                filename=target_file,
                repo_type=repo_type,
                revision=target_revision,
            )
            blob_url = raw_resolve_url.replace("/resolve/", "/blob/")
            return {
                "working": exists,
                "status": "resolved" if exists else "missing",
                "url": blob_url,
                "blob_url": blob_url,
                "resolve_url": raw_resolve_url,
                "canonical_url": blob_url,
                "reader_url": f"/read/{target_file}",
                "source": "huggingface",
                "repo_id": target_repo,
                "repo_type": repo_type,
                "revision": target_revision,
                "filename": target_file,
                "target_blank": True,
                "last_verified": now_iso,
                "error": None
                if exists
                else f"File not found in HF repo {target_repo}: {target_file}",
            }
        except Exception as exc:
            logger.warning("hf_hub_url failed for %s/%s: %s", target_repo, target_file, exc)

    raw_resolve_url = (
        f"https://huggingface.co/{repo_type}s/{target_repo}/resolve/{target_revision}/{target_file}"
    )
    blob_url = (
        f"https://huggingface.co/{repo_type}s/{target_repo}/blob/{target_revision}/{target_file}"
    )
    return {
        "working": exists,
        "status": "resolved" if exists else "missing",
        "url": blob_url,
        "blob_url": blob_url,
        "resolve_url": raw_resolve_url,
        "canonical_url": blob_url,
        "reader_url": f"/read/{target_file}",
        "source": "huggingface",
        "repo_id": target_repo,
        "repo_type": repo_type,
        "revision": target_revision,
        "filename": target_file,
        "target_blank": True,
        "last_verified": now_iso,
        "error": None if exists else f"File not found in HF repo {target_repo}: {target_file}",
    }
