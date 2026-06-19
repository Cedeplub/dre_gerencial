"""Database layer for DRE Gerencial – Oracle."""
import os
from datetime import date

import oracledb
from dotenv import load_dotenv

load_dotenv()


def _schema() -> str:
    """Returns 'SCHEMA.' prefix if DB_SCHEMA is set, else empty string."""
    s = os.getenv("DB_SCHEMA", "").strip()
    return f"{s}." if s else ""

_ORACLE_CLIENT = r"C:\Program Files\Oracle Client for Microsoft Tools"
_initialized = False
_pool = None


def _init():
    global _initialized
    if not _initialized:
        oracledb.init_oracle_client(lib_dir=_ORACLE_CLIENT)
        _initialized = True


def _dsn() -> str:
    return (
        f"(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)"
        f"(HOST={os.getenv('DB_HOST')})(PORT={os.getenv('DB_PORT')}))"
        f"(CONNECT_DATA=(SERVICE_NAME={os.getenv('DB_SERVICE_NAME')})))"
    )


def _get_pool():
    """Lazily creates a single connection pool shared across queries.

    Reusing connections avoids the cost of authenticating/opening a new TCP
    session to Oracle on every fetch (the previous behaviour).
    """
    global _pool
    if _pool is None:
        _init()
        _pool = oracledb.create_pool(
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD"),
            dsn=_dsn(),
            min=1,
            max=4,
            increment=1,
            getmode=oracledb.POOL_GETMODE_WAIT,
        )
    return _pool


def get_connection():
    """Acquires a connection from the pool.

    Use as a context manager (``with get_connection() as conn:``); on exit the
    connection is returned to the pool rather than physically closed.
    """
    return _get_pool().acquire()


# ---------------------------------------------------------------------------
# Bloco 1 – Resultado Bruto
# ---------------------------------------------------------------------------

def fetch_bloco1(dt_ini: date, dt_fim: date) -> dict:
    sc = _schema()
    sql_fat = f"""
        SELECT
            NVL(SUM(valor), 0),
            NVL(SUM(valor_cmv), 0)
        FROM {sc}fat_faturamento
        WHERE data_faturamento IS NOT NULL
          AND data_faturamento BETWEEN :dt_ini AND :dt_fim
          AND condicao_venda = 1
          AND posicao = 'F'
    """
    sql_dev = f"""
        SELECT
            NVL(SUM(valor_devolucao), 0),
            NVL(SUM(valor_custo_financeiro), 0)
        FROM {sc}fat_devolucao
        WHERE data_entrada BETWEEN :dt_ini AND :dt_fim
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_fat, dt_ini=dt_ini, dt_fim=dt_fim)
            fat_row = cur.fetchone()
            cur.execute(sql_dev, dt_ini=dt_ini, dt_fim=dt_fim)
            dev_row = cur.fetchone()

    fat = float(fat_row[0])
    cmv = float(fat_row[1])
    dev = float(dev_row[0])
    cmv_dev = float(dev_row[1])

    return {
        "faturamento": fat,
        "devolucao": dev,
        "fat_liquido": fat - dev,
        "cmv": cmv,
        "cmv_dev": cmv_dev,
        "lucro_bruto": fat - dev - cmv + cmv_dev,
    }


# ---------------------------------------------------------------------------
# Bloco 2 – Despesas e Receitas Operacionais
# ---------------------------------------------------------------------------

def fetch_bloco2(dt_ini: date, dt_fim: date) -> dict:
    """Returns {categoria: display_value} where display_value = -SUM(valor_pago).

    Convention in FAT_CONTASAPAGAR_CC:
      - Expenses: valor_pago > 0
      - Revenues: valor_pago < 0
    So display_value = -SUM(valor_pago) gives positive for revenues, negative for expenses.
    """
    sc = _schema()
    sql = f"""
        SELECT s.categoria, NVL(SUM(f.valor_pago), 0)
        FROM {sc}fat_contasapagar_cc f
        JOIN {sc}seed_categ_contas_dre s ON s.id_conta = f.id_conta
        WHERE f.data_competencia BETWEEN :dt_ini AND :dt_fim
        GROUP BY s.categoria
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, dt_ini=dt_ini, dt_fim=dt_fim)
            rows = cur.fetchall()

    return {cat: -float(total) for cat, total in rows}


