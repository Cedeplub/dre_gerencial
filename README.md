# DRE Gerencial

Web app em [Streamlit](https://streamlit.io/) para visualização da **Demonstração do
Resultado do Exercício (DRE) gerencial** da CEDEPLUB, com dados consultados de um banco
**Oracle**.

## Funcionalidades

- **Mês Atual** — DRE do mês corrente: KPIs, resultado bruto, despesas/receitas operacionais
  (com drill-down por conta) e distribuição de lucros.
- **Histórico** — DRE consolidada por período (até 24 meses) em tabela, gráfico de evolução
  (Faturamento, Lucro Bruto e Resultado Líquido) e detalhamento por conta.
- **Custos** — Análise de custos **Fixos × Variáveis** (classificação em
  `dim_contas.NATUREZA_CUSTO`) com **Ponto de Equilíbrio**, margem de contribuição e
  margem de segurança.
- Tema **claro/escuro** automático e cache de consultas para carregamento rápido.

## Requisitos

- Python 3.11+
- Oracle Instant Client (configurado em `database.py` via `_ORACLE_CLIENT`)
- Acesso ao banco Oracle de produção

## Instalação

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements.txt
```

## Configuração

Copie `.env.example` para `.env` e preencha com as credenciais do banco:

```env
DB_HOST=...
DB_PORT=1521
DB_SERVICE_NAME=...
DB_USER=...
DB_PASSWORD=...
DB_SCHEMA=...
```

> O arquivo `.env` contém segredos e **não** é versionado.

## Execução

```bash
streamlit run app.py
```

## Estrutura

- `app.py` — interface e renderização (Streamlit).
- `database.py` — camada de acesso ao Oracle (connection pool + consultas).
- `.streamlit/config.toml` — tema base do app.
