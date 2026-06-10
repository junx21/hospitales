from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ietp import calculate_ietp, explain_patient, find_similar_patients


DATA_DIR = Path("data")
SAMPLE_FILE = DATA_DIR / "pacientes_sinteticos_sample.csv"

COLUMN_ALIASES = {
    "id": "paciente_id",
    "id_paciente": "paciente_id",
    "paciente": "paciente_id",
    "patient_id": "paciente_id",
    "genero": "sexo",
    "comunidad_autonoma": "comunidad",
    "ccaa": "comunidad",
    "municipio": "localidad",
    "hospital": "centro",
    "centro_hospitalario": "centro",
    "sintoma": "sintomas",
    "sintomas_principales": "sintomas",
    "severidad": "gravedad",
    "fibrosis": "gravedad",
    "avance": "progresion",
    "progresion_enfermedad": "progresion",
    "hospitalizaciones": "hospitalizaciones_12m",
    "reingresos_12m": "hospitalizaciones_12m",
    "dias_demora": "demora_dias",
    "demora": "demora_dias",
    "espera_dias": "demora_dias",
    "beneficio": "beneficio_esperado",
    "coste": "coste_estimado",
    "vulnerabilidad": "vulnerabilidad_social",
    "vulnerabilidad_socioeconomica": "vulnerabilidad_social",
    "rural": "ruralidad",
    "distancia": "distancia_km",
}

NUMERIC_COLUMNS = [
    "edad",
    "gravedad",
    "progresion",
    "hospitalizaciones_12m",
    "demora_dias",
    "biomarcadores",
    "adherencia",
    "beneficio_esperado",
    "coste_estimado",
    "visitas_previstas",
    "vulnerabilidad_social",
    "ruralidad",
    "distancia_km",
]


st.set_page_config(
    page_title="Equidad 4.0",
    page_icon="",
    layout="wide",
    initial_sidebar_state="expanded",
)


def slugify_column(name: object) -> str:
    clean = str(name).strip().lower()
    clean = (
        clean.replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("ñ", "n")
    )
    clean = re.sub(r"[^a-z0-9]+", "_", clean).strip("_")
    return COLUMN_ALIASES.get(clean, clean)


