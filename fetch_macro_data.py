#!/usr/bin/env python3
"""
IZAAX Macro Cycle Hard-Data Fetcher (US FRED Live Pipeline - 31 Series)
Fetches all core US macroeconomic hard-data series directly from FRED CSV endpoints,
computes YoY rates, moving averages, rolling lows, and derived Izaax v2.0 indicators,
and outputs structured JSON for the standalone web dashboard.
"""
import csv
import io
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

FRED_SERIES = {
    "ICSA": "Initial Claims (Weekly, SA)",
    "GDPC1": "Real GDP (Quarterly, Billions Chained 2017$)",
    "GDP": "Nominal GDP (Quarterly, Billions $)",
    "PCECC96": "Real PCE (Quarterly)",
    "GPDIC1": "Real Gross Private Domestic Investment (Quarterly)",
    "PCEC96": "Real PCE (Monthly)",
    "DSPIC96": "Real Disposable Personal Income (Monthly)",
    "RRSFS": "Advance Real Retail & Food Services Sales (Monthly)",
    "CPIAUCSL": "Headline CPI (Monthly)",
    "CPILFESL": "Core CPI (Monthly)",
    "PCEPILFE": "Core PCE Price Index (Monthly)",
    "PPIACO": "PPI All Commodities (Monthly)",
    "CORESTICKM159SFRBATL": "Sticky Core CPI YoY (Monthly, %)",
    "FEDFUNDS": "Federal Funds Effective Rate (Monthly, %)",
    "DGS10": "10-Year Treasury Yield (Daily, %)",
    "BAMLH0A0HYM2": "ICE BofA US High Yield OAS (Daily, %)",
    "BOPGIMP": "US Imports of Goods (Monthly, Millions $)",
    "DCOILWTICO": "WTI Crude Oil Price (Daily, $/bbl)",
    "ISRATIO": "Total Business Inventories to Sales Ratio (Monthly)",
    "OPHNFB": "Nonfarm Business Labor Productivity (Quarterly)",
    "CPATAX": "Corporate Profits After Tax (Quarterly)",
    "DGORDER": "Manufacturers New Orders: Durable Goods (Monthly)",
    "SP500": "S&P 500 Index (Daily)",
    "NASDAQCOM": "NASDAQ Composite Index (Daily)",
    "UNRATE": "Unemployment Rate (Monthly, %)",
    "CIVPART": "Labor Force Participation Rate (Monthly, %)",
    "CES0500000003": "Average Hourly Earnings Private (Monthly)",
    "JTSJOL": "JOLTS Job Openings (Monthly, Thousands)",
    "PSAVERT": "Personal Saving Rate (Monthly, %)",
    "HOUST": "Housing Starts (Monthly, Thousands SAAR)",
    "TOTALSA": "Total Vehicle Sales (Monthly, Millions SAAR)",
}


def fetch_fred_csv(series_id: str, timeout: int = 20):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd=2015-01-01"
    proc = subprocess.run(
        ["curl", "-fsSL", "--max-time", str(timeout), url],
        capture_output=True,
        text=True,
        check=True,
    )
    rows = []
    reader = csv.reader(io.StringIO(proc.stdout))
    next(reader, None)
    for row in reader:
        if len(row) < 2:
            continue
        dt, val = row[0].strip(), row[1].strip()
        if not val or val == ".":
            continue
        try:
            rows.append((dt, float(val)))
        except ValueError:
            continue
    return series_id, rows


def to_monthly_last(rows):
    m = {}
    for dt, val in rows:
        m[dt[:7]] = (dt, val)
    return [(m[k][0], m[k][1]) for k in sorted(m.keys())]


def compute_yoy(rows, lag: int):
    out = []
    for i in range(lag, len(rows)):
        prev = rows[i - lag][1]
        cur = rows[i][1]
        if prev != 0:
            out.append((rows[i][0], round((cur / prev - 1.0) * 100.0, 2)))
    return out


def tail_since(rows, min_date="2016-01-01"):
    return [[d, round(v, 3)] for d, v in rows if d >= min_date]