def fetch_drill_down(dt_ini: date, dt_fim: date, categoria: str) -> list[dict]:
    """Returns account-level breakdown for a given category."""
    sc = _schema()
    sql = f"""
        SELECT
            f.id_conta,
            d.nome_conta,
            NVL(SUM(f.valor_pago), 0) AS total
        FROM {sc}fat_contasapagar_cc f
        JOIN {sc}seed_categ_contas_dre s ON s.id_conta = f.id_conta
        LEFT JOIN {sc}dim_contas d ON d.id_conta = f.id_conta
        WHERE f.data_competencia BETWEEN :dt_ini AND :dt_fim
          AND s.categoria = :categoria
        GROUP BY f.id_conta, d.nome_conta
        HAVING NVL(SUM(f.valor_pago), 0) != 0
        ORDER BY ABS(SUM(f.valor_pago)) DESC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, dt_ini=dt_ini, dt_fim=dt_fim, categoria=categoria)
            rows = cur.fetchall()

    return [
        {
            "Código": int(row[0]),
            "Nome da Conta": row[1] or "—",
            "Valor": -float(row[2]),
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Custos – classificação Fixo / Variável (dim_contas.NATUREZA_CUSTO)
# ---------------------------------------------------------------------------

def fetch_custos(dt_ini: date, dt_fim: date) -> dict:
    """Account-level cost breakdown classified by dim_contas.NATUREZA_CUSTO.

    Costs come from FAT_CONTASAPAGAR_CC (valor_pago > 0 = despesa), so the
    cost magnitude is +SUM(valor_pago). Only accounts flagged FIXO or VARIÁVEL
    are returned (SEM CLASSIFICAÇÃO is ignored). The CMV is NOT included here –
    it is read separately from faturamento (fetch_bloco1) and added on the app
    side as a variable cost.

    Returns:
        {
          "fixo":            [{"Código", "Nome da Conta", "Valor"}, ...],
          "variavel":        [...],
          "total_fixo":      float,
          "total_variavel":  float,   # apenas contas a pagar (sem CMV)
        }
    """
    sc = _schema()
    sql = f"""
        SELECT
            f.id_conta,
            d.nome_conta,
            CASE WHEN UPPER(d.natureza_custo) = 'FIXO' THEN 'FIXO'
                 ELSE 'VARIAVEL' END AS natureza,
            NVL(SUM(f.valor_pago), 0) AS total
        FROM {sc}fat_contasapagar_cc f
        JOIN {sc}dim_contas d ON d.id_conta = f.id_conta
        WHERE f.data_competencia BETWEEN :dt_ini AND :dt_fim
          AND (UPPER(d.natureza_custo) = 'FIXO'
               OR UPPER(d.natureza_custo) LIKE 'VARI%')
        GROUP BY f.id_conta, d.nome_conta,
                 CASE WHEN UPPER(d.natureza_custo) = 'FIXO' THEN 'FIXO'
                      ELSE 'VARIAVEL' END
        HAVING NVL(SUM(f.valor_pago), 0) != 0
        ORDER BY ABS(SUM(f.valor_pago)) DESC
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, dt_ini=dt_ini, dt_fim=dt_fim)
            rows = cur.fetchall()

    fixo: list[dict] = []
    variavel: list[dict] = []
    for id_conta, nome, natureza, total in rows:
        item = {
            "Código": int(id_conta),
            "Nome da Conta": nome or "—",
            "Valor": float(total),
        }
        (fixo if natureza == "FIXO" else variavel).append(item)

    return {
        "fixo": fixo,
        "variavel": variavel,
        "total_fixo": sum(i["Valor"] for i in fixo),
        "total_variavel": sum(i["Valor"] for i in variavel),
    }


# ---------------------------------------------------------------------------
# Batched range queries (one round-trip per block for the whole period)
# ---------------------------------------------------------------------------

def _to_month(value) -> date:
    """Normalises an Oracle TRUNC(..,'MM') value to a first-day date."""
    return date(value.year, value.month, 1)


