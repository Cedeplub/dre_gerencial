"""DRE Gerencial Interativo – Streamlit app."""
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

import database as db

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MESES_BR = ["", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun",
             "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def mes_br(d: date) -> str:
    """Returns month label in PT-BR, e.g. 'Jan/26'."""
    return f"{MESES_BR[d.month]}/{d.strftime('%y')}"


def mes_br_longo(d: date) -> str:
    """Returns month label in PT-BR with full year, e.g. 'Jan/2026'."""
    return f"{MESES_BR[d.month]}/{d.year}"

BLOCO2_ORDER = [
    "Despesas Administrativas",
    "Despesas Financeiras",
    "Receitas Financeiras",
    "Despesas Tributarias",
    "Receitas Diversas",
    "Recuperacao de Despesas",
    "Reversao de Provisoes",
    "Outras Despesas Operacionais",
    "Outras Receitas Operacionais",
]

BLOCO2_LABELS = {
    "Despesas Administrativas":    "(-) Despesas Administrativas",
    "Despesas Financeiras":        "(-) Despesas Financeiras",
    "Receitas Financeiras":        "(+) Receitas Financeiras",
    "Despesas Tributarias":        "(-) Despesas Tributárias",
    "Receitas Diversas":           "(+) Receitas Diversas",
    "Recuperacao de Despesas":     "(+) Recuperação de Despesas",
    "Reversao de Provisoes":       "(+) Reversão de Provisões",
    "Outras Despesas Operacionais": "(-) Outras Despesas Operacionais",
    "Outras Receitas Operacionais": "(+) Outras Receitas Operacionais",
}

# Nome deve corresponder exatamente ao campo `categoria` em seed_categ_contas_dre
BLOCO3_ORDER = [
    "Distribuição de Lucros",
]

BLOCO3_LABELS = {
    "Distribuição de Lucros": "(-) Distribuição de Lucros",
}

# ---------------------------------------------------------------------------
# Theme palettes (dark / light)
# ---------------------------------------------------------------------------

PALETTES = {
    "light": {
        "text":         "#1e293b",
        "text_muted":   "#64748b",
        "text_faint":   "#94a3b8",
        "card_bg":      "#ffffff",
        "card_border":  "#e2e8f0",
        "surface":      "#f1f5f9",
        "surface_soft": "#f8fafc",
        "df_subtotal":  "#e8ecf4",
        "divider":      "#e2e8f0",
        "shadow":       "rgba(15,23,42,.07)",
        "positivo":     "#15803d",
        "negativo":     "#dc2626",
        "accent":       "#1e3a5f",
        "accent_hover": "#1d4ed8",
        "op_grad":      "linear-gradient(135deg,#1e3a5f,#1d4ed8)",
        "op_shadow":    "rgba(30,58,95,.25)",
        "liq_grad":     "linear-gradient(135deg,#065f46,#059669)",
        "liq_shadow":   "rgba(6,78,59,.25)",
        "res_pos":      "#4ade80",
        "res_neg":      "#fca5a5",
    },
    "dark": {
        "text":         "#e2e8f0",
        "text_muted":   "#94a3b8",
        "text_faint":   "#64748b",
        "card_bg":      "#1e293b",
        "card_border":  "#334155",
        "surface":      "#334155",
        "surface_soft": "#1e293b",
        "df_subtotal":  "#334155",
        "divider":      "#334155",
        "shadow":       "rgba(0,0,0,.40)",
        "positivo":     "#4ade80",
        "negativo":     "#f87171",
        "accent":       "#3b82f6",
        "accent_hover": "#60a5fa",
        "op_grad":      "linear-gradient(135deg,#1e3a5f,#2563eb)",
        "op_shadow":    "rgba(0,0,0,.45)",
        "liq_grad":     "linear-gradient(135deg,#065f46,#10b981)",
        "liq_shadow":   "rgba(0,0,0,.45)",
        "res_pos":      "#86efac",
        "res_neg":      "#fca5a5",
    },
}


def get_palette() -> dict:
    """Returns the colour palette for the active Streamlit theme.

    Streamlit reruns the script when the user toggles the theme, so this is
    re-evaluated and the whole UI re-renders with the matching palette.
    """
    theme_type = "light"
    try:
        theme = st.context.theme
        if theme is not None and getattr(theme, "type", None):
            theme_type = theme.type
    except Exception:
        pass
    return PALETTES.get(theme_type, PALETTES["light"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def brl(value: float) -> str:
    """Format number as Brazilian Real string."""
    neg = value < 0
    s = f"{abs(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {s}" if neg else f"R$ {s}"


def pct_br(value: float) -> str:
    """Format a fraction (0.085 -> '8,5%') in PT-BR."""
    return f"{value * 100:.1f}%".replace(".", ",")


def color_span(value: float, p: dict, text: str | None = None) -> str:
    color = p["positivo"] if value >= 0 else p["negativo"]
    label = text if text is not None else brl(value)
    return f'<span style="color:{color};font-weight:600">{label}</span>'


def subtotal_row(label: str, value: float, p: dict) -> str:
    color = p["positivo"] if value >= 0 else p["negativo"]
    return (
        f'<tr style="background:{p["surface"]};font-weight:700;'
        f'border-top:2px solid {p["card_border"]}">'
        f'<td style="padding:8px 14px;color:{p["text"]}">{label}</td>'
        f'<td style="padding:8px 14px;text-align:right;color:{color}">{brl(value)}</td>'
        f"</tr>"
    )


def normal_row(label: str, value: float, p: dict) -> str:
    color = p["positivo"] if value >= 0 else p["negativo"]
    return (
        f'<tr style="border-bottom:1px solid {p["divider"]}">'
        f'<td style="padding:6px 14px;color:{p["text_muted"]}">{label}</td>'
        f'<td style="padding:6px 14px;text-align:right;color:{color}">{brl(value)}</td>'
        f"</tr>"
    )


def build_html_table(rows: list[str], p: dict) -> str:
    inner = "\n".join(rows)
    return (
        f'<table style="width:100%;border-collapse:collapse;font-size:14px;'
        f'border:1px solid {p["card_border"]};border-radius:10px;overflow:hidden">'
        f"{inner}"
        "</table>"
    )


def resultado_operacional(b1: dict, b2: dict) -> float:
    return b1["lucro_bruto"] + sum(b2.get(cat, 0) for cat in BLOCO2_ORDER)


def resultado_liquido(resultado_op: float, b2: dict) -> float:
    return resultado_op + sum(b2.get(cat, 0) for cat in BLOCO3_ORDER)


def inject_css(p: dict) -> None:
    st.markdown(
        f"""
<style>
#MainMenu, footer {{ visibility: hidden; }}
hr {{ border-color: {p["divider"]} !important; margin: 18px 0 !important; }}
.block-container {{ padding-top: 2.4rem; }}
.stTabs [data-baseweb="tab-list"] {{
    gap: 6px;
    border-bottom: 2px solid {p["divider"]};
}}
.stTabs [data-baseweb="tab"] {{
    border-radius: 10px 10px 0 0;
    padding: 10px 28px;
    font-weight: 600;
    font-size: 14px;
}}
.streamlit-expanderHeader, [data-testid="stExpander"] details summary {{
    font-weight: 600;
}}
[data-testid="stExpander"] details {{
    border-radius: 10px !important;
    border-color: {p["card_border"]} !important;
}}
.stButton > button[kind="primary"] {{
    background: {p["accent"]} !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 10px 28px !important;
    font-weight: 600 !important;
    box-shadow: 0 1px 3px {p["shadow"]} !important;
}}
.stButton > button[kind="primary"]:hover {{
    background: {p["accent_hover"]} !important;
}}
</style>
""",
        unsafe_allow_html=True,
    )


def section_header(title: str, p: dict, subtitle: str = "") -> None:
    sub = (
        f'<p style="margin:3px 0 0;font-size:12px;color:{p["text_muted"]}">{subtitle}</p>'
        if subtitle else ""
    )
    st.markdown(
        f'<div style="display:flex;align-items:flex-start;gap:12px;margin:22px 0 14px">'
        f'<div style="width:4px;min-height:24px;background:{p["accent"]};'
        f'border-radius:3px;margin-top:2px"></div>'
        f'<div><p style="margin:0;font-size:17px;font-weight:700;color:{p["text"]}">'
        f'{title}</p>{sub}</div></div>',
        unsafe_allow_html=True,
    )


def kpi_card(title: str, value: str, positive: bool, p: dict,
             neutral: bool = False) -> str:
    color = p["text"] if neutral else (p["positivo"] if positive else p["negativo"])
    return (
        f'<div style="background:{p["card_bg"]};border:1px solid {p["card_border"]};'
        f'border-radius:14px;padding:16px 18px;box-shadow:0 1px 3px {p["shadow"]};'
        f'height:100%">'
        f'<p style="margin:0 0 8px;font-size:11px;color:{p["text_muted"]};font-weight:600;'
        f'text-transform:uppercase;letter-spacing:.6px">{title}</p>'
        f'<p style="margin:0;font-size:21px;font-weight:800;color:{color};'
        f'line-height:1.2">{value}</p>'
        f'</div>'
    )


# ---------------------------------------------------------------------------
# Cached DB calls
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner="Consultando banco de dados…")
def load_bloco1(dt_ini: date, dt_fim: date):
    return db.fetch_bloco1(dt_ini, dt_fim)


@st.cache_data(ttl=300, show_spinner=False)
def load_bloco2(dt_ini: date, dt_fim: date):
    return db.fetch_bloco2(dt_ini, dt_fim)


@st.cache_data(ttl=300, show_spinner=False)
def load_drill(dt_ini: date, dt_fim: date, categoria: str):
    return db.fetch_drill_down(dt_ini, dt_fim, categoria)


@st.cache_data(ttl=300, show_spinner=False)
def load_bloco1_range(dt_ini: date, dt_fim: date):
    return db.fetch_bloco1_range(dt_ini, dt_fim)


@st.cache_data(ttl=300, show_spinner=False)
def load_bloco2_range(dt_ini: date, dt_fim: date):
    return db.fetch_bloco2_range(dt_ini, dt_fim)


@st.cache_data(ttl=300, show_spinner=False)
def load_custos(dt_ini: date, dt_fim: date):
    return db.fetch_custos(dt_ini, dt_fim)


# ---------------------------------------------------------------------------
# DRE Bloco 1 render
# ---------------------------------------------------------------------------

def render_bloco1(b1: dict, p: dict):
    rows = [
        normal_row("(+) Faturamento", b1["faturamento"], p),
        normal_row("(-) Devolução", -b1["devolucao"], p),
        subtotal_row("(=) Faturamento Líquido", b1["fat_liquido"], p),
        normal_row("(-) CMV", -b1["cmv"], p),
        normal_row("(+) CMV Devolução", b1["cmv_dev"], p),
        subtotal_row("(=) Lucro Bruto", b1["lucro_bruto"], p),
    ]
    st.markdown(build_html_table(rows, p), unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# DRE Bloco 2 render (with drill-down expanders)
# ---------------------------------------------------------------------------

def _render_drill_df(detail: list[dict], p: dict) -> None:
    df = pd.DataFrame(detail)
    pos, neg = p["positivo"], p["negativo"]
    styled = df.style.format({"Valor": brl}).map(
        lambda v: f"color:{pos if isinstance(v, (int, float)) and v >= 0 else neg}",
        subset=["Valor"],
    )
    st.dataframe(styled, width="stretch", hide_index=True)


def render_bloco2(b2: dict, dt_ini: date, dt_fim: date, resultado_op: float, p: dict):
    sem_dados = all(b2.get(cat, 0.0) == 0.0 for cat in BLOCO2_ORDER)
    if sem_dados:
        st.info(
            "Sem lançamentos de despesas/receitas no período selecionado. "
            "Os dados de contas a pagar estão disponíveis até Fevereiro/2026."
        )

    for cat in BLOCO2_ORDER:
        label = BLOCO2_LABELS[cat]
        value = b2.get(cat, 0.0)
        with st.expander(f"{label}: {brl(value)}", expanded=False):
            detail = load_drill(dt_ini, dt_fim, cat)
            if detail:
                _render_drill_df(detail, p)
            else:
                st.info("Sem lançamentos no período.")

    # Card: Total Despesas e Receitas Operacionais
    total_b2 = sum(b2.get(cat, 0.0) for cat in BLOCO2_ORDER)
    cor_total = p["positivo"] if total_b2 >= 0 else p["negativo"]
    st.markdown(
        f'<div style="background:{p["surface_soft"]};border:1px solid {p["card_border"]};'
        f'border-left:4px solid {cor_total};'
        f'padding:12px 18px;border-radius:10px;margin:12px 0 6px;font-size:14px;font-weight:700;'
        f'color:{p["text"]};box-shadow:0 1px 2px {p["shadow"]}">'
        f'Total Despesas e Receitas Operacionais: '
        f'<span style="color:{cor_total}">{brl(total_b2)}</span></div>',
        unsafe_allow_html=True,
    )

    # Resultado Operacional
    res_color = p["res_pos"] if resultado_op >= 0 else p["res_neg"]
    st.markdown(
        f'<div style="background:{p["op_grad"]};color:white;'
        f'padding:14px 18px;border-radius:12px;margin-top:6px;font-size:16px;font-weight:700;'
        f'box-shadow:0 2px 8px {p["op_shadow"]}">'
        f'(=) Resultado Operacional: '
        f'<span style="color:{res_color}">{brl(resultado_op)}</span></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# DRE Bloco 3 – Distribuição de Lucros → Resultado Líquido
# ---------------------------------------------------------------------------

def render_bloco3(b2: dict, dt_ini: date, dt_fim: date, resultado_liq: float, p: dict):
    for cat in BLOCO3_ORDER:
        label = BLOCO3_LABELS[cat]
        value = b2.get(cat, 0.0)
        with st.expander(f"{label}: {brl(value)}", expanded=False):
            detail = load_drill(dt_ini, dt_fim, cat)
            if detail:
                _render_drill_df(detail, p)
            else:
                st.info("Sem lançamentos no período.")

    res_color = p["res_pos"] if resultado_liq >= 0 else p["res_neg"]
    st.markdown(
        f'<div style="background:{p["liq_grad"]};color:white;'
        f'padding:14px 18px;border-radius:12px;margin-top:6px;font-size:16px;font-weight:700;'
        f'box-shadow:0 2px 8px {p["liq_shadow"]}">'
        f'(=) Resultado Líquido: '
        f'<span style="color:{res_color}">{brl(resultado_liq)}</span></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Page 1 – Mês Atual
# ---------------------------------------------------------------------------

def page_mes_atual(p: dict):
    today = date.today()
    dt_ini = date(today.year, today.month, 1)
    dt_fim = today

    st.markdown(
        f'<p style="font-size:15px;color:{p["text_muted"]};font-weight:500;margin-bottom:4px">'
        f'Período: {dt_ini.strftime("%d/%m/%Y")} a {dt_fim.strftime("%d/%m/%Y")}'
        f'</p>',
        unsafe_allow_html=True,
    )

    try:
        b1 = load_bloco1(dt_ini, dt_fim)
        b2 = load_bloco2(dt_ini, dt_fim)
    except Exception as e:
        import traceback
        st.error(f"Erro ao consultar o banco de dados: {e}")
        with st.expander("Detalhes do erro"):
            st.code(traceback.format_exc())
        return

    res_op = resultado_operacional(b1, b2)
    res_liq = resultado_liquido(res_op, b2)

    # --- KPIs
    total_despesas = sum(b2.get(cat, 0.0) for cat in BLOCO2_ORDER)
    col1, col2, col3, col4, col5 = st.columns(5, gap="medium")
    col1.markdown(kpi_card("Faturamento", brl(b1["faturamento"]), b1["faturamento"] >= 0, p), unsafe_allow_html=True)
    col2.markdown(kpi_card("Lucro Bruto", brl(b1["lucro_bruto"]), b1["lucro_bruto"] >= 0, p), unsafe_allow_html=True)
    col3.markdown(kpi_card("Total Desp. e Receitas", brl(total_despesas), total_despesas >= 0, p), unsafe_allow_html=True)
    col4.markdown(kpi_card("Resultado Operacional", brl(res_op), res_op >= 0, p), unsafe_allow_html=True)
    col5.markdown(kpi_card("Resultado Líquido", brl(res_liq), res_liq >= 0, p), unsafe_allow_html=True)

    st.divider()

    # --- Bloco 1
    section_header("Resultado Bruto", p)
    render_bloco1(b1, p)

    st.divider()

    # --- Bloco 2
    section_header("Despesas e Receitas Operacionais", p,
                   "Clique em cada linha para ver o detalhamento por conta")
    render_bloco2(b2, dt_ini, dt_fim, res_op, p)

    st.divider()

    # --- Bloco 3
    section_header("Distribuição de Lucros", p,
                   "Clique em cada linha para ver o detalhamento por conta")
    render_bloco3(b2, dt_ini, dt_fim, res_liq, p)


# ---------------------------------------------------------------------------
# Page 2 – Histórico
# ---------------------------------------------------------------------------

def page_historico(p: dict):
    section_header("Histórico por Período", p)

    col1, col2 = st.columns(2)
    with col1:
        start_month = st.selectbox("Mês inicial", list(range(1, 13)),
                                   index=0, format_func=lambda m: MESES_BR[m])
        start_year = st.number_input("Ano inicial", min_value=2018, max_value=2030,
                                     value=date.today().year, step=1)
    with col2:
        end_month = st.selectbox("Mês final", list(range(1, 13)),
                                 index=date.today().month - 1,
                                 format_func=lambda m: MESES_BR[m])
        end_year = st.number_input("Ano final", min_value=2018, max_value=2030,
                                   value=date.today().year, step=1)

    dt_start = date(int(start_year), start_month, 1)
    dt_end = date(int(end_year), end_month, 1)

    if dt_start > dt_end:
        st.warning("Período inicial deve ser anterior ao período final.")
        return

    months = db.month_range(dt_start, dt_end)
    if len(months) > 24:
        st.warning("Selecione no máximo 24 meses para melhor visualização.")
        return

    if st.button("🔍 Carregar DRE Histórico", type="primary"):
        st.session_state["hist_months"] = months

    if "hist_months" in st.session_state:
        _render_historico(st.session_state["hist_months"], p)


_B1_ZERO = {
    "faturamento": 0.0, "devolucao": 0.0, "fat_liquido": 0.0,
    "cmv": 0.0, "cmv_dev": 0.0, "lucro_bruto": 0.0,
}


def _render_historico(months: list[date], p: dict):
    col_labels = [mes_br(m) for m in months]

    dre_rows: list[str] = [
        "Faturamento",
        "(-) Devolução",
        "(=) Faturamento Líquido",
        "(-) CMV",
        "(+) CMV Devolução",
        "(=) Lucro Bruto",
    ] + [BLOCO2_LABELS[c] for c in BLOCO2_ORDER] + [
        "(=) Resultado Operacional",
    ] + [BLOCO3_LABELS[c] for c in BLOCO3_ORDER] + [
        "(=) Resultado Líquido",
    ]

    data: dict[str, list] = {r: [] for r in dre_rows}

    # Two aggregated queries for the whole period (one per block) instead of
    # two queries per month.
    dt_range_ini = months[0]
    dt_range_fim = db.last_day(months[-1])
    try:
        with st.spinner("Carregando dados…"):
            b1_range = load_bloco1_range(dt_range_ini, dt_range_fim)
            b2_range = load_bloco2_range(dt_range_ini, dt_range_fim)
    except Exception as e:
        st.error(f"Erro ao consultar o banco de dados: {e}")
        return

    for m in months:
        b1 = b1_range.get(m, _B1_ZERO)
        b2 = b2_range.get(m, {})

        res_op = resultado_operacional(b1, b2)
        res_liq = resultado_liquido(res_op, b2)

        data["Faturamento"].append(b1["faturamento"])
        data["(-) Devolução"].append(-b1["devolucao"])
        data["(=) Faturamento Líquido"].append(b1["fat_liquido"])
        data["(-) CMV"].append(-b1["cmv"])
        data["(+) CMV Devolução"].append(b1["cmv_dev"])
        data["(=) Lucro Bruto"].append(b1["lucro_bruto"])

        for cat in BLOCO2_ORDER:
            data[BLOCO2_LABELS[cat]].append(b2.get(cat, 0.0))

        data["(=) Resultado Operacional"].append(res_op)

        for cat in BLOCO3_ORDER:
            data[BLOCO3_LABELS[cat]].append(b2.get(cat, 0.0))

        data["(=) Resultado Líquido"].append(res_liq)

    df = pd.DataFrame(data, index=col_labels).T

    subtotals = {
        "(=) Faturamento Líquido",
        "(=) Lucro Bruto",
        "(=) Resultado Operacional",
        "(=) Resultado Líquido",
    }

    pos, neg, subtotal_bg = p["positivo"], p["negativo"], p["df_subtotal"]

    def style_cell(val):
        if not isinstance(val, (int, float)):
            return ""
        return f"color: {pos if val >= 0 else neg}"

    def style_row(row):
        if row.name in subtotals:
            return [f"background-color: {subtotal_bg}; font-weight: bold"] * len(row)
        return [""] * len(row)

    styled = (
        df.style
        .map(style_cell)
        .apply(style_row, axis=1)
        .format(brl)
    )

    st.dataframe(styled, width="stretch", height=(len(df) + 1) * 36 + 3)

    # --- Evolution chart (Altair: chronological x-axis + formatted tooltips)
    st.divider()
    section_header("Evolução no Período",
                   p, "Faturamento, Lucro Bruto e Resultado Líquido por mês")
    series = {
        "Faturamento": data["Faturamento"],
        "Lucro Bruto": data["(=) Lucro Bruto"],
        "Resultado Líquido": data["(=) Resultado Líquido"],
    }
    chart_df = pd.DataFrame(
        [
            {"Mês": label, "Série": serie, "Valor": valor, "ValorFmt": brl(valor)}
            for serie, valores in series.items()
            for label, valor in zip(col_labels, valores)
        ]
    )
    chart = (
        alt.Chart(chart_df)
        .mark_line(point=True)
        .encode(
            # sort=col_labels mantém a ordem cronológica (não alfabética)
            x=alt.X("Mês:O", sort=col_labels, title=None),
            y=alt.Y("Valor:Q", title=None, axis=alt.Axis(format="~s")),
            color=alt.Color("Série:N", title=None, legend=alt.Legend(orient="top")),
            tooltip=[
                alt.Tooltip("Mês:O", title="Mês"),
                alt.Tooltip("Série:N", title="Série"),
                alt.Tooltip("ValorFmt:N", title="Valor"),
            ],
        )
        .properties(height=320)
    )
    st.altair_chart(chart, use_container_width=True, theme="streamlit")

    # --- Drill-down section for historical view
    st.divider()
    section_header("Detalhamento por Conta", p,
                   "Selecione categoria e mês para ver o detalhamento")

    d_col1, d_col2 = st.columns(2)
    all_cats = BLOCO2_ORDER + BLOCO3_ORDER
    all_labels = {**BLOCO2_LABELS, **BLOCO3_LABELS}
    with d_col1:
        sel_cat = st.selectbox(
            "Categoria",
            all_cats,
            format_func=lambda c: all_labels[c],
        )
    with d_col2:
        month_labels = [mes_br_longo(m) for m in months]
        sel_month_label = st.selectbox("Mês", month_labels)

    sel_month = months[month_labels.index(sel_month_label)]
    dt_ini = sel_month
    dt_fim = db.last_day(sel_month)

    detail = load_drill(dt_ini, dt_fim, sel_cat)
    if detail:
        _render_drill_df(detail, p)
    else:
        st.info("Sem lançamentos no período para esta categoria.")


# ---------------------------------------------------------------------------
# Page 3 – Custos & Ponto de Equilíbrio
# ---------------------------------------------------------------------------

def render_custo_table(items: list[dict], faturamento: float,
                       total_label: str, total_value: float, p: dict) -> None:
    """Renders a cost table (Código, Nome, Valor, % Faturamento) with a
    highlighted total row."""
    df = pd.DataFrame(items, columns=["Código", "Nome da Conta", "Valor"])
    df["% Fat."] = df["Valor"] / faturamento if faturamento else 0.0

    total_row = {
        "Código": "",
        "Nome da Conta": total_label,
        "Valor": total_value,
        "% Fat.": (total_value / faturamento if faturamento else 0.0),
    }
    df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)
    last = len(df) - 1

    def highlight_total(row):
        if row.name == last:
            return [f"background-color: {p['df_subtotal']}; font-weight: bold"] * len(row)
        return [""] * len(row)

    styled = (
        df.style
        .apply(highlight_total, axis=1)
        .format({"Valor": brl, "% Fat.": pct_br})
        .map(lambda v: f"color:{p['text']}", subset=["Valor"])
    )
    st.dataframe(styled, width="stretch", hide_index=True,
                 height=(len(df) + 1) * 36 + 3)


def page_custos(p: dict):
    section_header(
        "Análise de Custos e Ponto de Equilíbrio", p,
        "Custos classificados em Fixos e Variáveis (dim_contas.NATUREZA_CUSTO); "
        "o CMV entra como custo variável",
    )

    today = date.today()
    c1, c2 = st.columns(2)
    mes = c1.selectbox("Mês", list(range(1, 13)), index=today.month - 1,
                       format_func=lambda m: MESES_BR[m], key="custo_mes")
    ano = c2.number_input("Ano", min_value=2018, max_value=2030,
                          value=today.year, step=1, key="custo_ano")

    dt_ini = date(int(ano), mes, 1)
    dt_fim = db.last_day(dt_ini)

    try:
        b1 = load_bloco1(dt_ini, dt_fim)
        custos = load_custos(dt_ini, dt_fim)
    except Exception as e:
        import traceback
        st.error(f"Erro ao consultar o banco de dados: {e}")
        with st.expander("Detalhes do erro"):
            st.code(traceback.format_exc())
        return

    fat = b1["faturamento"]
    cmv = b1["cmv"]
    cf = custos["total_fixo"]
    cv = cmv + custos["total_variavel"]      # CMV + contas a pagar variáveis
    mc = fat - cv                            # margem de contribuição
    idx_mc = mc / fat if fat else 0.0        # índice da MC (= 1 - CV/F)
    lucro = mc - cf                          # = F - CV - CF
    pe = cf / idx_mc if idx_mc > 0 else None  # ponto de equilíbrio (faturamento)
    margem_seg = (fat - pe) / fat if (pe is not None and fat) else None

    if fat == 0:
        st.info("Sem faturamento no período selecionado.")
        return

    st.divider()

    # --- KPIs (linha 1: estrutura de custos)
    r1 = st.columns(4, gap="large")
    r1[0].markdown(kpi_card("Faturamento (Bruto)", brl(fat), True, p, neutral=True), unsafe_allow_html=True)
    r1[1].markdown(kpi_card("Custo Fixo (CF)", brl(cf), True, p, neutral=True), unsafe_allow_html=True)
    r1[2].markdown(kpi_card("Custo Variável (CV)", brl(cv), True, p, neutral=True), unsafe_allow_html=True)
    r1[3].markdown(kpi_card(f"Margem de Contribuição ({pct_br(idx_mc)})", brl(mc), mc >= 0, p), unsafe_allow_html=True)

    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    # --- KPIs (linha 2: resultado e equilíbrio)
    r2 = st.columns(4, gap="large")
    r2[0].markdown(kpi_card("Lucro", brl(lucro), lucro >= 0, p), unsafe_allow_html=True)
    r2[1].markdown(kpi_card("Ponto de Equilíbrio", brl(pe) if pe is not None else "—", True, p, neutral=True), unsafe_allow_html=True)
    r2[2].markdown(kpi_card("Margem de Segurança", pct_br(margem_seg) if margem_seg is not None else "—", (margem_seg or 0) >= 0, p), unsafe_allow_html=True)
    r2[3].markdown(kpi_card("CMV (incluído no CV)", brl(cmv), True, p, neutral=True), unsafe_allow_html=True)

    st.divider()

    # --- Ponto de Equilíbrio: gráfico + leitura
    section_header("Ponto de Equilíbrio", p,
                   "Faturamento necessário para Lucro = 0 (CF / Índice da Margem de Contribuição)")
    if pe is None:
        st.warning(
            "Custos variáveis ≥ faturamento: a margem de contribuição não é "
            "positiva, então o ponto de equilíbrio é indefinido no período."
        )
    else:
        acima = fat >= pe
        cor = p["positivo"] if acima else p["negativo"]
        leitura = (
            f"Faturamento {pct_br(abs(margem_seg))} {'acima' if acima else 'abaixo'} "
            f"do ponto de equilíbrio"
        )
        st.markdown(
            f'<div style="background:{p["surface_soft"]};border:1px solid {p["card_border"]};'
            f'border-left:4px solid {cor};padding:12px 18px;border-radius:10px;margin:4px 0 14px;'
            f'font-size:14px;font-weight:600;color:{p["text"]};box-shadow:0 1px 2px {p["shadow"]}">'
            f'{leitura} — Ponto de Equilíbrio: <span style="color:{cor}">{brl(pe)}</span></div>',
            unsafe_allow_html=True,
        )
        comp = pd.DataFrame({
            "Indicador": ["Faturamento", "Ponto de Equilíbrio"],
            "Valor": [fat, pe],
            "ValorFmt": [brl(fat), brl(pe)],
        })
        chart = (
            alt.Chart(comp)
            .mark_bar()
            .encode(
                x=alt.X("Valor:Q", title=None, axis=alt.Axis(format="~s")),
                y=alt.Y("Indicador:N", title=None,
                        sort=["Faturamento", "Ponto de Equilíbrio"]),
                color=alt.Color("Indicador:N", legend=None),
                tooltip=[alt.Tooltip("Indicador:N", title="Indicador"),
                         alt.Tooltip("ValorFmt:N", title="Valor")],
            )
            .properties(height=150)
        )
        st.altair_chart(chart, use_container_width=True, theme="streamlit")

    st.divider()

    # --- Tabela: Custos Fixos
    section_header("Custos Fixos (CF)", p,
                   f"{len(custos['fixo'])} contas classificadas como FIXO")
    if custos["fixo"]:
        render_custo_table(custos["fixo"], fat, "TOTAL CUSTO FIXO (CF)", cf, p)
    else:
        st.info("Sem custos fixos no período.")

    st.divider()

    # --- Tabela: Custos Variáveis (CMV + contas VARIÁVEL)
    section_header("Custos Variáveis (CV)", p,
                   "CMV (mercadoria vendida) + contas classificadas como VARIÁVEL")
    var_items = [{"Código": "", "Nome da Conta": "CMV (Mercadoria Vendida)", "Valor": cmv}]
    var_items += custos["variavel"]
    render_custo_table(var_items, fat, "TOTAL CUSTO VARIÁVEL (CV)", cv, p)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(
        page_title="DRE Gerencial - CEDEPLUB",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    p = get_palette()
    inject_css(p)

    st.markdown(
        f'<h1 style="font-size:27px;font-weight:800;color:{p["text"]};margin-bottom:0">'
        f'📊 DRE Gerencial</h1>'
        f'<p style="font-size:13px;color:{p["text_faint"]};margin-top:2px;margin-bottom:20px">'
        f'Demonstração do Resultado do Exercício</p>',
        unsafe_allow_html=True,
    )

    tab1, tab2, tab3 = st.tabs(["  Mês Atual  ", "  Histórico  ", "  Custos  "])

    with tab1:
        page_mes_atual(p)

    with tab2:
        page_historico(p)

    with tab3:
        page_custos(p)


if __name__ == "__main__":
    main()
