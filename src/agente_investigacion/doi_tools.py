"""Herramientas deterministas para validar DOIs, consultar Open Access y descargar PDFs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import csv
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
    pdf_urls: list[str]
    landing_url: str | None
    source: str

    @property
    def pdf_url(self) -> str | None:
        """Primer enlace directo a PDF si existe."""
        return self.pdf_urls[0] if self.pdf_urls else None

    @property
    def open_url(self) -> str:
        """Enlace web legal para abrir manualmente en el navegador cuando es Open Access."""
        if not self.is_oa:
            return ""
        return self.landing_url or (self.pdf_urls[0] if self.pdf_urls else f"https://doi.org/{self.doi}")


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
        oa_locations = data.get("oa_locations") or []

        # Recolectar todos los mirrors con PDF directo (priorizando best_oa y luego repositorios)
        pdf_urls: list[str] = []
        best_pdf = best_oa.get("url_for_pdf")
        if best_pdf:
            pdf_urls.append(best_pdf)

        repo_pdfs = [
            loc.get("url_for_pdf")
            for loc in oa_locations
            if isinstance(loc, dict) and loc.get("url_for_pdf") and loc.get("host_type") == "repository"
        ]
        other_pdfs = [
            loc.get("url_for_pdf")
            for loc in oa_locations
            if isinstance(loc, dict) and loc.get("url_for_pdf") and loc.get("host_type") != "repository"
        ]
        for candidate in repo_pdfs + other_pdfs:
            if candidate and candidate not in pdf_urls:
                pdf_urls.append(candidate)

        is_oa = bool(data.get("is_oa", False))
        landing_url = (
            best_oa.get("url_for_landing_page")
            or best_oa.get("url")
            or next(
                (
                    loc.get("url_for_landing_page") or loc.get("url")
                    for loc in oa_locations
                    if isinstance(loc, dict) and (loc.get("url_for_landing_page") or loc.get("url"))
                ),
                None,
            )
        )
        if is_oa and not landing_url:
            landing_url = f"https://doi.org/{doi}"

        authors = data.get("z_authors") or []
        first_author = "autor"
        if authors and isinstance(authors[0], dict):
            first_author = authors[0].get("family") or authors[0].get("given") or "autor"

        return ArticleMetadata(
            doi=doi,
            is_oa=is_oa,
            title=data.get("title") or "Sin título",
            year=str(data.get("year") or "sin_anio"),
            first_author=first_author,
            oa_status=str(data.get("oa_status") or "closed"),
            license_name=str(best_oa.get("license") or "desconocida"),
            pdf_urls=pdf_urls,
            landing_url=landing_url,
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
        locations = data.get("locations") or []

        # Solo guardar verdaderos enlaces a PDF (nunca confundir oa_url HTML con pdf_url)
        pdf_urls: list[str] = []
        if best_loc.get("pdf_url"):
            pdf_urls.append(best_loc["pdf_url"])

        for loc in locations:
            if not isinstance(loc, dict):
                continue
            cand = loc.get("pdf_url")
            if cand and cand not in pdf_urls:
                source_info = loc.get("source") or {}
                if source_info.get("type") == "repository":
                    pdf_urls.insert(1 if pdf_urls else 0, cand)
                else:
                    pdf_urls.append(cand)

        is_oa = bool(oa_info.get("is_oa", False)) or bool(pdf_urls)
        landing_url = (
            best_loc.get("landing_page_url")
            or oa_info.get("oa_url")
            or (f"https://doi.org/{doi}" if is_oa else None)
        )

        authorships = data.get("authorships") or []
        first_author = "autor"
        if authorships and isinstance(authorships[0], dict):
            author_obj = authorships[0].get("author") or {}
            display_name = author_obj.get("display_name") or ""
            if display_name:
                first_author = display_name.split()[-1]

        return ArticleMetadata(
            doi=doi,
            is_oa=is_oa,
            title=data.get("title") or "Sin título",
            year=str(data.get("publication_year") or "sin_anio"),
            first_author=first_author,
            oa_status=str(oa_info.get("oa_status") or "closed"),
            license_name=str(best_loc.get("license") or "desconocida"),
            pdf_urls=pdf_urls,
            landing_url=landing_url,
            source="OpenAlex",
        )

    def check_open_access(self, doi: str) -> str:
        """Verifica si un DOI existe y tiene versión Open Access legal (PDF o web).

        Args:
            doi: Identificador DOI del artículo (ej. "10.1371/journal.pone.0000001").
        """
        normalized = normalize_doi(doi)
        if not normalized:
            return f"ERROR: '{doi}' no tiene un formato de DOI válido (debe iniciar con 10.xxxx/...)."

        client, should_close = self._get_client()
        try:
            meta = self._query_unpaywall(client, normalized)
            if meta is None or not meta.pdf_urls:
                oa_meta = self._query_openalex(client, normalized)
                if oa_meta is not None:
                    if meta is None:
                        meta = oa_meta
                    else:
                        merged_pdfs = list(meta.pdf_urls)
                        for cand in oa_meta.pdf_urls:
                            if cand not in merged_pdfs:
                                merged_pdfs.append(cand)
                        if oa_meta.is_oa and (not meta.is_oa or oa_meta.pdf_urls):
                            meta = ArticleMetadata(
                                doi=normalized,
                                is_oa=True,
                                title=meta.title if meta.title != "Sin título" else oa_meta.title,
                                year=meta.year if meta.year != "sin_anio" else oa_meta.year,
                                first_author=meta.first_author if meta.first_author != "autor" else oa_meta.first_author,
                                oa_status=oa_meta.oa_status if meta.oa_status == "closed" else meta.oa_status,
                                license_name=meta.license_name if meta.license_name != "desconocida" else oa_meta.license_name,
                                pdf_urls=merged_pdfs,
                                landing_url=meta.landing_url or oa_meta.landing_url,
                                source=oa_meta.source if not meta.is_oa else f"{meta.source}+OpenAlex",
                            )

            if meta is None:
                return f"NO ENCONTRADO: El DOI '{normalized}' no se encontró en Unpaywall ni OpenAlex."

            self._verified_cache[normalized] = meta
            if meta.is_oa and meta.pdf_urls:
                return (
                    f"OPEN ACCESS DISPONIBLE | DOI: {meta.doi} | Título: {meta.title} | "
                    f"Año: {meta.year} | Autor: {meta.first_author} | Estado: {meta.oa_status} | "
                    f"Licencia: {meta.license_name} | Mirrors PDF: {len(meta.pdf_urls)} | Fuente: {meta.source}"
                )
            if meta.is_oa:
                return (
                    f"OPEN ACCESS SOLO WEB (sin PDF directo, abrir en navegador) | DOI: {meta.doi} | "
                    f"Título: {meta.title} | Año: {meta.year} | Estado: {meta.oa_status} | "
                    f"Licencia: {meta.license_name} | Enlace: {meta.open_url} | Fuente: {meta.source}"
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

    def _try_download_pdf_bytes(self, client: httpx.Client, url: str) -> tuple[bytes | None, str]:
        """Intenta descargar un PDF válido desde una URL; retorna (bytes, motivo_error)."""
        try:
            resp = client.get(
                url,
                headers={"Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.8"},
            )
            resp.raise_for_status()
            content = resp.content
            content_type = resp.headers.get("content-type", "").lower()

            if b"%PDF-" not in content[:1024]:
                return None, f"no devolvió un PDF válido (Content-Type: {content_type or 'desconocido'})"
            return content, ""
        except httpx.HTTPStatusError as exc:
            return None, f"HTTP {exc.response.status_code} en '{url}'"
        except httpx.HTTPError as exc:
            return None, f"error de red ({exc})"

    def download_open_access_pdf(self, doi: str, confirm_download: bool = False) -> str:
        """Descarga el PDF de un artículo Open Access verificado probando mirrors disponibles.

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

        if not meta.is_oa or not meta.pdf_urls:
            if meta.is_oa and meta.open_url:
                return (
                    f"RECHAZADO (solo versión web): '{normalized}' es Open Access pero no tiene "
                    f"enlace PDF directo. Ábrelo en tu navegador: {meta.open_url}"
                )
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
            tried_urls: list[str] = []
            last_reason = "sin enlaces disponibles"

            for candidate_url in list(meta.pdf_urls):
                tried_urls.append(candidate_url)
                pdf_bytes, reason = self._try_download_pdf_bytes(client, candidate_url)
                if pdf_bytes is not None:
                    target_path.write_bytes(pdf_bytes)
                    size_kb = max(1, len(pdf_bytes) // 1024)
                    return f"DESCARGADO OK: '{target_path}' ({size_kb} KB)."
                last_reason = reason

            # Si fallaron los mirrors iniciales (ej. 403 editorial), buscar mirrors extra en OpenAlex
            if "OpenAlex" not in meta.source:
                try:
                    oa_meta = self._query_openalex(client, normalized)
                except (httpx.HTTPError, ValueError):
                    oa_meta = None

                if oa_meta is not None:
                    for extra_url in oa_meta.pdf_urls:
                        if extra_url in tried_urls:
                            continue
                        tried_urls.append(extra_url)
                        pdf_bytes, reason = self._try_download_pdf_bytes(client, extra_url)
                        if pdf_bytes is not None:
                            target_path.write_bytes(pdf_bytes)
                            size_kb = max(1, len(pdf_bytes) // 1024)
                            return f"DESCARGADO OK: '{target_path}' ({size_kb} KB, vía mirror alternativo)."
                        last_reason = reason

            manual_hint = f" Ábrelo manualmente en: {meta.open_url}" if meta.open_url else ""
            if "no devolvió un PDF válido" in last_reason:
                return f"RECHAZADO: El enlace de '{normalized}' {last_reason}.{manual_hint}"
            return f"ERROR DE DESCARGA para '{normalized}': {last_reason}.{manual_hint}"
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

    def check_batch(self, raw_text: str) -> list["BatchItemResult"]:
        """Valida múltiples DOIs (texto libre o formato BibTeX .bib) y retorna resultados."""
        bib_entries, remaining_text = parse_bibtex_and_remainder(raw_text)
        plain_candidates = extract_candidates_from_text(remaining_text)

        results: list[BatchItemResult] = []
        seen_dois: set[str] = set()
        seen_no_doi_keys: set[str] = set()

        # 1. Procesar entradas BibTeX (.bib)
        for entry in bib_entries:
            if not entry.raw_doi:
                key_id = entry.cite_key.lower()
                if key_id in seen_no_doi_keys:
                    continue
                seen_no_doi_keys.add(key_id)
                results.append(
                    BatchItemResult(
                        raw_input=entry.cite_key,
                        normalized_doi="",
                        status="NO_DOI",
                        cite_key=entry.cite_key,
                        title=entry.title,
                        year=entry.year,
                        source="BibTeX",
                        detail=(
                            f"SIN DOI EN .BIB: La referencia '{entry.cite_key}' "
                            f"(@{entry.entry_type}) no tiene campo doi."
                        ),
                    )
                )
                continue

            normalized = normalize_doi(entry.raw_doi)
            dedup_key = (normalized or entry.raw_doi).lower()
            if dedup_key in seen_dois:
                continue
            seen_dois.add(dedup_key)

            msg = self.check_open_access(entry.raw_doi)
            meta = self._verified_cache.get(normalized) if normalized else None
            status = _classify_check_message(normalized, msg)

            results.append(
                BatchItemResult(
                    raw_input=entry.raw_doi,
                    normalized_doi=normalized or "",
                    status=status,
                    cite_key=entry.cite_key,
                    title=(meta.title if meta and meta.title != "Sin título" else entry.title) or (meta.title if meta else ""),
                    year=(meta.year if meta and meta.year != "sin_anio" else entry.year) or (meta.year if meta else ""),
                    license_name=meta.license_name if meta else "",
                    source=meta.source if meta else "BibTeX",
                    detail=msg,
                    open_url=meta.open_url if meta else "",
                )
            )

        # 2. Procesar DOIs sueltos en texto plano / CSV
        for raw in plain_candidates:
            normalized = normalize_doi(raw)
            dedup_key = (normalized or raw).lower()
            if dedup_key in seen_dois:
                continue
            seen_dois.add(dedup_key)

            msg = self.check_open_access(raw)
            meta = self._verified_cache.get(normalized) if normalized else None
            status = _classify_check_message(normalized, msg)

            results.append(
                BatchItemResult(
                    raw_input=raw,
                    normalized_doi=normalized or "",
                    status=status,
                    title=meta.title if meta else "",
                    year=meta.year if meta else "",
                    license_name=meta.license_name if meta else "",
                    source=meta.source if meta else "",
                    detail=msg,
                    open_url=meta.open_url if meta else "",
                )
            )
        return results

    def download_batch(
        self,
        dois: list[str],
        confirm_download: bool = False,
        cite_keys_by_doi: dict[str, str] | None = None,
    ) -> list["BatchItemResult"]:
        """Descarga un lote de DOIs previamente confirmados y retorna el resumen exacto."""
        key_map = cite_keys_by_doi or {}
        results: list[BatchItemResult] = []
        for raw in dois:
            normalized = normalize_doi(raw) or raw
            meta = self._verified_cache.get(normalized)
            msg = self.download_open_access_pdf(normalized, confirm_download=confirm_download)

            file_path = ""
            if msg.startswith("DESCARGADO OK:"):
                status = "DOWNLOADED"
                file_path = msg.split("'", 2)[1] if "'" in msg else ""
            elif msg.startswith("OMITIDO (ya existe):"):
                status = "SKIPPED_EXISTS"
                file_path = msg.split("'", 2)[1] if "'" in msg else ""
            elif msg.startswith("BLOQUEADO POR SEGURIDAD"):
                status = "BLOCKED"
            elif meta and meta.is_oa and meta.open_url:
                status = "MANUAL_BROWSER"
            else:
                status = "ERROR"

            results.append(
                BatchItemResult(
                    raw_input=raw,
                    normalized_doi=normalized,
                    status=status,
                    cite_key=key_map.get(normalized, ""),
                    title=meta.title if meta else "",
                    year=meta.year if meta else "",
                    license_name=meta.license_name if meta else "",
                    source=meta.source if meta else "",
                    detail=msg,
                    file_path=file_path,
                    open_url=meta.open_url if meta else "",
                )
            )
        return results


def _classify_check_message(normalized: str | None, msg: str) -> str:
    if not normalized:
        return "INVALID"
    if msg.startswith("OPEN ACCESS DISPONIBLE"):
        return "OPEN_ACCESS"
    if msg.startswith("OPEN ACCESS SOLO WEB"):
        return "OA_WEB_ONLY"
    if msg.startswith("NO OPEN ACCESS"):
        return "CLOSED"
    if msg.startswith("NO ENCONTRADO"):
        return "NOT_FOUND"
    return "ERROR"


@dataclass
class BibEntry:
    """Entrada extraída de un archivo BibTeX (.bib)."""

    entry_type: str
    cite_key: str
    raw_doi: str = ""
    title: str = ""
    year: str = ""


@dataclass
class BatchItemResult:
    """Resultado estructurado de un DOI o referencia BibTeX dentro de un lote."""

    raw_input: str
    normalized_doi: str
    status: str
    cite_key: str = ""
    title: str = ""
    year: str = ""
    license_name: str = ""
    source: str = ""
    detail: str = ""
    file_path: str = ""
    open_url: str = ""


_BIB_HEADER_RE = re.compile(r"@([A-Za-z]+)\s*\{")
_BIB_FIELD_RE = re.compile(r"([A-Za-z0-9_:-]+)\s*=\s*")


def _clean_bib_value(val: str) -> str:
    """Limpia saltos de línea y llaves externas redundantes de un campo BibTeX."""
    collapsed = re.sub(r"\s+", " ", val).strip()
    while len(collapsed) >= 2 and collapsed.startswith("{") and collapsed.endswith("}"):
        collapsed = collapsed[1:-1].strip()
    return collapsed


def _parse_bib_fields(body: str) -> dict[str, str]:
    """Extrae campos clave=valor respetando llaves anidadas de LaTeX."""
    fields: dict[str, str] = {}
    pos = 0
    length = len(body)

    while pos < length:
        match = _BIB_FIELD_RE.search(body, pos)
        if not match:
            break
        field_name = match.group(1).strip().lower()
        idx = match.end()
        if idx >= length:
            break

        char = body[idx]
        if char == "{":
            depth = 1
            start = idx + 1
            idx += 1
            while idx < length and depth > 0:
                if body[idx] == "{":
                    depth += 1
                elif body[idx] == "}":
                    depth -= 1
                idx += 1
            raw_val = body[start : idx - 1] if depth == 0 else body[start:idx]
            pos = idx
        elif char == '"':
            start = idx + 1
            idx += 1
            while idx < length:
                if body[idx] == '"' and body[idx - 1] != "\\":
                    break
                idx += 1
            raw_val = body[start:idx]
            pos = idx + 1
        else:
            start = idx
            while idx < length and body[idx] not in ",\r\n":
                idx += 1
            raw_val = body[start:idx]
            pos = idx + 1

        fields[field_name] = _clean_bib_value(raw_val)

    return fields


def parse_bibtex_and_remainder(raw_text: str) -> tuple[list[BibEntry], str]:
    """Extrae entradas BibTeX (@article{...}, @book{...}, etc.) y devuelve el texto restante."""
    if not raw_text or "@" not in raw_text:
        return [], raw_text or ""

    uncommented = "\n".join(
        line for line in raw_text.splitlines() if not line.lstrip().startswith("%")
    )

    entries: list[BibEntry] = []
    consumed_spans: list[tuple[int, int]] = []
    search_pos = 0
    length = len(uncommented)

    while search_pos < length:
        match = _BIB_HEADER_RE.search(uncommented, search_pos)
        if not match:
            break

        entry_type = match.group(1).lower()
        brace_start = match.end() - 1
        idx = match.end()
        depth = 1
        while idx < length and depth > 0:
            if uncommented[idx] == "{":
                depth += 1
            elif uncommented[idx] == "}":
                depth -= 1
            idx += 1

        if depth != 0:
            break

        consumed_spans.append((match.start(), idx))
        search_pos = idx

        if entry_type in {"comment", "preamble", "string"}:
            continue

        inner = uncommented[brace_start + 1 : idx - 1].strip()
        comma_pos = inner.find(",")
        if comma_pos == -1:
            continue

        cite_key = inner[:comma_pos].strip()
        fields_body = inner[comma_pos + 1 :]
        fields = _parse_bib_fields(fields_body)

        entries.append(
            BibEntry(
                entry_type=entry_type,
                cite_key=cite_key,
                raw_doi=fields.get("doi", "").strip(),
                title=fields.get("title", "").strip(),
                year=fields.get("year", "").strip(),
            )
        )

    if not consumed_spans:
        return [], raw_text

    remainder_parts: list[str] = []
    prev_end = 0
    for start, end in consumed_spans:
        remainder_parts.append(uncommented[prev_end:start])
        prev_end = end
    remainder_parts.append(uncommented[prev_end:])
    return entries, "\n".join(remainder_parts)


def extract_candidates_from_text(raw_text: str) -> list[str]:
    """Separa entradas de DOIs desde texto libre (saltos de línea, comas, espacios) sin duplicados."""
    if not raw_text:
        return []
    tokens = re.split(r"[\s,;]+", raw_text.strip())
    seen: set[str] = set()
    candidates: list[str] = []
    for token in tokens:
        cleaned = token.strip()
        if not cleaned:
            continue
        key = (normalize_doi(cleaned) or cleaned).lower()
        if key not in seen:
            seen.add(key)
            candidates.append(cleaned)
    return candidates


def summarize_batch_results(results: list[BatchItemResult]) -> dict[str, int]:
    """Calcula conteos exactos por estado en código Python."""
    counts: dict[str, int] = {
        "total": len(results),
        "OPEN_ACCESS": 0,
        "OA_WEB_ONLY": 0,
        "CLOSED": 0,
        "NOT_FOUND": 0,
        "NO_DOI": 0,
        "INVALID": 0,
        "DOWNLOADED": 0,
        "SKIPPED_EXISTS": 0,
        "MANUAL_BROWSER": 0,
        "BLOCKED": 0,
        "ERROR": 0,
    }
    for item in results:
        counts[item.status] = counts.get(item.status, 0) + 1
    return counts


def save_batch_report_csv(results: list[BatchItemResult], output_dir: Path) -> Path:
    """Guarda un reporte CSV en output_dir con el resumen de qué se pudo y qué no."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = (output_dir / f"resumen_lote_{stamp}.csv").resolve()
    if not report_path.is_relative_to(output_dir.resolve()):
        raise ValueError("Ruta de reporte inválida fuera de la carpeta de salida.")

    with report_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "clave_latex",
                "doi",
                "estado",
                "enlace_oa",
                "titulo",
                "anio",
                "licencia",
                "fuente",
                "archivo",
                "detalle",
            ]
        )
        for item in results:
            writer.writerow(
                [
                    item.cite_key,
                    item.normalized_doi or ("" if item.status == "NO_DOI" else item.raw_input),
                    item.status,
                    item.open_url,
                    item.title,
                    item.year,
                    item.license_name,
                    item.source,
                    item.file_path,
                    item.detail,
                ]
            )
    return report_path
