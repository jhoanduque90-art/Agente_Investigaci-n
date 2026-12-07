"""Pruebas simuladas para validación, descarga y resumen por lotes."""

from pathlib import Path
import httpx

from src.agente_investigacion.doi_tools import (
    ResearchToolkit,
    extract_candidates_from_text,
    save_batch_report_csv,
    summarize_batch_results,
)


def test_extract_candidates_deduplicates_and_splits():
    raw = """
    https://doi.org/10.1000/oa.1, 10.1000/closed.2;
    10.1000/oa.1
    doi-invalido
    """
    candidates = extract_candidates_from_text(raw)
    assert len(candidates) == 3
    assert candidates[0] == "https://doi.org/10.1000/oa.1"
    assert candidates[1] == "10.1000/closed.2"
    assert candidates[2] == "doi-invalido"


def test_batch_validate_download_summary_and_csv(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "10.1000%2Foa.1" in url:
            return httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "title": "OA Paper",
                    "year": 2024,
                    "oa_status": "gold",
                    "z_authors": [{"family": "Silva"}],
                    "best_oa_location": {"url_for_pdf": "https://example.org/oa1.pdf", "license": "cc-by"},
                },
            )
        if "10.1000%2Fclosed.2" in url:
            return httpx.Response(
                200,
                json={"is_oa": False, "title": "Closed Paper", "year": 2023, "oa_status": "closed"},
            )
        if "oa1.pdf" in url:
            return httpx.Response(200, content=b"%PDF-1.4\n%batch", headers={"content-type": "application/pdf"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    val_results = toolkit.check_batch("10.1000/oa.1\n10.1000/closed.2\ndoi-malo")
    val_counts = summarize_batch_results(val_results)
    assert val_counts["total"] == 3
    assert val_counts["OPEN_ACCESS"] == 1
    assert val_counts["CLOSED"] == 1
    assert val_counts["INVALID"] == 1

    # Sin confirmación -> bloqueado
    blocked = toolkit.download_batch(["10.1000/oa.1"], confirm_download=True)
    assert blocked[0].status == "BLOCKED"

    # Con confirmación -> descarga y genera CSV
    toolkit.grant_download_confirmation(["10.1000/oa.1"])
    dl_results = toolkit.download_batch(["10.1000/oa.1"], confirm_download=True)
    assert dl_results[0].status == "DOWNLOADED"
    assert len(list(tmp_path.glob("*.pdf"))) == 1

    merged = [dl_results[0], val_results[1], val_results[2]]
    final_counts = summarize_batch_results(merged)
    assert final_counts["DOWNLOADED"] == 1
    assert final_counts["CLOSED"] == 1
    assert final_counts["INVALID"] == 1

    csv_path = save_batch_report_csv(merged, tmp_path)
    assert csv_path.exists()
    content = csv_path.read_text(encoding="utf-8-sig")
    assert "10.1000/oa.1" in content
    assert "DOWNLOADED" in content
    assert "CLOSED" in content