def read_data_file(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        sheets = pd.read_excel(path, sheet_name=None)
        frames = []
        for sheet_name, sheet in sheets.items():
            sheet = sheet.copy()
            sheet["origen_hoja"] = sheet_name
            frames.append(sheet)
        df = pd.concat(frames, ignore_index=True)
    else:
        df = pd.read_csv(path)
    df["origen_archivo"] = path.name
    return df


def normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [slugify_column(col) for col in out.columns]
    out = out.loc[:, ~out.columns.duplicated()]

    for col in NUMERIC_COLUMNS:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")

    if "paciente_id" not in out.columns:
        out["paciente_id"] = [f"P{idx + 1:04d}" for idx in range(len(out))]
    if "sintomas" not in out.columns:
        symptom_like = [col for col in out.columns if "sintom" in col]
        out["sintomas"] = out[symptom_like].astype(str).agg(", ".join, axis=1) if symptom_like else ""

    for col in ["comunidad", "provincia", "localidad", "centro", "sexo"]:
        if col not in out.columns:
            out[col] = "No informado"
        out[col] = out[col].fillna("No informado").astype(str)

    return out


@st.cache_data(show_spinner=False)
def load_all_data() -> tuple[pd.DataFrame, list[str]]:
    DATA_DIR.mkdir(exist_ok=True)
    files = sorted(
        path
        for path in DATA_DIR.iterdir()
        if path.suffix.lower() in {".xlsx", ".xls", ".csv"} and not path.name.startswith("~$")
    )
    if not files and SAMPLE_FILE.exists():
        files = [SAMPLE_FILE]

    frames = []
    loaded_files = []
    for path in files:
        try:
            frames.append(read_data_file(path))
            loaded_files.append(path.name)
        except Exception as exc:
            st.warning(f"No se pudo cargar {path.name}: {exc}")

    if not frames:
        return pd.DataFrame(), []
    return normalize_dataframe(pd.concat(frames, ignore_index=True)), loaded_files


def multiselect_filter(label: str, df: pd.DataFrame, column: str) -> list[str]:
    options = sorted(df[column].dropna().astype(str).unique()) if column in df.columns else []
    return st.sidebar.multiselect(label, options=options)


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    filtered = df.copy()
    selected_territories = multiselect_filter("Comunidad", filtered, "comunidad")
    selected_provinces = multiselect_filter("Provincia", filtered, "provincia")
    selected_centers = multiselect_filter("Centro", filtered, "centro")
    selected_sex = multiselect_filter("Sexo", filtered, "sexo")

    for column, values in [
        ("comunidad", selected_territories),
        ("provincia", selected_provinces),
        ("centro", selected_centers),
        ("sexo", selected_sex),
    ]:
        if values:
            filtered = filtered[filtered[column].astype(str).isin(values)]

    if "edad" in filtered.columns and filtered["edad"].notna().any():
        min_age = int(filtered["edad"].min())
        max_age = int(filtered["edad"].max())
        age_range = st.sidebar.slider("Edad", min_age, max_age, (min_age, max_age))
        filtered = filtered[filtered["edad"].between(age_range[0], age_range[1], inclusive="both")]

    ietp_range = st.sidebar.slider("IET-P", 0, 100, (0, 100))
    filtered = filtered[filtered["IETP"].between(ietp_range[0], ietp_range[1], inclusive="both")]
    return filtered


def metric_cards(df: pd.DataFrame) -> None:
    prioritized = (df["IETP"] >= 75).sum()
    high_vulnerability = (df["IS"] >= 70).sum()
    mean_delay = df["demora_dias"].mean() if "demora_dias" in df.columns else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Pacientes", f"{len(df):,}".replace(",", "."))
    col2.metric("IET-P medio", f"{df['IETP'].mean():.1f}" if len(df) else "0.0")
    col3.metric("Comite prioritario", f"{prioritized}")
    col4.metric("Vulnerabilidad alta", f"{high_vulnerability}", help="Pacientes con IS >= 70")
    st.caption(f"Demora media observada: {mean_delay:.1f} dias")


def cohort_view(df: pd.DataFrame) -> None:
    metric_cards(df)
    left, right = st.columns([1.25, 1])

    with left:
        st.subheader("Cohorte priorizada")
        display_cols = [
            "paciente_id",
            "edad",
            "sexo",
            "comunidad",
            "localidad",
            "centro",
            "sintomas",
            "IETP",
            "ruta_recomendada",
        ]
        available = [col for col in display_cols if col in df.columns]
        st.dataframe(
            df.sort_values("IETP", ascending=False)[available],
            use_container_width=True,
            hide_index=True,
        )

    with right:
        st.subheader("Distribucion del indice")
        fig = px.histogram(df, x="IETP", nbins=12, color="ruta_recomendada")
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=30, b=10), legend_title_text="")
        st.plotly_chart(fig, use_container_width=True)


