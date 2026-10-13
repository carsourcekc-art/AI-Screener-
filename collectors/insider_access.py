"""Incremental, bounded access to immutable SEC ownership XML documents.

This cache stores *documents*, never incomplete issuer aggregates. A caller must
still check the entire submission index and every eligible filing before treating
an issuer's activity as verified. Individual successes survive a later timeout.
"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import tempfile
import time
import xml.etree.ElementTree as ET


MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
DEFAULT_TTL_SECONDS = 210 * 24 * 60 * 60
DEFAULT_MAX_CACHE_BYTES = 512 * 1024 * 1024
DEFAULT_MAX_CACHE_FILES = 20000


class InsiderDocumentError(ValueError):
    """Unavailable or unverified filing; do not turn this into a zero."""


class InsiderDocumentRequestLimit(InsiderDocumentError):
    """A required document is uncached after the caller's request allowance."""


@dataclass(frozen=True)
class InsiderDocument:
    text: str
    url: str
    from_cache: bool


def document_identity(cik, accession, document):
    """Validate the SEC route, stripping only the SEC display stylesheet path."""
    try:
        if isinstance(cik, bool) or not str(cik).isdigit():
            raise ValueError
        issuer = int(cik)
        if not 0 < issuer < 10**10:
            raise ValueError
    except (TypeError, ValueError):
        raise InsiderDocumentError("SEC issuer CIK invalid") from None
    if not isinstance(accession, str) or not re.fullmatch(
            r"(?:\d{10}-\d{2}-\d{6}|\d{18})", accession):
        raise InsiderDocumentError("SEC filing accession invalid")
    if not isinstance(document, str):
        raise InsiderDocumentError("SEC ownership document path invalid")
    raw = re.sub(r"^xslF345X\d+/", "", document)
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.xml", raw, re.IGNORECASE):
        raise InsiderDocumentError("SEC ownership document path invalid")
    cleaned = accession.replace("-", "")
    url = f"https://www.sec.gov/Archives/edgar/data/{issuer}/{cleaned}/{raw}"
    return issuer, cleaned, raw, url


def validate_ownership_xml(xml_text, cik, *, expected_form="4"):
    """Require issuer identity, unamended Form 4, and ownership tables.

    SEC Form 4 XML need not contain its accession. That identity comes from the
    exact immutable SEC URL and cache envelope, rechecked on every cache read.
    """
    if not isinstance(xml_text, str) or len(xml_text.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise InsiderDocumentError("SEC ownership XML size invalid")
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml_text, re.IGNORECASE):
        raise InsiderDocumentError("SEC ownership XML declarations invalid")
    try:
        root = ET.fromstring(xml_text)
        for element in root.iter():
            element.tag = element.tag.rsplit("}", 1)[-1]
    except (ET.ParseError, ValueError, TypeError):
        raise InsiderDocumentError("invalid ownership XML") from None
    if root.tag != "ownershipDocument":
        raise InsiderDocumentError("invalid ownership XML")
    actual_cik = (root.findtext("issuer/issuerCik") or "").strip()
    if not actual_cik.isdigit() or int(actual_cik) != int(cik):
        raise InsiderDocumentError("SEC ownership XML issuer CIK mismatch or unavailable")
    if expected_form not in {"4", "4/A"}:
        raise InsiderDocumentError("unsupported SEC ownership document type")
    actual_form = (root.findtext("documentType") or "").strip()
    if actual_form != expected_form:
        raise InsiderDocumentError("SEC Form 4/A or document type requires reconciliation")
    if root.find("nonDerivativeTable") is None and root.find("derivativeTable") is None:
        raise InsiderDocumentError("ownership transaction tables unavailable")
    return root


