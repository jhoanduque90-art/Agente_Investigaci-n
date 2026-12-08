"""Interfaz web local (Streamlit) para validar y descargar lotes de DOIs o archivos .bib (LaTeX)."""

from __future__ import annotations

import streamlit as st

from src.agente_investigacion.config import load_settings
from src.agente_investigacion.doi_tools import (
    BatchItemResult,
    ResearchToolkit,
    save_batch_report_csv,
    summarize_batch_results,
)

STATUS_LABELS = {
    "OPEN_ACCESS": "✅ Open Access (PDF)",
    "OA_WEB_ONLY": "🌐 OA solo web",
    "CLOSED": "🔒 Cerrado (No OA)",
    "NOT_FOUND": "❓ No encontrado",
    "NO_DOI": "📄 Sin DOI en .bib",
    "INVALID": "⚠️ DOI inválido",
    "DOWNLOADED": "📥 Descargado",
    "SKIPPED_EXISTS": "⏭️ Ya existía",
    "MANUAL_BROWSER": "🌐 Abrir en navegador (403/Web)",
    "BLOCKED": "🛑 Bloqueado",
    "ERROR": "❌ Error",
}


def _results_to_rows(results: list[BatchItemResult]) -> list[dict[str, str | None]]:
    return [
        {
            "Clave LaTeX": r.cite_key or "-",
            "DOI": r.normalized_doi or ("-" if r.status == "NO_DOI" else r.raw_input),
            "Estado": STATUS_LABELS.get(r.status, r.status),
            "Enlace OA": r.open_url or None,
            "Título": r.title or "-",
            "Año": r.year or "-",
            "Licencia": r.license_name or "-",
            "Fuente": r.source or "-",
            "Detalle": r.detail,
        }
        for r in results
    ]


def _render_table(results: list[BatchItemResult]) -> None:
    st.dataframe(
        _results_to_rows(results),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Enlace OA": st.column_config.LinkColumn(
                "Enlace OA",
                help="Enlace legal para abrir el artículo directamente en tu navegador",
                display_text="🔗 Abrir artículo",
            )
        },
    )


def _render_manual_browser_links(results: list[BatchItemResult]) -> None:
    manual_items = [
        r for r in results if r.status in {"MANUAL_BROWSER", "OA_WEB_ONLY"} and r.open_url
    ]
    if not manual_items:
        return

    with st.expander(
        f"🌐 Artículos Open Access para abrir en tu navegador ({len(manual_items)}) — clic para ver enlaces",
        expanded=True,
    ):
        st.caption(
            "Estos artículos son Open Access legales, pero solo tienen visor web o la editorial "
            "bloquea descargas desde scripts (`403`). Haz clic para abrirlos en tu navegador:"
        )
        for item in manual_items:
            label_key = f"`{item.cite_key}` · " if item.cite_key else ""
            title = item.title or item.normalized_doi
            year = f" ({item.year})" if item.year and item.year != "sin_anio" else ""
            reason = "visor web" if item.status == "OA_WEB_ONLY" else "protección anti-bot editorial"
            st.markdown(f"- {label_key}[**{title}**{year}]({item.open_url}) — *{reason}*")