def fetch_bloco1_range(dt_ini: date, dt_fim: date) -> dict[date, dict]:
    """Bloco 1 aggregated per month for the whole period in a single pair of
    queries (instead of one query per month).

    Returns {month_first_day: {faturamento, devolucao, fat_liquido, cmv,
    cmv_dev, lucro_bruto}}. Months without data are simply absent; callers
    should default to zeros.
    """
    sc = _schema()
    sql_fat = f"""
        SELECT
            TRUNC(data_faturamento, 'MM') AS mes,
            NVL(SUM(valor), 0),
            NVL(SUM(valor_cmv), 0)
        FROM {sc}fat_faturamento
        WHERE data_faturamento IS NOT NULL
          AND data_faturamento BETWEEN :dt_ini AND :dt_fim
          AND condicao_venda = 1
          AND posicao = 'F'
        GROUP BY TRUNC(data_faturamento, 'MM')
    """
    sql_dev = f"""
        SELECT
            TRUNC(data_entrada, 'MM') AS mes,
            NVL(SUM(valor_devolucao), 0),
            NVL(SUM(valor_custo_financeiro), 0)
        FROM {sc}fat_devolucao
        WHERE data_entrada BETWEEN :dt_ini AND :dt_fim
        GROUP BY TRUNC(data_entrada, 'MM')
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_fat, dt_ini=dt_ini, dt_fim=dt_fim)
            fat_rows = cur.fetchall()
            cur.execute(sql_dev, dt_ini=dt_ini, dt_fim=dt_fim)
            dev_rows = cur.fetchall()

    result: dict[date, dict] = {}

    def _slot(mes: date) -> dict:
        return result.setdefault(
            mes,
            {"faturamento": 0.0, "devolucao": 0.0, "cmv": 0.0, "cmv_dev": 0.0},
        )

    for mes, valor, valor_cmv in fat_rows:
        slot = _slot(_to_month(mes))
        slot["faturamento"] += float(valor)
        slot["cmv"] += float(valor_cmv)

    for mes, valor_dev, valor_cmv_dev in dev_rows:
        slot = _slot(_to_month(mes))
        slot["devolucao"] += float(valor_dev)
        slot["cmv_dev"] += float(valor_cmv_dev)

    for slot in result.values():
        slot["fat_liquido"] = slot["faturamento"] - slot["devolucao"]
        slot["lucro_bruto"] = (
            slot["faturamento"] - slot["devolucao"] - slot["cmv"] + slot["cmv_dev"]
        )

    return result


def fetch_bloco2_range(dt_ini: date, dt_fim: date) -> dict[date, dict[str, float]]:
    """Bloco 2 aggregated per month and category in a single query.

    Returns {month_first_day: {categoria: display_value}}, where
    display_value = -SUM(valor_pago) (same sign convention as fetch_bloco2).
    """
    sc = _schema()
    sql = f"""
        SELECT
            TRUNC(f.data_competencia, 'MM') AS mes,
            s.categoria,
            NVL(SUM(f.valor_pago), 0)
        FROM {sc}fat_contasapagar_cc f
        JOIN {sc}seed_categ_contas_dre s ON s.id_conta = f.id_conta
        WHERE f.data_competencia BETWEEN :dt_ini AND :dt_fim
        GROUP BY TRUNC(f.data_competencia, 'MM'), s.categoria
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, dt_ini=dt_ini, dt_fim=dt_fim)
            rows = cur.fetchall()

    result: dict[date, dict[str, float]] = {}
    for mes, categoria, total in rows:
        result.setdefault(_to_month(mes), {})[categoria] = -float(total)
    return result


# ---------------------------------------------------------------------------
# Historical helpers
# ---------------------------------------------------------------------------

def month_range(start: date, end: date) -> list[date]:
    """Returns first-day-of-month dates from start to end (inclusive)."""
    months = []
    cur = date(start.year, start.month, 1)
    while cur <= date(end.year, end.month, 1):
        months.append(cur)
        m, y = (cur.month % 12) + 1, cur.year + (1 if cur.month == 12 else 0)
        cur = date(y, m, 1)
    return months


def last_day(d: date) -> date:
    import calendar
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])
