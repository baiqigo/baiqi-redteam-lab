"""Human-readable and machine-readable external knowledge parsers."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from .contracts import KnowledgeRecord, LicenseStatus, Provenance, RecordStatus
from .ids import sha256_bytes, stable_id
from .sources import CachedSource
from .validation import redact_mapping, validate_record

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,8}\b", re.IGNORECASE)
WAF_NAME_RE = re.compile(r"NAME\s*=\s*[\"']([^\"']+)")


@dataclass(frozen=True)
class ParsedSection:
    title: str
    text: str
    line_start: int
    line_end: int
    heading_path: tuple[str, ...]


def markdown_sections(text: str) -> tuple[ParsedSection, ...]:
    lines = text.splitlines()
    sections: list[ParsedSection] = []
    heading_path: list[str] = []
    start = 1
    title = "Document"
    level = 0
    buffer: list[str] = []
    for number, line in enumerate(lines, 1):
        match = HEADING_RE.match(line)
        if match:
            if buffer:
                sections.append(ParsedSection(title, "\n".join(buffer).strip(), start, number - 1, tuple(heading_path)))
            level = len(match.group(1))
            title = match.group(2)
            heading_path = heading_path[:level - 1] + [title]
            buffer = [line]
            start = number
        else:
            buffer.append(line)
    if buffer:
        sections.append(ParsedSection(title, "\n".join(buffer).strip(), start, len(lines), tuple(heading_path)))
    return tuple(section for section in sections if section.text)


def _kind(source: CachedSource, path: Path, text: str) -> tuple[str, dict]:
    source_id = source.spec.source_id
    lower = path.as_posix().lower()
    if source_id == "wafw00f-signatures":
        name = WAF_NAME_RE.search(text)
        markers = sorted({item for item in re.findall(r"[\"']([A-Za-z][A-Za-z0-9 _.-]{2,80})[\"']", text) if len(item) > 3})[:80]
        return "waf_fingerprint", {"waf_vendor": name.group(1) if name else path.stem, "waf_markers": markers}
    if source.spec.parser == "nuclei_yaml" or source_id in {"nuclei-templates", "afrog-pocs"}:
        template_id = re.search(r"^id:\s*(.+)$", text, re.MULTILINE)
        tags = re.search(r"^\s*tags:\s*(.+)$", text, re.MULTILINE)
        severity = re.search(r"^\s*severity:\s*(.+)$", text, re.MULTILINE)
        return "nuclei_template", {
            "template_id": template_id.group(1).strip() if template_id else path.stem,
            "tags": [item.strip() for item in tags.group(1).split(",")] if tags else [],
            "severity": severity.group(1).strip() if severity else "",
            "template_family": source_id,
        }
    if source.spec.mode == "metadata_only":
        return "tool_catalog" if "tool" in source.spec.categories else "public_case_catalog", {"categories": source.spec.categories}
    if source_id == "vulnerability-wiki-poc":
        return "vulnerability_case", {"cves": sorted({item.upper() for item in CVE_RE.findall(path.as_posix() + "\n" + text)})}
    return "external_article", {"categories": source.spec.categories, "cves": sorted({item.upper() for item in CVE_RE.findall(text)})}


def parse_cached_source(source: CachedSource) -> tuple[KnowledgeRecord, ...]:
    records: list[KnowledgeRecord] = []
    skipped_secret = 0
    for path in sorted(source.files):
        relative = path.relative_to(source.root).as_posix()
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        record_kind, base_metadata = _kind(source, path, text)
        sections = (
            markdown_sections(text)
            if path.suffix.lower() in {".md", ".markdown", ".html", ".htm"}
            else (ParsedSection(relative, text, 1, len(text.splitlines()), (relative,)),)
        )
        for ordinal, section in enumerate(sections):
            clean = redact_mapping(section.text)
            if not isinstance(clean, str) or not clean.strip():
                continue
            metadata = {
                **base_metadata,
                "source_id": source.spec.source_id,
                "source_commit": source.commit,
                "source_repository": source.spec.repository,
                "source_path": relative,
                "line_start": section.line_start,
                "line_end": section.line_end,
                "heading_path": section.heading_path,
                "parser": source.spec.parser,
                "verification_status": "source_reported",
            }
            provenance = Provenance(
                source_type="external_github",
                source_ref=f"https://github.com/{source.spec.repository}/blob/{source.commit}/{relative}",
                source_sha256=sha256_bytes(path.read_bytes()),
            )
            record = KnowledgeRecord(
                record_id=stable_id(
                    "external",
                    {
                        "source": source.spec.source_id,
                        "commit": source.commit,
                        "path": relative,
                        "ordinal": ordinal,
                        "text": clean,
                    },
                ),
                kind=record_kind,
                title=section.title,
                content=clean,
                status=RecordStatus.REFERENCE,
                provenance=provenance,
                source_path=relative,
                signals=tuple(sorted(set(source.spec.categories))),
                priority=8 if record_kind in {"waf_fingerprint", "nuclei_template", "vulnerability_case"} else 5,
                content_sha256=sha256_bytes(clean.encode("utf-8")),
                license_status=LicenseStatus.ALLOWED
                if source.spec.license not in {"unverified", "source_terms_required"}
                else LicenseStatus.UNKNOWN,
                metadata=metadata,
            )
            try:
                validate_record(record)
            except ValueError as exc:
                # Lab PoCs often include example credentials or oversized blobs;
                # skip those chunks instead of aborting the whole source ingest.
                message = str(exc)
                if "secret-like" in message or "maximum size" in message:
                    skipped_secret += 1
                    continue
                raise
            records.append(record)
    if skipped_secret:
        # Non-fatal diagnostic path — kept out of return contract intentionally.
        pass
    return tuple(sorted(records, key=lambda item: item.record_id))
