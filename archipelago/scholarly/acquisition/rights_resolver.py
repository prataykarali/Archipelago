"""Rights and Open-Access Resolver.

Determines legal access route and permissions for scholarly artifacts.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

OPEN_LICENSE_MARKERS = (
    "creativecommons.org/licenses/",
    "creativecommons.org/publicdomain/",
    "cc-by",
    "cc0",
    "publicdomain",
    "odc-by",
    "mit",
    "apache-2.0",
)
TRUSTED_PREPRINT_HOSTS = frozenset({"arxiv.org", "export.arxiv.org"})
TRUSTED_OA_HOSTS = frozenset({"europepmc.org", "pmc.ncbi.nlm.nih.gov", "doaj.org"})


class RightsResolver:
    """Enforces institutional rights and open-access compliance."""

    def resolve_access(
        self,
        is_open_access: bool | None,
        license_str: str | None,
        pdf_url: str | None,
    ) -> dict[str, Any]:
        """Determine access basis and permissions."""
        if not pdf_url:
            return {
                "decision": "metadata_only",
                "can_fetch_fulltext": False,
                "reason": "no_pdf_url",
            }

        parsed = urlparse(pdf_url)
        if parsed.scheme != "https" or not parsed.hostname:
            return {
                "decision": "metadata_only",
                "can_fetch_fulltext": False,
                "reason": "untrusted_pdf_url",
            }

        host = parsed.hostname.lower()
        if host in TRUSTED_PREPRINT_HOSTS and parsed.path.startswith("/pdf/"):
            return {
                "decision": "store_and_process",
                "can_fetch_fulltext": True,
                "license": license_str,
                "redistribution_allowed": False,
                "reason": "arxiv_paper_access",
            }

        if is_open_access is True and license_str:
            low_license = license_str.strip().lower()
            if any(marker in low_license for marker in OPEN_LICENSE_MARKERS):
                return {
                    "decision": "store_and_process",
                    "can_fetch_fulltext": True,
                    "license": license_str,
                    "redistribution_allowed": False,
                    "reason": "explicit_open_license",
                }

        if is_open_access is True and host in TRUSTED_OA_HOSTS:
            return {
                "decision": "store_and_process",
                "can_fetch_fulltext": True,
                "license": license_str,
                "redistribution_allowed": False,
                "reason": "trusted_oa_repository",
            }

        return {
            "decision": "metadata_only",
            "can_fetch_fulltext": False,
            "license": license_str,
            "reason": "rights_not_verified",
        }
