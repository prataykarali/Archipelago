"""Closed-world library registry (§3, §4, §5) — one authority for what may be displayed.

Authoritative source: the `Prataykarali/Library_books` dataset at the pinned revision.

Two kinds of record are accepted, and only these two:

1. ``pdf``    – an open-access PDF path that exists in the dataset tree.
2. ``pearson`` – a Pearson catalogue entry whose ISBN is present in a *dataset* record
   (``catalogs/pearson_bookshelf.json`` inside the same dataset) AND whose edition
   identity (id or slug) matches that record. This is the OD-2 "Option C" rule: a
   catalogue entry is eligible only when an ISBN-matched dataset record exists.

Anything else is excluded with a machine-readable reason so the exclusion is auditable
rather than silent.

Nothing here prints or returns a credential. The Hugging Face token is used only as a
Bearer header by the shared request helper.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import json
import os
import re

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_PATH = REPO_ROOT / "host_inference/cache/dataset_inventory.json"
LOCAL_SHELF = REPO_ROOT / "data/catalogs/pearson_bookshelf.json"
LOCAL_HF_FILES = REPO_ROOT / "host_inference/fixtures/hf_files.json"

LIBRARY_REPO = "Prataykarali/Library_books"
SHELF_PATH = "catalogs/pearson_bookshelf.json"
HF_TREE_URL = "https://huggingface.co/api/datasets/{repo}/tree/{rev}?recursive=true"
HF_RESOLVE_URL = "https://huggingface.co/datasets/{repo}/resolve/{rev}/{path}"
REQUEST_TIMEOUT_SECONDS = 60

ISBN_LENGTHS = frozenset({10, 13})
_NON_ISBN = re.compile(r"[^0-9Xx]")


def normalize_isbn(raw: object) -> str:
    """Normalise an ISBN to a bare 10/13 character form, or "" when it is not one.

    Hyphens, spaces and a leading ``ISBN``/``ISBN-13:`` prefix are removed; a lowercase
    check digit ``x`` becomes ``X``. Anything that is not 10 or 13 characters long after
    normalisation is rejected rather than guessed at.
    """
    text = re.sub(r"(?i)^\s*isbn(?:-1[03])?\s*:?", "", str(raw or ""))
    digits = _NON_ISBN.sub("", text)
    if digits.endswith("x"):
        digits = digits[:-1] + "X"
    return digits if len(digits) in ISBN_LENGTHS else ""


def _basename(value: object) -> str:
    return str(value or "").rsplit("/", 1)[-1].strip().lower()


@dataclass(frozen=True)
class DatasetInventory:
    """What the dataset actually contains, as two lookup sets."""

    revision: str
    source: str
    pdf_basenames: frozenset[str] = field(default_factory=frozenset)
    pearson_by_isbn: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def loaded(self) -> bool:
        return bool(self.pdf_basenames or self.pearson_by_isbn)


_CACHE: DatasetInventory | None = None


def _token() -> str:
    return os.environ.get("HF_TOKEN", "").strip()


def _fetch_dataset(token: str, revision: str) -> tuple[list[str], dict[str, dict[str, str]]]:
    """Return (pdf paths, pearson records keyed by ISBN) from the dataset."""
    import requests

    headers = {"Authorization": f"Bearer {token}"} if token else {}
    tree = requests.get(
        HF_TREE_URL.format(repo=LIBRARY_REPO, rev=revision),
        headers=headers,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    tree.raise_for_status()
    pdf_paths = [
        str(row.get("path") or "")
        for row in tree.json()
        if row.get("type") == "file"
        and str(row.get("path") or "").lower().endswith(".pdf")
    ]

    shelf = requests.get(
        HF_RESOLVE_URL.format(repo=LIBRARY_REPO, rev=revision, path=SHELF_PATH),
        headers=headers,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    shelf.raise_for_status()
    return pdf_paths, _pearson_index(shelf.json())


def _pearson_index(payload: object) -> dict[str, dict[str, str]]:
    """Map normalised ISBN -> {id, slug} for every catalogue record."""
    if not isinstance(payload, dict):
        return {}
    index: dict[str, dict[str, str]] = {}
    for book in payload.get("books") or []:
        if not isinstance(book, dict):
            continue
        isbn = normalize_isbn(book.get("isbn"))
        if not isbn:
            continue
        index[isbn] = {
            "id": str(book.get("id") or ""),
            "slug": str(book.get("slug") or ""),
            "title": str(book.get("title") or ""),
        }
    return index


def _local_inventory(revision: str) -> DatasetInventory:
    """Offline fallback: the vendored HF file list plus the local catalogue shelf.

    Clearly labelled ``local-fallback`` so callers and audits can tell that the
    dataset itself was not contacted.
    """
    basenames: frozenset[str] = frozenset()
    if LOCAL_HF_FILES.exists():
        payload = json.loads(LOCAL_HF_FILES.read_text())
        paths = payload.get("pdfs") if isinstance(payload, dict) else payload
        if isinstance(paths, list):
            basenames = frozenset(_basename(p) for p in paths if _basename(p))
    isbn_index: dict[str, dict[str, str]] = {}
    if LOCAL_SHELF.exists():
        isbn_index = _pearson_index(json.loads(LOCAL_SHELF.read_text()))
    return DatasetInventory(
        revision=revision,
        source="local-fallback",
        pdf_basenames=basenames,
        pearson_by_isbn=isbn_index,
    )


def _cached(revision: str) -> DatasetInventory | None:
    if not CACHE_PATH.exists():
        return None
    try:
        payload = json.loads(CACHE_PATH.read_text())
    except (json.JSONDecodeError, OSError):
        return None
    if payload.get("revision") != revision:
        return None
    return DatasetInventory(
        revision=revision,
        source=str(payload.get("source") or "cache"),
        pdf_basenames=frozenset(payload.get("pdf_basenames") or []),
        pearson_by_isbn={
            str(k): {str(kk): str(vv) for kk, vv in (v or {}).items()}
            for k, v in (payload.get("pearson_by_isbn") or {}).items()
        },
    )


def _write_cache(inventory: DatasetInventory) -> None:
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(
            json.dumps(
                {
                    "revision": inventory.revision,
                    "source": inventory.source,
                    "pdf_basenames": sorted(inventory.pdf_basenames),
                    "pearson_by_isbn": inventory.pearson_by_isbn,
                },
                indent=2,
            )
            + "\n"
        )
    except OSError:
        return


def load_dataset_inventory(revision: str | None = None, *, refresh: bool = False) -> DatasetInventory:
    """Load the authoritative dataset inventory (memory -> disk cache -> HF -> local)."""
    global _CACHE
    if revision is None:
        from hf_revision import LIBRARY_REVISION

        revision = LIBRARY_REVISION
    if _CACHE is not None and _CACHE.revision == revision and not refresh:
        return _CACHE
    if not refresh:
        cached = _cached(revision)
        if cached is not None and cached.loaded:
            _CACHE = cached
            return cached

    token = _token()
    if token:
        try:
            pdf_paths, shelf = _fetch_dataset(token, revision)
            inventory = DatasetInventory(
                revision=revision,
                source="huggingface",
                pdf_basenames=frozenset(_basename(p) for p in pdf_paths if _basename(p)),
                pearson_by_isbn=shelf,
            )
            _write_cache(inventory)
            _CACHE = inventory
            return inventory
        except Exception:  # noqa: BLE001 - fall back, never break the catalog route
            pass

    _CACHE = _local_inventory(revision)
    return _CACHE


def is_dataset_pdf(doc_id: object, inventory: DatasetInventory | None = None) -> bool:
    """True when the document is a file that exists in the dataset tree."""
    inv = inventory or load_dataset_inventory()
    return _basename(doc_id) in inv.pdf_basenames


def pearson_eligibility(
    entry: dict[str, object], inventory: DatasetInventory | None = None
) -> tuple[bool, str]:
    """Apply the OD-2 Option C rule to one Pearson catalogue entry.

    Returns ``(eligible, reason)``. Eligibility requires the entry's ISBN to exist in a
    dataset record AND the edition identity (id or slug) to match that record.
    """
    inv = inventory or load_dataset_inventory()
    isbn = normalize_isbn(entry.get("isbn"))
    if not isbn:
        return False, "isbn_missing"
    record = inv.pearson_by_isbn.get(isbn)
    if record is None:
        return False, "isbn_not_in_dataset"
    entry_id = str(entry.get("id") or entry.get("book_id") or "")
    entry_slug = str(entry.get("slug") or "")
    if entry_id and record["id"] and entry_id == record["id"]:
        return True, "ok"
    if entry_slug and record["slug"] and entry_slug == record["slug"]:
        return True, "ok"
    return False, "edition_mismatch"


def eligible_pearson_entries(
    inventory: DatasetInventory | None = None,
) -> list[dict[str, object]]:
    """Catalogue rows that survive the OD-2 Option C rule, in shelf order.

    The catalogue and Library endpoints filter row-by-row with
    :func:`pearson_eligibility`. The browser resolves a Pearson id/ISBN/slug to a reader
    URL from a manifest, so that manifest must be filtered with the *same* rule —
    otherwise the resolver map would hand the client entries the pages refuse to show,
    which is a closed-world leak even though no card is rendered from it.
    """
    if not LOCAL_SHELF.exists():
        return []
    inv = inventory or load_dataset_inventory()
    payload = json.loads(LOCAL_SHELF.read_text())
    books = payload.get("books") if isinstance(payload, dict) else None
    if not isinstance(books, list):
        return []
    return [
        entry
        for entry in books
        if isinstance(entry, dict) and pearson_eligibility(entry, inv)[0]
    ]
