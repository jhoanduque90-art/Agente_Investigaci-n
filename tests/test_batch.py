"""Pruebas simuladas para validación, descarga, BibTeX (.bib) y resumen por lotes."""

from pathlib import Path
import httpx

from src.agente_investigacion.doi_tools import (
    ResearchToolkit,
    extract_candidates_from_text,
    parse_bibtex_and_remainder,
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


def test_parse_bibtex_handles_nested_braces_comments_and_missing_doi():
    sample_bib = r"""
    % Comentario en LaTeX que debe ignorarse
    @article{Dauzere-peres1997,
        author = {Dauz{\`{e}}re-p{\'{e}}r{\`{e}}s, St{\'{e}}phane and Paulli, Jan},
        DOI = {10.1023/a:1018930406487},
        title = {{An integrated approach for modeling
           and solving job-shop}},
        year = {1997}
    }
    @book{holland1975,
        author = {Holland, John H.},
        title = {Adaptation in Natural and Artificial Systems},
        year = {1975}
    }
    @ARTICLE{XIONG2022,
        title = {A survey of job shop},
        year = {2022},
        doi = {https://doi.org/10.1016/j.cor.2022.105731},
    }
    """
    entries, remainder = parse_bibtex_and_remainder(sample_bib)
    assert len(entries) == 3
    assert remainder.strip() == ""

    assert entries[0].cite_key == "Dauzere-peres1997"
    assert entries[0].raw_doi == "10.1023/a:1018930406487"
    assert entries[0].title == "An integrated approach for modeling and solving job-shop"

    assert entries[1].cite_key == "holland1975"
    assert entries[1].raw_doi == ""

    assert entries[2].cite_key == "XIONG2022"
    assert entries[2].raw_doi == "https://doi.org/10.1016/j.cor.2022.105731"


def test_bibtex_batch_deduplicates_and_marks_no_doi(tmp_path: Path):
    sample_bib = """
    @ARTICLE{Meng2023,
        title = {An Improved Genetic Algorithm},
        year = {2023},
        doi = {10.3390/s23083815},
    }
    @ARTICLE{Meng2023_dup,
        title = {An Improved Genetic Algorithm},
        year = {2023},
        doi = {https://doi.org/10.3390/s23083815},
    }
    @thesis{lawrence1984resource,
        author = {S. Lawrence},
        title = {Resource Constrained Project Scheduling},
        year = {1984}
    }
    """

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "10.3390%2Fs23083815" in url:
            return httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "title": "An Improved Genetic Algorithm",
                    "year": 2023,
                    "oa_status": "gold",
                    "z_authors": [{"family": "Meng"}],
                    "best_oa_location": {"url_for_pdf": "https://example.org/meng.pdf", "license": "cc-by"},
                },
            )
        if "meng.pdf" in url:
            return httpx.Response(200, content=b"%PDF-1.5\n%meng", headers={"content-type": "application/pdf"})
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    val_results = toolkit.check_batch(sample_bib)
    counts = summarize_batch_results(val_results)
    assert counts["total"] == 2  # Meng2023_dup deduplicado + lawrence1984resource
    assert counts["OPEN_ACCESS"] == 1
    assert counts["NO_DOI"] == 1
    assert val_results[0].cite_key == "Meng2023"
    assert val_results[1].cite_key == "lawrence1984resource"

    toolkit.grant_download_confirmation(["10.3390/s23083815"])
    dl = toolkit.download_batch(
        ["10.3390/s23083815"],
        confirm_download=True,
        cite_keys_by_doi={"10.3390/s23083815": "Meng2023"},
    )
    assert dl[0].status == "DOWNLOADED"
    assert dl[0].cite_key == "Meng2023"

    csv_path = save_batch_report_csv([dl[0], val_results[1]], tmp_path)
    csv_text = csv_path.read_text(encoding="utf-8-sig")
    assert "Meng2023" in csv_text
    assert "lawrence1984resource" in csv_text
    assert "NO_DOI" in csv_text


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
