"""Herramientas deterministas para validar DOIs, consultar Open Access y descargar PDFs."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote

import httpx

DOI_PATTERN = re.compile(r"^10\.\d{4,9}/[-._;()/:A-Za-z0-9]+$")
INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


@dataclass
class ArticleMetadata:
    """Metadatos verificados de un artículo consultado por API."""

    doi: str
    is_oa: bool
    title: str
    year: str
    first_author: str
    oa_status: str
    license_name: str
    pdf_url: str | None
    source: str


def normalize_doi(raw_doi: str) -> str | None:
    """Limpia prefijos/URLs y valida si la cadena tiene formato DOI válido."""
    if not raw_doi or not isinstance(raw_doi, str):
        return None

    cleaned = raw_doi.strip()
    prefixes = (
        "https://doi.org/",
        "http://doi.org/",
        "https://dx.doi.org/",
        "http://dx.doi.org/",
        "doi:",
    )
    lowered = cleaned.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            break

    cleaned = cleaned.rstrip(".,;)]}")
    if not DOI_PATTERN.match(cleaned):
        return None
    return cleaned


def build_safe_filename(doi: str, year: str, first_author: str) -> str:
    """Genera un nombre de archivo seguro para Windows a partir de los metadatos."""
    safe_year = INVALID_FILENAME_CHARS.sub("", year or "sin_anio").strip() or "sin_anio"
    safe_author = (
        INVALID_FILENAME_CHARS.sub("", first_author or "autor")
        .strip()
        .replace(" ", "_")[:30]
        or "autor"
    )
    safe_doi = INVALID_FILENAME_CHARS.sub("_", doi).replace("/", "_")[:80]
    return f"{safe_year}_{safe_author}_{safe_doi}.pdf"


class ResearchToolkit:
    """Contenedor con estado controlado de sesión, verificación y descargas."""

    def __init__(
        self,
        output_dir: Path,
        unpaywall_email: str,
        http_client: httpx.Client | None = None,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.output_dir = output_dir.resolve()
        self.unpaywall_email = unpaywall_email
        self.timeout_seconds = timeout_seconds
        self._client = http_client
        self._verified_cache: dict[str, ArticleMetadata] = {}
        self._confirmed_dois: set[str] = set()

    def grant_download_confirmation(self, dois: list[str]) -> None:
        """Registra en CÓDIGO los DOIs que el usuario aprobó explícitamente descargar."""
        for raw in dois:
            doi = normalize_doi(raw)
            if doi:
                self._confirmed_dois.add(doi)

    def revoke_all_confirmations(self) -> None:
        """Limpia confirmaciones pendientes tras completar o cancelar un lote."""
        self._confirmed_dois.clear()

    def _get_client(self) -> tuple[httpx.Client, bool]:
        if self._client is not None:
            return self._client, False
        client = httpx.Client(
            timeout=self.timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "AsistenteInvestigacion/0.1 (mailto:research-agent@local)"},
        )
        return client, True

    def _query_unpaywall(self, client: httpx.Client, doi: str) -> ArticleMetadata | None:
        if not self.unpaywall_email or self.unpaywall_email == "tu_correo@ejemplo.com":
            return None

        encoded_doi = quote(doi, safe="")
        url = f"https://api.unpaywall.org/v2/{encoded_doi}"
        resp = client.get(url, params={"email": self.unpaywall_email})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()

        best_oa = data.get("best_oa_location") or {}
        pdf_url = best_oa.get("url_for_pdf")
        authors = data.get("z_authors") or []
        first_author = "autor"
        if authors and isinstance(authors[0], dict):
            first_author = authors[0].get("family") or authors[0].get("given") or "autor"

        return ArticleMetadata(
            doi=doi,
            is_oa=bool(data.get("is_oa", False)) and bool(pdf_url),
            title=data.get("title") or "Sin título",
            year=str(data.get("year") or "sin_anio"),
            first_author=first_author,
            oa_status=str(data.get("oa_status") or "closed"),
            license_name=str(best_oa.get("license") or "desconocida"),
            pdf_url=pdf_url,
            source="Unpaywall",
        )

    def _query_openalex(self, client: httpx.Client, doi: str) -> ArticleMetadata | None:
        url = f"https://api.openalex.org/works/https://doi.org/{quote(doi, safe='')}"
        params = {"mailto": self.unpaywall_email} if self.unpaywall_email else {}
        resp = client.get(url, params=params)
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()

        oa_info = data.get("open_access") or {}
        best_loc = data.get("best_oa_location") or {}
        pdf_url = best_loc.get("pdf_url") or oa_info.get("oa_url")
        authorships = data.get("authorships") or []
        first_author = "autor"
        if authorships and isinstance(authorships[0], dict):
            author_obj = authorships[0].get("author") or {}
            display_name = author_obj.get("display_name") or ""
            if display_name:
                first_author = display_name.split()[-1]

        return ArticleMetadata(
            doi=doi,
            is_oa=bool(oa_info.get("is_oa", False)) and bool(pdf_url),
            title=data.get("title") or "Sin título",
            year=str(data.get("publication_year") or "sin_anio"),
            first_author=first_author,
            oa_status=str(oa_info.get("oa_status") or "closed"),
            license_name=str(best_loc.get("license") or "desconocida"),
            pdf_url=pdf_url,
            source="OpenAlex",
        )

    def check_open_access(self, doi: str) -> str:
        """Verifica si un DOI existe y tiene versión Open Access legal en PDF.

        Args:
            doi: Identificador DOI del artículo (ej. "10.1371/journal.pone.0000001").
        """
        normalized = normalize_doi(doi)
        if not normalized:
            return f"ERROR: '{doi}' no tiene un formato de DOI válido (debe iniciar con 10.xxxx/...)."

        client, should_close = self._get_client()
        try:
            meta = self._query_unpaywall(client, normalized)
            if meta is None or not meta.is_oa:
                oa_meta = self._query_openalex(client, normalized)
                if oa_meta is not None and (meta is None or oa_meta.is_oa):
                    meta = oa_meta

            if meta is None:
                return f"NO ENCONTRADO: El DOI '{normalized}' no se encontró en Unpaywall ni OpenAlex."

            self._verified_cache[normalized] = meta
            if meta.is_oa and meta.pdf_url:
                return (
                    f"OPEN ACCESS DISPONIBLE | DOI: {meta.doi} | Título: {meta.title} | "
                    f"Año: {meta.year} | Autor: {meta.first_author} | Estado: {meta.oa_status} | "
                    f"Licencia: {meta.license_name} | Fuente: {meta.source}"
                )
            return (
                f"NO OPEN ACCESS (cerrado o sin PDF directo) | DOI: {meta.doi} | "
                f"Título: {meta.title} | Año: {meta.year} | Estado: {meta.oa_status} | "
                f"Fuente: {meta.source}"
            )
        except httpx.HTTPError as exc:
            return f"ERROR DE RED al consultar '{normalized}': {exc}"
        finally:
            if should_close:
                client.close()

    def download_open_access_pdf(self, doi: str, confirm_download: bool = False) -> str:
        """Descarga el PDF de un artículo Open Access verificado en la carpeta de salida.

        Args:
            doi: Identificador DOI previamente validado como Open Access.
            confirm_download: Debe ser True solo cuando el usuario confirmó explícitamente.
        """
        normalized = normalize_doi(doi)
        if not normalized:
            return f"RECHAZADO: '{doi}' no es un DOI válido."

        if not confirm_download or normalized not in self._confirmed_dois:
            return (
                f"BLOQUEADO POR SEGURIDAD: Falta confirmación explícita del usuario para descargar "
                f"'{normalized}'. Pide confirmación antes de ejecutar la descarga."
            )

        meta = self._verified_cache.get(normalized)
        if meta is None:
            check_result = self.check_open_access(normalized)
            meta = self._verified_cache.get(normalized)
            if meta is None:
                return f"RECHAZADO: No se pudo verificar el DOI '{normalized}'. Detalle: {check_result}"

        if not meta.is_oa or not meta.pdf_url:
            return f"RECHAZADO: El artículo '{normalized}' no es Open Access o no tiene PDF legal."

        self.output_dir.mkdir(parents=True, exist_ok=True)
        filename = build_safe_filename(meta.doi, meta.year, meta.first_author)
        target_path = (self.output_dir / filename).resolve()

        # Contención: verificar que la ruta final está dentro de output_dir
        if not target_path.is_relative_to(self.output_dir):
            return "RECHAZADO: Ruta de salida inválida fuera de la carpeta permitida."

        # Idempotencia: no descargar ni sobrescribir si ya existe
        if target_path.exists():
            return f"OMITIDO (ya existe): El archivo ya está descargado en '{target_path}'."

        client, should_close = self._get_client()
        try:
            resp = client.get(meta.pdf_url)
            resp.raise_for_status()
            content = resp.content
            content_type = resp.headers.get("content-type", "").lower()

            if not content.startswith(b"%PDF-") and "application/pdf" not in content_type:
                return (
                    f"RECHAZADO: El enlace de '{normalized}' no devolvió un PDF válido "
                    f"(Content-Type: {content_type or 'desconocido'})."
                )

            target_path.write_bytes(content)
            size_kb = max(1, len(content) // 1024)
            return f"DESCARGADO OK: '{target_path}' ({size_kb} KB)."
        except httpx.HTTPError as exc:
            return f"ERROR DE DESCARGA para '{normalized}': {exc}"
        finally:
            if should_close:
                client.close()

    def list_downloaded_papers(self) -> str:
        """Lista los archivos PDF guardados actualmente en la carpeta de salida.

        Args:
            (Sin argumentos)
        """
        if not self.output_dir.exists():
            return f"La carpeta de salida '{self.output_dir}' aún no existe (0 PDFs)."
        pdfs = sorted(p.name for p in self.output_dir.glob("*.pdf"))
        if not pdfs:
            return f"No hay PDFs descargados en '{self.output_dir}'."
        return "PDFs en carpeta de salida:\n" + "\n".join(f"- {name}" for name in pdfs)