def main():
    raw = {}
    errors = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_fred_csv, sid): sid for sid in FRED_SERIES}
        for f in as_completed(futs):
            sid = futs[f]
            try:
                _, rows = f.result()
                raw[sid] = rows
                print(f"OK {sid:22s}: {len(rows):5d} pts | latest={rows[-1][0]} ({rows[-1][1]:.3f})")
            except Exception as e:
                errors[sid] = str(e)
                print(f"ERR {sid:22s}: {e}")

    icsa = raw.get("ICSA", [])
    icsa_ma13, icsa_pct_above_low = [], []
    for i in range(len(icsa)):
        dt, _ = icsa[i]
        w13 = [x[1] for x in icsa[max(0, i - 12): i + 1]]
        ma13 = sum(w13) / len(w13)
        icsa_ma13.append((dt, round(ma13, 0)))
        low24m = min(x[1] for x in icsa[max(0, i - 103): i + 1])
        icsa_pct_above_low.append((dt, round((ma13 / low24m - 1.0) * 100.0, 2) if low24m > 0 else 0.0))

    real_gdp_yoy = compute_yoy(raw.get("GDPC1", []), 4)
    nom_gdp_yoy = compute_yoy(raw.get("GDP", []), 4)
    real_pce_q_yoy = compute_yoy(raw.get("PCECC96", []), 4)
    real_inv_q_yoy = compute_yoy(raw.get("GPDIC1", []), 4)
    prod_yoy = compute_yoy(raw.get("OPHNFB", []), 4)
    prof_yoy = compute_yoy(raw.get("CPATAX", []), 4)

    rg_map = dict(real_gdp_yoy)
    gdp_inv_ind = [(d, round(v - rg_map[d], 2)) for d, v in nom_gdp_yoy if d in rg_map]

    cpi_yoy = compute_yoy(raw.get("CPIAUCSL", []), 12)
    core_cpi_yoy = compute_yoy(raw.get("CPILFESL", []), 12)
    core_pce_yoy = compute_yoy(raw.get("PCEPILFE", []), 12)
    ppi_yoy = compute_yoy(raw.get("PPIACO", []), 12)
    pce_m_yoy = compute_yoy(raw.get("PCEC96", []), 12)
    dpi_m_yoy = compute_yoy(raw.get("DSPIC96", []), 12)
    retail_yoy = compute_yoy(raw.get("RRSFS", []), 12)
    imp_yoy = compute_yoy(raw.get("BOPGIMP", []), 12)
    dgorder_yoy = compute_yoy(raw.get("DGORDER", []), 12)
    wage_yoy = compute_yoy(raw.get("CES0500000003", []), 12)

    cpi_map = {d[:7]: v for d, v in cpi_yoy}
    real_rate = [(d, round(ff - cpi_map[d[:7]], 2)) for d, ff in raw.get("FEDFUNDS", []) if d[:7] in cpi_map]
    real_prof_yoy = [(d, round(pv - cpi_map[d[:7]], 2)) for d, pv in prof_yoy if d[:7] in cpi_map]

    dgs10_m = to_monthly_last(raw.get("DGS10", []))
    hy_oas_m = to_monthly_last(raw.get("BAMLH0A0HYM2", []))
    wti_m = to_monthly_last(raw.get("DCOILWTICO", []))
    sp500_m = to_monthly_last(raw.get("SP500", []))

    out = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "errors": errors,
        "latest": {
            "ICSA": icsa[-1] if icsa else None,
            "ICSA_MA13": icsa_ma13[-1] if icsa_ma13 else None,
            "ICSA_PCT_ABOVE_24M_LOW": icsa_pct_above_low[-1] if icsa_pct_above_low else None,
            "ICSA_24M_LOW": min(x[1] for x in icsa[-104:]) if icsa else None,
            "REAL_GDP_YOY": real_gdp_yoy[-1] if real_gdp_yoy else None,
            "NOM_GDP_YOY": nom_gdp_yoy[-1] if nom_gdp_yoy else None,
            "GDP_INV_IND": gdp_inv_ind[-1] if gdp_inv_ind else None,
            "REAL_PCE_Q_YOY": real_pce_q_yoy[-1] if real_pce_q_yoy else None,
            "REAL_INV_Q_YOY": real_inv_q_yoy[-1] if real_inv_q_yoy else None,
            "REAL_PCE_M_YOY": pce_m_yoy[-1] if pce_m_yoy else None,
            "REAL_DPI_M_YOY": dpi_m_yoy[-1] if dpi_m_yoy else None,
            "REAL_RETAIL_YOY": retail_yoy[-1] if retail_yoy else None,
            "CPI_YOY": cpi_yoy[-1] if cpi_yoy else None,
            "CORE_CPI_YOY": core_cpi_yoy[-1] if core_cpi_yoy else None,
            "CORE_PCE_YOY": core_pce_yoy[-1] if core_pce_yoy else None,
            "PPI_YOY": ppi_yoy[-1] if ppi_yoy else None,
            "STICKY_CORE_CPI": raw["CORESTICKM159SFRBATL"][-1] if raw.get("CORESTICKM159SFRBATL") else None,
            "FEDFUNDS": raw["FEDFUNDS"][-1] if raw.get("FEDFUNDS") else None,
            "REAL_RATE": real_rate[-1] if real_rate else None,
            "DGS10": raw["DGS10"][-1] if raw.get("DGS10") else None,
            "HY_OAS": raw["BAMLH0A0HYM2"][-1] if raw.get("BAMLH0A0HYM2") else None,
            "IMP_YOY": imp_yoy[-1] if imp_yoy else None,
            "WTI": raw["DCOILWTICO"][-1] if raw.get("DCOILWTICO") else None,
            "ISRATIO": raw["ISRATIO"][-1] if raw.get("ISRATIO") else None,
            "PROD_YOY": prod_yoy[-1] if prod_yoy else None,
            "REAL_PROF_YOY": real_prof_yoy[-1] if real_prof_yoy else None,
            "DGORDER_YOY": dgorder_yoy[-1] if dgorder_yoy else None,
            "UNRATE": raw["UNRATE"][-1] if raw.get("UNRATE") else None,
            "CIVPART": raw["CIVPART"][-1] if raw.get("CIVPART") else None,
            "WAGE_YOY": wage_yoy[-1] if wage_yoy else None,
            "JTSJOL": raw["JTSJOL"][-1] if raw.get("JTSJOL") else None,
            "PSAVERT": raw["PSAVERT"][-1] if raw.get("PSAVERT") else None,
            "HOUST": raw["HOUST"][-1] if raw.get("HOUST") else None,
            "TOTALSA": raw["TOTALSA"][-1] if raw.get("TOTALSA") else None,
            "SP500": raw["SP500"][-1] if raw.get("SP500") else None,
            "NASDAQCOM": raw["NASDAQCOM"][-1] if raw.get("NASDAQCOM") else None,
        },
        "series": {
            "ICSA_MA13": tail_since(to_monthly_last(icsa_ma13), "2016-01-01"),
            "ICSA_PCT_ABOVE_LOW": tail_since(to_monthly_last(icsa_pct_above_low), "2016-01-01"),
            "REAL_GDP_YOY": tail_since(real_gdp_yoy, "2016-01-01"),
            "NOM_GDP_YOY": tail_since(nom_gdp_yoy, "2016-01-01"),
            "GDP_INV_IND": tail_since(gdp_inv_ind, "2016-01-01"),
            "REAL_PCE_Q_YOY": tail_since(real_pce_q_yoy, "2016-01-01"),
            "REAL_INV_Q_YOY": tail_since(real_inv_q_yoy, "2016-01-01"),
            "REAL_PCE_M_YOY": tail_since(pce_m_yoy, "2019-01-01"),
            "REAL_DPI_M_YOY": tail_since(dpi_m_yoy, "2019-01-01"),
            "REAL_RETAIL_YOY": tail_since(retail_yoy, "2019-01-01"),
            "CPI_YOY": tail_since(cpi_yoy, "2019-01-01"),
            "CORE_CPI_YOY": tail_since(core_cpi_yoy, "2019-01-01"),
            "CORE_PCE_YOY": tail_since(core_pce_yoy, "2019-01-01"),
            "PPI_YOY": tail_since(ppi_yoy, "2019-01-01"),
            "STICKY_CORE_CPI": tail_since(raw.get("CORESTICKM159SFRBATL", []), "2019-01-01"),
            "FEDFUNDS": tail_since(raw.get("FEDFUNDS", []), "2019-01-01"),
            "REAL_RATE": tail_since(real_rate, "2019-01-01"),
            "DGS10": tail_since(dgs10_m, "2019-01-01"),
            "HY_OAS": tail_since(hy_oas_m, "2019-01-01"),
            "IMP_YOY": tail_since(imp_yoy, "2019-01-01"),
            "WTI": tail_since(wti_m, "2019-01-01"),
            "ISRATIO": tail_since(raw.get("ISRATIO", []), "2019-01-01"),
            "PROD_YOY": tail_since(prod_yoy, "2016-01-01"),
            "REAL_PROF_YOY": tail_since(real_prof_yoy, "2016-01-01"),
            "DGORDER_YOY": tail_since(dgorder_yoy, "2019-01-01"),
            "UNRATE": tail_since(raw.get("UNRATE", []), "2019-01-01"),
            "JTSJOL": tail_since(raw.get("JTSJOL", []), "2019-01-01"),
            "PSAVERT": tail_since(raw.get("PSAVERT", []), "2019-01-01"),
            "HOUST": tail_since(raw.get("HOUST", []), "2019-01-01"),
            "TOTALSA": tail_since(raw.get("TOTALSA", []), "2019-01-01"),
            "SP500": tail_since(sp500_m, "2017-01-01"),
        },
    }

    base_dir = os.path.dirname(os.path.abspath(__file__))
    out_path = os.path.join(base_dir, "macro_data.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\nSaved 31 live US FRED series -> {out_path}")


if __name__ == "__main__":
    main()
