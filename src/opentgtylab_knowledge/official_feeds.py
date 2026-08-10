"""Official security feed retrieval and normalized record helpers."""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .contracts import KnowledgeRecord, LicenseStatus, Provenance, RecordStatus
from .ids import sha256_bytes, stable_id

FEEDS = {
    "cisa-kev": "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
    "epss": "https://api.first.org/data/v1/epss",
}


def fetch_json(source_id: str) -> tuple[dict, dict]:
    if source_id not in FEEDS:
        raise ValueError("unsupported official feed")
    request = urllib.request.Request(FEEDS[source_id], headers={"User-Agent": "OpenTgtyLab-Knowledge"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError("official feed request failed") from exc
    payload = json.loads(content.decode("utf-8"))
    metadata = {"source_id": source_id, "url": FEEDS[source_id], "retrieved_at": datetime.now(timezone.utc).isoformat(), "sha256": sha256_bytes(content)}
    return payload, metadata


def kev_records(payload: dict, metadata: dict) -> tuple[KnowledgeRecord, ...]:
    records = []
    for item in payload.get("vulnerabilities", []):
        cve = str(item.get("cveID", ""))
        if not cve:
            continue
        text = "\n".join(str(item.get(key, "")) for key in ("vendorProject", "product", "vulnerabilityName", "shortDescription", "requiredAction", "notes"))
        record = KnowledgeRecord(
            record_id=stable_id("kev", {"cve": cve, "text": text}), kind="cisa_kev", title=cve,
            content=text, status=RecordStatus.REFERENCE,
            provenance=Provenance("official_feed", metadata["url"], metadata["sha256"]),
            signals=("cve", "kev", str(item.get("vendorProject", "")), str(item.get("product", ""))),
            priority=10, content_sha256=sha256_bytes(text.encode()), license_status=LicenseStatus.ALLOWED,
            metadata={"cve": cve, "date_added": item.get("dateAdded", ""), "due_date": item.get("dueDate", ""), "ransomware": item.get("knownRansomwareCampaignUse", ""), "required_action": item.get("requiredAction", ""), "verification_status": "structured_official", **metadata},
        )
        records.append(record)
    return tuple(records)


def epss_records(payload: dict, metadata: dict) -> tuple[KnowledgeRecord, ...]:
    records = []
    for item in payload.get("data", []):
        cve = str(item.get("cve", ""))
        if not cve:
            continue
        score = str(item.get("epss", ""))
        percentile = str(item.get("percentile", ""))
        text = f"{cve} EPSS probability {score}; percentile {percentile}; date {item.get('date', '')}"
        records.append(KnowledgeRecord(
            record_id=stable_id("epss", {"cve": cve, "score": score, "date": item.get("date", "")}),
            kind="epss_score", title=cve, content=text, status=RecordStatus.REFERENCE,
            provenance=Provenance("official_feed", metadata["url"], metadata["sha256"]),
            signals=("cve", "epss"), priority=7, content_sha256=sha256_bytes(text.encode()),
            license_status=LicenseStatus.ALLOWED,
            metadata={"cve": cve, "epss": score, "percentile": percentile, "date": item.get("date", ""), "verification_status": "structured_official", **metadata},
        ))
    return tuple(records)


def save_feed(root: Path, source_id: str, payload: dict, metadata: dict) -> Path:
    destination = root / "data" / "knowledge" / "official-feeds" / source_id
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / f"{metadata['sha256']}.json"
    path.write_text(json.dumps({"metadata": metadata, "payload": payload}, ensure_ascii=False), encoding="utf-8")
    return path
