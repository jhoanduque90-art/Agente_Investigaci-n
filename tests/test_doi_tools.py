"""Pruebas simuladas para validación de DOIs, Open Access y descarga segura (sin internet)."""

from pathlib import Path
import httpx

from src.agente_investigacion.doi_tools import (
    ResearchToolkit,
    build_safe_filename,
    normalize_doi,
)


def _mock_transport(handlers):
    return httpx.MockTransport(handlers)


def test_normalize_doi_valid_and_invalid():
    assert normalize_doi("https://doi.org/10.1371/journal.pone.0000001") == "10.1371/journal.pone.0000001"
    assert normalize_doi("doi: 10.1038/s41586-020-2649-2.") == "10.1038/s41586-020-2649-2"
    assert normalize_doi("doi-falso-123") is None
    assert normalize_doi("") is None


def test_build_safe_filename_sanitizes_windows_chars():
    name = build_safe_filename("10.1000/a:b*c?d", "2024", "García/López")
    assert name.endswith(".pdf")
    for bad in '<>:"/\\|?*':
        assert bad not in name


def test_check_open_access_unpaywall_success(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        assert "api.unpaywall.org" in str(request.url)
        return httpx.Response(
            200,
            json={
                "is_oa": True,
                "title": "Demo OA Paper",
                "year": 2023,
                "oa_status": "gold",
                "z_authors": [{"family": "Perez"}],
                "best_oa_location": {
                    "url_for_pdf": "https://example.org/paper.pdf",
                    "license": "cc-by",
                },
            },
        )

    client = httpx.Client(transport=_mock_transport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    res = toolkit.check_open_access("https://doi.org/10.1371/journal.pone.0000001")
    assert "OPEN ACCESS DISPONIBLE" in res
    assert "Demo OA Paper" in res
    assert "Unpaywall" in res


def test_check_open_access_fallback_to_openalex(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.unpaywall.org" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(
            200,
            json={
                "title": "Fallback Paper",
                "publication_year": 2022,
                "open_access": {"is_oa": True, "oa_status": "green"},
                "best_oa_location": {"pdf_url": "https://arxiv.org/pdf/1234.5678.pdf", "license": "cc-by"},
                "authorships": [{"author": {"display_name": "Ana Gomez"}}],
            },
        )

    client = httpx.Client(transport=_mock_transport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    res = toolkit.check_open_access("10.48550/arXiv.2201.00001")
    assert "OPEN ACCESS DISPONIBLE" in res
    assert "OpenAlex" in res


def test_check_open_access_closed_article(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.unpaywall.org" in str(request.url):
            return httpx.Response(
                200,
                json={"is_oa": False, "title": "Closed Paper", "year": 2021, "oa_status": "closed"},
            )
        return httpx.Response(404)

    client = httpx.Client(transport=_mock_transport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    res = toolkit.check_open_access("10.1000/closed.1")
    assert "NO OPEN ACCESS" in res


def test_download_requires_confirmation_and_validates_pdf(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.unpaywall.org" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "title": "Valid PDF Paper",
                    "year": 2024,
                    "oa_status": "gold",
                    "z_authors": [{"family": "Ruiz"}],
                    "best_oa_location": {"url_for_pdf": "https://example.org/ok.pdf", "license": "cc-by"},
                },
            )
        return httpx.Response(200, content=b"%PDF-1.4\n%simulated", headers={"content-type": "application/pdf"})

    client = httpx.Client(transport=_mock_transport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    doi = "10.1000/valid.pdf"
    toolkit.check_open_access(doi)

    # Sin confirmación en código -> bloqueado aunque confirm_download=True
    blocked = toolkit.download_open_access_pdf(doi, confirm_download=True)
    assert "BLOQUEADO POR SEGURIDAD" in blocked

    # Con confirmación otorgada -> descarga OK
    toolkit.grant_download_confirmation([doi])
    ok = toolkit.download_open_access_pdf(doi, confirm_download=True)
    assert "DESCARGADO OK" in ok
    assert len(list(tmp_path.glob("*.pdf"))) == 1

    # Segundo intento -> idempotencia (no sobrescribe)
    skipped = toolkit.download_open_access_pdf(doi, confirm_download=True)
    assert "OMITIDO (ya existe)" in skipped


def test_download_rejects_non_pdf_payload(tmp_path: Path):
    def handler(request: httpx.Request) -> httpx.Response:
        if "api.unpaywall.org" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "is_oa": True,
                    "title": "Fake PDF",
                    "year": 2024,
                    "oa_status": "gold",
                    "z_authors": [{"family": "Diaz"}],
                    "best_oa_location": {"url_for_pdf": "https://example.org/login.html", "license": "cc-by"},
                },
            )
        return httpx.Response(200, content=b"<html>Login required</html>", headers={"content-type": "text/html"})

    client = httpx.Client(transport=_mock_transport(handler))
    toolkit = ResearchToolkit(output_dir=tmp_path, unpaywall_email="test@example.com", http_client=client)

    doi = "10.1000/html.trap"
    toolkit.check_open_access(doi)
    toolkit.grant_download_confirmation([doi])
    res = toolkit.download_open_access_pdf(doi, confirm_download=True)
    assert "RECHAZADO" in res
    assert len(list(tmp_path.glob("*.pdf"))) == 0
