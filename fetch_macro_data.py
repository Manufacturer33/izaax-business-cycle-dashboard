#!/usr/bin/env python3
"""
IZAAX Macro Cycle Hard-Data Fetcher (US FRED 31 Series + Taiwan NDC 6099/6100 Live Pipeline)
- Fetches 31 US FRED official hard-data series via CSV endpoints.
- Fetches Taiwan NDC official Open Data:
    * Dataset 6099 (景氣指標及燈號 ZIP): scores, lights, leading/coincident indices,
      8 component YoY series (實體基本面 vs. 金融面), export orders diffusion & semi capex imports.
    * Dataset 6100 (臺灣採購經理人指數 CSV): monthly PMI & NMI series.
- Outputs unified macro_data.json (gracefully degrades if any single upstream hiccups).
"""
import csv
import io
import json
import os
import subprocess
import zipfile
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


def curl_bytes(url: str, timeout: int = 25) -> bytes:
    proc = subprocess.run(
        ["curl", "-fsSL", "--max-time", str(timeout), url],
        capture_output=True,
        check=True,
    )
    return proc.stdout


def fetch_fred_csv(series_id: str, timeout: int = 20):
    api_key = os.environ.get("FRED_API_KEY", "").strip()
    if api_key:
        url = (
            f"https://api.stlouisfed.org/fred/series/observations"
            f"?series_id={series_id}&observation_start=2015-01-01"
            f"&api_key={api_key}&file_type=json"
        )
        data = json.loads(curl_bytes(url, timeout=timeout).decode("utf-8"))
        rows = []
        for obs in data.get("observations", []):
            dt = obs.get("date", "").strip()
            val = obs.get("value", "").strip()
            if not val or val == ".":
                continue
            try:
                rows.append((dt, float(val)))
            except ValueError:
                continue
        if not rows:
            raise ValueError(f"Empty API observations for {series_id}")
        return series_id, rows

    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd=2015-01-01"
    text = curl_bytes(url, timeout=timeout).decode("utf-8")
    rows = []
    reader = csv.reader(io.StringIO(text))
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


def parse_float(s):
    if s is None:
        return None
    s = str(s).strip().replace(",", "")
    if not s or s in ("-", ".", "NA", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt_ym(yyyymm: str) -> str:
    s = yyyymm.strip()
    if len(s) == 6 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}"
    return s


def light_full_name(short_light: str) -> str:
    s = short_light.strip()
    return s if s.endswith("燈") else f"{s}燈"