def main() -> None:
    st.set_page_config(
        page_title="Asistente de Investigación · Open Access",
        page_icon="📚",
        layout="wide",
    )

    settings = load_settings()

    if "toolkit" not in st.session_state:
        st.session_state.toolkit = ResearchToolkit(
            output_dir=settings.output_dir,
            unpaywall_email=settings.unpaywall_email,
            timeout_seconds=settings.http_timeout_seconds,
        )
    if "validation_results" not in st.session_state:
        st.session_state.validation_results = []
    if "final_results" not in st.session_state:
        st.session_state.final_results = []
    if "report_csv_path" not in st.session_state:
        st.session_state.report_csv_path = None

    toolkit: ResearchToolkit = st.session_state.toolkit

    st.title("📚 Asistente de Investigación (DOIs y BibTeX `.bib`)")
    st.caption(f"Carpeta de salida: `{settings.output_dir}` · Fuentes legales: Unpaywall y OpenAlex")

    if not settings.unpaywall_email or settings.unpaywall_email == "tu_correo@ejemplo.com":
        st.warning(
            "Configura `UNPAYWALL_EMAIL` con tu correo real en `.env` para habilitar Unpaywall."
        )

    col_text, col_file = st.columns([2, 1])
    with col_text:
        pasted_text = st.text_area(
            "Pega DOIs sueltos o entradas BibTeX (`@article{...}`):",
            height=160,
            placeholder="10.1371/journal.pone.0000001\n@article{ejemplo2024, title={...}, doi={10.1016/...}}",
        )
    with col_file:
        uploaded = st.file_uploader(
            "O sube tu archivo `.bib` (LaTeX), `.txt` o `.csv`:",
            type=["bib", "txt", "csv"],
        )
        file_text = ""
        if uploaded is not None:
            file_text = uploaded.getvalue().decode("utf-8", errors="ignore")
            st.info(f"Archivo cargado: `{uploaded.name}`")

    combined_input = "\n".join(part for part in [pasted_text, file_text] if part.strip())

    if st.button("1. Validar Open Access", type="primary", disabled=not combined_input.strip()):
        with st.spinner("Analizando referencias y consultando Unpaywall / OpenAlex..."):
            st.session_state.validation_results = toolkit.check_batch(combined_input)
            st.session_state.final_results = []
            st.session_state.report_csv_path = None
            toolkit.revoke_all_confirmations()

    validation_results: list[BatchItemResult] = st.session_state.validation_results
    if validation_results:
        counts = summarize_batch_results(validation_results)
        st.subheader("Resultado de validación")
        m1, m2, m3, m4, m5 = st.columns(5)
        m1.metric("Total referencias", counts["total"])
        m2.metric("OA con PDF directo", counts["OPEN_ACCESS"])
        m3.metric("OA solo web", counts["OA_WEB_ONLY"])
        m4.metric("Cerrados (No OA)", counts["CLOSED"])
        m5.metric(
            "Sin DOI / Otros",
            counts["NO_DOI"] + counts["INVALID"] + counts["NOT_FOUND"] + counts["ERROR"],
        )

        _render_table(validation_results)

        oa_dois = [r.normalized_doi for r in validation_results if r.status == "OPEN_ACCESS"]
        if oa_dois:
            st.info(
                f"Se encontraron **{len(oa_dois)}** artículos con enlace PDF directo listos para descargar "
                f"(más **{counts['OA_WEB_ONLY']}** en visor web). Confirma para descargar los PDFs."
            )
            if st.button(f"2. Confirmar y descargar ({len(oa_dois)} PDFs)", type="primary"):
                with st.spinner("Descargando PDFs verificados (probando repositorios alternativos si hay bloqueo 403)..."):
                    cite_map = {
                        r.normalized_doi: r.cite_key
                        for r in validation_results
                        if r.normalized_doi
                    }
                    toolkit.grant_download_confirmation(oa_dois)
                    download_results = toolkit.download_batch(
                        oa_dois, confirm_download=True, cite_keys_by_doi=cite_map
                    )
                    toolkit.revoke_all_confirmations()

                    by_doi = {r.normalized_doi: r for r in download_results}
                    merged: list[BatchItemResult] = []
                    for item in validation_results:
                        if item.normalized_doi and item.normalized_doi in by_doi:
                            merged.append(by_doi[item.normalized_doi])
                        else:
                            merged.append(item)

                    st.session_state.final_results = merged
                    st.session_state.report_csv_path = save_batch_report_csv(
                        merged, settings.output_dir
                    )
        elif counts["OA_WEB_ONLY"] > 0:
            st.info("No hay enlaces a PDF directo, pero tienes artículos Open Access disponibles en visor web:")
            _render_manual_browser_links(validation_results)
        else:
            st.warning("Ninguna de las referencias ingresadas tiene versión Open Access disponible.")

    final_results: list[BatchItemResult] = st.session_state.final_results
    if final_results:
        final_counts = summarize_batch_results(final_results)
        st.subheader("Resumen final del lote")
        f1, f2, f3, f4, f5 = st.columns(5)
        f1.metric("Descargados ahora", final_counts["DOWNLOADED"])
        f2.metric("Ya existían", final_counts["SKIPPED_EXISTS"])
        f3.metric(
            "Abrir en navegador (OA)",
            final_counts["MANUAL_BROWSER"] + final_counts["OA_WEB_ONLY"],
        )
        f4.metric("Cerrados / No encontrados", final_counts["CLOSED"] + final_counts["NOT_FOUND"])
        f5.metric(
            "Sin DOI / Inválidos",
            final_counts["NO_DOI"] + final_counts["INVALID"] + final_counts["ERROR"],
        )

        _render_manual_browser_links(final_results)
        _render_table(final_results)

        report_path = st.session_state.report_csv_path
        if report_path and report_path.exists():
            st.success(f"Reporte guardado en `{report_path}`")
            st.download_button(
                label="Descargar resumen en CSV",
                data=report_path.read_bytes(),
                file_name=report_path.name,
                mime="text/csv",
            )


if __name__ == "__main__":
    main()