def territory_view(df: pd.DataFrame) -> None:
    st.subheader("Diferencias de acceso y vulnerabilidad")
    group_options = [col for col in ["comunidad", "provincia", "localidad", "centro"] if col in df.columns]
    group_col = st.selectbox("Agrupar por", group_options)

    summary = (
        df.groupby(group_col, dropna=False)
        .agg(
            pacientes=("paciente_id", "count"),
            ietp_medio=("IETP", "mean"),
            necesidad_clinica=("IC", "mean"),
            vulnerabilidad=("IS", "mean"),
            demora_media=("demora_dias", "mean") if "demora_dias" in df.columns else ("IETP", "mean"),
        )
        .reset_index()
        .sort_values("ietp_medio", ascending=False)
    )

    fig = px.scatter(
        summary,
        x="vulnerabilidad",
        y="ietp_medio",
        size="pacientes",
        color="demora_media",
        hover_name=group_col,
        labels={
            "vulnerabilidad": "IS medio",
            "ietp_medio": "IET-P medio",
            "demora_media": "Demora media",
        },
    )
    fig.update_layout(height=430, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(summary.round(1), use_container_width=True, hide_index=True)


def similar_patients_view(df: pd.DataFrame) -> None:
    st.subheader("Pacientes de distintas localidades con sintomas compartidos")
    min_shared = st.slider("Sintomas compartidos minimos", 1, 5, 2)
    pairs = find_similar_patients(df, min_shared_symptoms=min_shared, max_pairs=200)

    if pairs.empty:
        st.info("No se han encontrado parejas con esos criterios.")
        return

    st.dataframe(pairs, use_container_width=True, hide_index=True)
    st.caption(
        "La similitud solo compara texto de sintomas. Sirve para detectar casos a revisar, no equivalencias clinicas."
    )


def patient_view(df: pd.DataFrame) -> None:
    st.subheader("Explicabilidad por paciente")
    ordered = df.sort_values("IETP", ascending=False)
    patient_id = st.selectbox("Paciente", ordered["paciente_id"].astype(str).tolist())
    row = ordered[ordered["paciente_id"].astype(str) == patient_id].iloc[0]
    explanation = explain_patient(row)

    left, right = st.columns([1, 1])
    with left:
        st.metric("IET-P", f"{row['IETP']:.1f}", row["ruta_recomendada"])
        facts = {
            "Territorio": f"{row.get('localidad', 'No informado')} - {row.get('comunidad', 'No informado')}",
            "Centro": row.get("centro", "No informado"),
            "Sintomas": row.get("sintomas", "No informado"),
            "Demora": f"{row.get('demora_dias', 0):.0f} dias" if pd.notna(row.get("demora_dias", None)) else "No informado",
        }
        st.json(facts, expanded=True)

    with right:
        fig = px.bar(
            explanation,
            x="contribucion",
            y="factor",
            orientation="h",
            text="contribucion",
            labels={"contribucion": "Puntos aportados", "factor": ""},
        )
        fig.update_traces(texttemplate="%{text:.1f}", textposition="outside")
        fig.update_layout(height=320, margin=dict(l=10, r=30, t=20, b=10))
        st.plotly_chart(fig, use_container_width=True)

    st.dataframe(explanation.round(2), use_container_width=True, hide_index=True)


def model_view() -> None:
    st.subheader("Modelo de priorizacion")
    st.markdown(
        """
        El IET-P combina necesidad clinica, beneficio esperado, sostenibilidad e inequidad social/territorial.
        La recomendacion es una ruta para revision humana, no una decision clinica automatica.

        `IETP = 0.40*IC + 0.30*IBE + 0.10*IE + 0.20*IS + corrector_equidad`

        Umbrales: 75 comite prioritario, 60 valoracion preferente, 40 seguimiento estrecho.
        """
    )


def main() -> None:
    st.title("Equidad 4.0")
    st.caption("Dashboard docente de equidad terapeutica con datos sinteticos")

    raw, loaded_files = load_all_data()
    if raw.empty:
        st.error("No hay datos cargables en data/. Anade un Excel, XLS o CSV para iniciar el dashboard.")
        return

    scored = calculate_ietp(raw)

    st.sidebar.header("Datos")
    st.sidebar.caption("Archivos cargados: " + ", ".join(loaded_files))
    st.sidebar.header("Filtros")
    filtered = apply_filters(scored)

    if filtered.empty:
        st.warning("Los filtros no devuelven pacientes.")
        return

    tabs = st.tabs(["Cohorte", "Equidad territorial", "Pacientes similares", "Paciente", "Modelo"])
    with tabs[0]:
        cohort_view(filtered)
    with tabs[1]:
        territory_view(filtered)
    with tabs[2]:
        similar_patients_view(filtered)
    with tabs[3]:
        patient_view(filtered)
    with tabs[4]:
        model_view()

    st.divider()
    st.caption(
        "Uso docente con datos sinteticos. No apto para diagnostico, decisiones clinicas reales ni validacion epidemiologica."
    )


if __name__ == "__main__":
    main()
