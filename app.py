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
    "OPEN_ACCESS": "✅ Open Access",
    "CLOSED": "🔒 Cerrado (No OA)",
    "NOT_FOUND": "❓ No encontrado",
    "NO_DOI": "📄 Sin DOI en .bib",
    "INVALID": "⚠️ DOI inválido",
    "DOWNLOADED": "📥 Descargado",
    "SKIPPED_EXISTS": "⏭️ Ya existía",
    "BLOCKED": "🛑 Bloqueado",
    "ERROR": "❌ Error",
}


def _results_to_rows(results: list[BatchItemResult]) -> list[dict[str, str]]:
    return [
        {
            "Clave LaTeX": r.cite_key or "-",
            "DOI": r.normalized_doi or ("-" if r.status == "NO_DOI" else r.raw_input),
            "Estado": STATUS_LABELS.get(r.status, r.status),
            "Título": r.title or "-",
            "Año": r.year or "-",
            "Licencia": r.license_name or "-",
            "Fuente": r.source or "-",
            "Detalle": r.detail,
        }
        for r in results
    ]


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
        m2.metric("Open Access disponibles", counts["OPEN_ACCESS"])
        m3.metric("Cerrados (No OA)", counts["CLOSED"])
        m4.metric("Sin DOI en .bib", counts["NO_DOI"])
        m5.metric("Inválidos / No encontrados", counts["INVALID"] + counts["NOT_FOUND"] + counts["ERROR"])

        st.dataframe(_results_to_rows(validation_results), use_container_width=True, hide_index=True)

        oa_dois = [r.normalized_doi for r in validation_results if r.status == "OPEN_ACCESS"]
        if oa_dois:
            st.info(
                f"Se encontraron **{len(oa_dois)}** artículos Open Access listos para descargar. "
                "Confirma para guardarlos en tu carpeta de salida."
            )
            if st.button(f"2. Confirmar y descargar ({len(oa_dois)} PDFs)", type="primary"):
                with st.spinner("Descargando PDFs verificados..."):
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
        else:
            st.warning("Ninguna de las referencias ingresadas tiene PDF Open Access disponible.")

    final_results: list[BatchItemResult] = st.session_state.final_results
    if final_results:
        final_counts = summarize_batch_results(final_results)
        st.subheader("Resumen final del lote")
        f1, f2, f3, f4, f5 = st.columns(5)
        f1.metric("Descargados ahora", final_counts["DOWNLOADED"])
        f2.metric("Ya existían", final_counts["SKIPPED_EXISTS"])
        f3.metric("Cerrados / No encontrados", final_counts["CLOSED"] + final_counts["NOT_FOUND"])
        f4.metric("Sin DOI en .bib", final_counts["NO_DOI"])
        f5.metric("Inválidos / Errores", final_counts["INVALID"] + final_counts["ERROR"])

        st.dataframe(_results_to_rows(final_results), use_container_width=True, hide_index=True)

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