def fetch_taiwan_ndc_live():
    """Fetch Taiwan NDC official Open Data 6099 (Business Cycle ZIP) & 6100 (PMI/NMI CSV)."""
    tw_live = {"fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "errors": []}

    # --- Dataset 6099: Business Indicators & Signal ZIP ---
    try:
        meta6099 = json.loads(curl_bytes("https://data.gov.tw/api/v2/rest/dataset/6099", 20).decode("utf-8"))
        zip_url = meta6099["result"]["distribution"][0]["resourceDownloadUrl"]
        zbytes = curl_bytes(zip_url, 30)
        zf = zipfile.ZipFile(io.BytesIO(zbytes))

        # 1) 景氣指標與燈號.csv
        sig_rows = list(csv.reader(io.StringIO(zf.read("景氣指標與燈號.csv").decode("utf-8-sig"))))
        sig_hdr = sig_rows[0]
        idx_dt = 0
        idx_lead = next(i for i, h in enumerate(sig_hdr) if "領先指標不含趨勢" in h)
        idx_coin = next(i for i, h in enumerate(sig_hdr) if "同時指標不含趨勢" in h)
        idx_score = next(i for i, h in enumerate(sig_hdr) if "綜合分數" in h)
        idx_light = next(i for i, h in enumerate(sig_hdr) if h.strip() == "景氣對策信號")

        valid_sig = []
        for r in sig_rows[1:]:
            if len(r) <= max(idx_lead, idx_coin, idx_score, idx_light):
                continue
            sc = parse_float(r[idx_score])
            if sc is None:
                continue
            valid_sig.append({
                "ym": fmt_ym(r[idx_dt]),
                "score": int(round(sc)),
                "light": light_full_name(r[idx_light]),
                "lead": parse_float(r[idx_lead]),
                "coin": parse_float(r[idx_coin]),
            })

        latest = valid_sig[-1]
        prev = valid_sig[-2] if len(valid_sig) >= 2 else latest
        # Count consecutive streak of latest light
        streak = 0
        for item in reversed(valid_sig):
            if item["light"] == latest["light"]:
                streak += 1
            else:
                break

        lead_mom = round((latest["lead"] / prev["lead"] - 1.0) * 100.0, 2) if (latest["lead"] and prev["lead"]) else None
        coin_mom = round((latest["coin"] / prev["coin"] - 1.0) * 100.0, 2) if (latest["coin"] and prev["coin"]) else None

        tw_live["ndc_signal"] = {
            "latest_month": latest["ym"],
            "score": latest["score"],
            "prev_score": prev["score"],
            "light": latest["light"],
            "streak_months": streak,
            "leading_index_no_trend": round(latest["lead"], 2) if latest["lead"] else None,
            "leading_mom_pct": lead_mom,
            "coincident_index_no_trend": round(latest["coin"], 2) if latest["coin"] else None,
            "coincident_mom_pct": coin_mom,
            "history": [[x["ym"], x["score"]] for x in valid_sig[-24:]],
        }
        print(f"OK TW_NDC_6099         : latest={latest['ym']} score={latest['score']} ({latest['light']}, streak={streak}m)")

        # 2) 景氣對策信號構成項目.csv (compute raw YoY% for each component)
        comp_rows = list(csv.reader(io.StringIO(zf.read("景氣對策信號構成項目.csv").decode("utf-8-sig"))))
        comp_hdr = comp_rows[0]
        comp_specs = [
            ("機械及電機設備進口值", "機械及電機設備進口值 (台幣 YoY)", "實體基本面"),
            ("海關出口值", "海關出口值 (台幣 YoY)", "實體基本面"),
            ("工業生產指數", "工業生產指數 YoY", "實體基本面"),
            ("製造業銷售量指數", "製造業銷售量指數 YoY", "實體基本面"),
            ("批發、零售及餐飲業營業額", "批發、零售及餐飲業營業額 YoY", "實體基本面"),
            ("工業及服務業加班工時", "工業及服務業加班工時 YoY", "實體基本面"),
            ("股價指數", "股價指數 YoY", "金融面"),
            ("貨幣總計數M1B", "貨幣總計數 M1B YoY", "金融面"),
        ]
        # Build date -> row map
        by_ym = {}
        ordered_yms = []
        for r in comp_rows[1:]:
            if not r or not r[0].strip():
                continue
            ym = fmt_ym(r[0])
            by_ym[ym] = r
            ordered_yms.append(ym)

        def prev_year_ym(ym: str) -> str:
            y, m = ym.split("-")
            return f"{int(y) - 1}-{m}"

        components = []
        exports_ntd_latest = None
        for kw, label, grp in comp_specs:
            col_i = next((i for i, h in enumerate(comp_hdr) if kw in h), None)
            if col_i is None:
                continue
            pts = []
            for ym in ordered_yms:
                v = parse_float(by_ym[ym][col_i]) if col_i < len(by_ym[ym]) else None
                py = prev_year_ym(ym)
                vp = parse_float(by_ym[py][col_i]) if (py in by_ym and col_i < len(by_ym[py])) else None
                if v is not None and vp is not None and vp != 0:
                    yoy = round((v / vp - 1.0) * 100.0, 2)
                    pts.append((ym, yoy, v))
            if len(pts) >= 2:
                curr_ym, curr_yoy, curr_raw = pts[-1]
                prev_ym, prev_yoy, _ = pts[-2]
                components.append({
                    "name": label,
                    "group": grp,
                    "month": curr_ym,
                    "prev_month": prev_ym,
                    "prev": prev_yoy,
                    "curr": curr_yoy,
                    "unit": "%",
                    "raw_val": round(curr_raw, 2),
                })
                if kw == "海關出口值":
                    exports_ntd_latest = {"month": curr_ym, "ntd_bn": round(curr_raw, 1), "yoy_pct": curr_yoy}
        tw_live["ndc_components_auto"] = components
        if exports_ntd_latest:
            tw_live["customs_exports_ntd"] = exports_ntd_latest

        # 3) 領先指標構成項目.csv (外銷訂單動向指數 + 名目半導體設備進口)
        lead_rows = list(csv.reader(io.StringIO(zf.read("領先指標構成項目.csv").decode("utf-8-sig"))))
        lead_hdr = lead_rows[0]
        idx_ord = next((i for i, h in enumerate(lead_hdr) if "外銷訂單動向" in h), None)
        idx_semi = next((i for i, h in enumerate(lead_hdr) if "半導體設備進口" in h), None)
        lead_map = {fmt_ym(r[0]): r for r in lead_rows[1:] if r and r[0].strip()}
        lead_yms = [fmt_ym(r[0]) for r in lead_rows[1:] if r and r[0].strip()]
        extra_lead = {}
        if idx_ord is not None:
            pts = [(ym, parse_float(lead_map[ym][idx_ord])) for ym in lead_yms if idx_ord < len(lead_map[ym])]
            pts = [(ym, v) for ym, v in pts if v is not None]
            if pts:
                extra_lead["export_orders_diffusion"] = {"month": pts[-1][0], "val": round(pts[-1][1], 2), "prev": round(pts[-2][1], 2) if len(pts) >= 2 else None}
        if idx_semi is not None:
            pts = []
            for ym in lead_yms:
                v = parse_float(lead_map[ym][idx_semi]) if idx_semi < len(lead_map[ym]) else None
                py = prev_year_ym(ym)
                vp = parse_float(lead_map[py][idx_semi]) if (py in lead_map and idx_semi < len(lead_map[py])) else None
                if v is not None and vp is not None and vp != 0:
                    pts.append((ym, round((v / vp - 1.0) * 100.0, 2), round(v / 1000.0, 1)))
            if pts:
                extra_lead["semi_equip_import"] = {"month": pts[-1][0], "yoy_pct": pts[-1][1], "ntd_bn": pts[-1][2]}
        tw_live["ndc_leading_extras"] = extra_lead
    except Exception as e:
        tw_live["errors"].append(f"NDC_6099: {e}")
        print(f"ERR TW_NDC_6099        : {e}")

    # --- Dataset 6100: Taiwan PMI / NMI CSV ---
    try:
        meta6100 = json.loads(curl_bytes("https://data.gov.tw/api/v2/rest/dataset/6100", 20).decode("utf-8"))
        csv_url = meta6100["result"]["distribution"][0]["resourceDownloadUrl"]
        pmi_rows = list(csv.reader(io.StringIO(curl_bytes(csv_url, 25).decode("utf-8-sig"))))
        pmi_pts = []
        for r in pmi_rows[1:]:
            if len(r) < 3:
                continue
            ym = fmt_ym(r[0])
            pmi_v = parse_float(r[1])
            nmi_v = parse_float(r[2])
            if pmi_v is not None or nmi_v is not None:
                pmi_pts.append({"ym": ym, "pmi": pmi_v, "nmi": nmi_v})
        if len(pmi_pts) >= 2:
            cur, prv = pmi_pts[-1], pmi_pts[-2]
            tw_live["pmi_auto"] = {
                "latest_month": cur["ym"],
                "mfg_pmi": cur["pmi"],
                "mfg_pmi_mom": round(cur["pmi"] - prv["pmi"], 1) if (cur["pmi"] is not None and prv["pmi"] is not None) else None,
                "nmi": cur["nmi"],
                "nmi_mom": round(cur["nmi"] - prv["nmi"], 1) if (cur["nmi"] is not None and prv["nmi"] is not None) else None,
                "history_dates": [x["ym"] for x in pmi_pts[-24:]],
                "history_pmi": [x["pmi"] for x in pmi_pts[-24:]],
                "history_nmi": [x["nmi"] for x in pmi_pts[-24:]],
            }
            print(f"OK TW_PMI_6100         : latest={cur['ym']} PMI={cur['pmi']} NMI={cur['nmi']}")
    except Exception as e:
        tw_live["errors"].append(f"NDC_6100: {e}")
        print(f"ERR TW_PMI_6100        : {e}")

    return tw_live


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

    tw_live = fetch_taiwan_ndc_live()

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
        "tw_live": tw_live,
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
    prev = {}
    if os.path.exists(out_path):
        try:
            prev = json.load(open(out_path, encoding="utf-8"))
        except Exception:
            prev = {}

    if not out["tw_live"].get("ndc_signal") and prev.get("tw_live", {}).get("ndc_signal"):
        out["tw_live"] = prev["tw_live"]

    # Safety guard: NEVER wipe valid US data if FRED fails (e.g. HTTP 403 / outage)
    if len(raw) < 20:
        if prev.get("latest", {}).get("ICSA"):
            print(f"\nWARN: Only {len(raw)}/{len(FRED_SERIES)} US FRED series fetched; preserving previous US data!")
            out["latest"] = prev["latest"]
            out["series"] = prev["series"]
        else:
            raise SystemExit(
                f"ABORT: Only {len(raw)}/{len(FRED_SERIES)} US FRED series fetched and no valid cached data exists. "
                "Please configure FRED_API_KEY in GitHub Secrets."
            )

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"\nSaved {len(raw)} US FRED + Taiwan NDC 6099/6100 live dataset -> {out_path}")


if __name__ == "__main__":
    main()