class InsiderDocumentCache:
    """Atomic raw-document cache under the caller's persistent cache directory.

    TTL is wall-clock based and independent of the requested market session.
    A new session must rebuild index coverage, but can reuse immutable filings.
    Corrupt, expired, and identity-mismatched entries are cache misses. Disk write
    errors preserve the validated live response; callers can inspect write_errors.
    """

    def __init__(self, cache_dir, *, ttl_seconds=DEFAULT_TTL_SECONDS,
                 max_cache_bytes=DEFAULT_MAX_CACHE_BYTES,
                 max_cache_files=DEFAULT_MAX_CACHE_FILES,
                 wall_clock=time.time, monotonic=time.monotonic):
        self.directory = Path(cache_dir) / "insider_form4_documents"
        self.ttl_seconds = max(0, float(ttl_seconds))
        self.max_cache_bytes = max(0, int(max_cache_bytes))
        self.max_cache_files = max(0, int(max_cache_files))
        self.wall_clock, self.monotonic = wall_clock, monotonic
        self.write_errors = 0
        self.cache_hits = 0
        self.network_requests = 0
        self.documents_saved = 0
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.prune()
        except OSError:
            self.write_errors += 1

    def _path(self, identity):
        issuer, accession, document, _ = identity
        suffix = hashlib.sha256(document.encode()).hexdigest()[:16]
        return self.directory / f"{issuer:010d}_{accession}_{suffix}.json"

    @staticmethod
    def _discard(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass

    def _read(self, identity, expected_form):
        path = self._path(identity)
        try:
            if path.stat().st_size > MAX_DOCUMENT_BYTES * 2:
                raise ValueError("cache envelope too large")
            record = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(record, dict):
                raise ValueError("cache envelope invalid")
            issuer, accession, document, url = identity
            if (record.get("schema_version") != 1
                    or record.get("cik") != issuer
                    or record.get("accession") != accession
                    or record.get("document") != document
                    or record.get("url") != url):
                raise ValueError("cache identity mismatch")
            age = self.wall_clock() - float(record["verified_at"])
            if not 0 <= age <= self.ttl_seconds:
                raise ValueError("cache TTL expired or clock inconsistent")
            xml_text = record["xml"]
            if not isinstance(xml_text, str):
                raise ValueError("cache XML type invalid")
            if hashlib.sha256(xml_text.encode()).hexdigest() != record["sha256"]:
                raise ValueError("cache digest mismatch")
            validate_ownership_xml(xml_text, issuer, expected_form=expected_form)
            self.cache_hits += 1
            return InsiderDocument(xml_text, url, True)
        except (OSError, ValueError, TypeError, KeyError, OverflowError):
            self._discard(path)
            return None

    def _save(self, identity, xml_text):
        issuer, accession, document, url = identity
        record = dict(schema_version=1, cik=issuer, accession=accession,
                      document=document, url=url, verified_at=self.wall_clock(),
                      sha256=hashlib.sha256(xml_text.encode()).hexdigest(), xml=xml_text)
        payload = json.dumps(record, ensure_ascii=False).encode("utf-8")
        if not self.max_cache_files or len(payload) > self.max_cache_bytes:
            return
        temporary = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.directory, prefix=".form4-",
                                             suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(payload)
            temporary.replace(self._path(identity))
            self.documents_saved += 1
            self.prune()
        except OSError:
            self.write_errors += 1
        finally:
            if temporary is not None:
                self._discard(temporary)

    def prune(self):
        """Expire old entries and evict oldest writes to enforce both bounds."""
        entries = []
        now = self.wall_clock()
        # Interrupted atomic writes are not cache entries. Leave fresh files
        # alone so another issuer worker can finish its replacement safely.
        for path in self.directory.glob(".form4-*.tmp"):
            try:
                if now - path.stat().st_mtime > 60:
                    self._discard(path)
            except OSError:
                continue
        for path in self.directory.glob("*.json"):
            try:
                stat = path.stat()
                if now - stat.st_mtime > self.ttl_seconds:
                    self._discard(path)
                else:
                    entries.append((stat.st_mtime, path.name, stat.st_size, path))
            except OSError:
                continue
        total = sum(row[2] for row in entries)
        count = len(entries)
        for _, _, size, path in sorted(entries):
            if total <= self.max_cache_bytes and count <= self.max_cache_files:
                break
            self._discard(path)
            total -= size
            count -= 1

    def cached(self, cik, accession, document, *, expected_form="4"):
        """Validate an immutable stored filing without network or deadline waits."""
        return self._read(document_identity(cik, accession, document), expected_form)

    def fetch(self, cik, accession, document, *, http, headers, deadline,
              request_timeout=10.0, allow_network=True, expected_form="4"):
        """Return one verified document, with at most one bounded HTTP request.

        ``http`` may be requests or a Session. A validated late response is saved
        before raising TimeoutError, allowing the next run to resume. No retries,
        ticker routing, submission-index assumptions, or aggregates live here.
        ``allow_network=False`` still permits verified cache reads, but raises
        InsiderDocumentRequestLimit on a miss without starting an HTTP request.
        The caller owns a per-issuer allowance; shared cache counters are not
        suitable for that allowance when multiple issuer workers run together.
        """
        identity = document_identity(cik, accession, document)
        if expected_form not in {"4", "4/A"}:
            raise InsiderDocumentError("unsupported SEC ownership document type")
        if self.monotonic() >= deadline:
            raise TimeoutError("SEC issuer time budget")
        cached = self._read(identity, expected_form)
        if cached is not None:
            if self.monotonic() >= deadline:
                raise TimeoutError("SEC issuer time budget")
            return cached
        if not allow_network:
            raise InsiderDocumentRequestLimit("SEC Form 4 XML request limit")
        remaining = deadline - self.monotonic()
        if remaining <= 0:
            raise TimeoutError("SEC issuer time budget")
        timeout = min(float(request_timeout), remaining)
        if timeout <= 0:
            raise ValueError("request timeout must be positive")
        self.network_requests += 1
        response = http.get(identity[3], headers=headers, timeout=timeout)
        if not response.ok:
            raise InsiderDocumentError("filing request failed")
        response_url = getattr(response, "url", None)
        if isinstance(response_url, str) and response_url != identity[3]:
            raise InsiderDocumentError("SEC filing response accession URL mismatch")
        xml_text = response.text
        validate_ownership_xml(xml_text, identity[0], expected_form=expected_form)
        self._save(identity, xml_text)
        if self.monotonic() >= deadline:
            raise TimeoutError("SEC issuer time budget")
        return InsiderDocument(xml_text, identity[3], False)
