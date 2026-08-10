from __future__ import annotations

from opentgtylab_knowledge.official_feeds import epss_records, kev_records, save_feed


def test_official_kev_and_epss_records_and_snapshot(tmp_path):
    metadata = {"url": "https://example.test/feed", "sha256": "a" * 64, "source_id": "fixture"}
    kev = kev_records({"vulnerabilities": [{"cveID": "CVE-2024-0001", "vendorProject": "Vendor", "product": "Product", "vulnerabilityName": "Issue", "dateAdded": "2024-01-01", "dueDate": "2024-02-01"}]}, metadata)
    epss = epss_records({"data": [{"cve": "CVE-2024-0001", "epss": "0.91", "percentile": "0.99", "date": "2024-01-01"}]}, metadata)
    assert kev[0].metadata["cve"] == "CVE-2024-0001"
    assert epss[0].metadata["epss"] == "0.91"
    snapshot = save_feed(tmp_path, "fixture", {"data": []}, metadata)
    assert snapshot.is_file()
