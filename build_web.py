#!/usr/bin/env python3
"""
Builds a 100% self-contained, zero-CDN universal web dashboard (index.html)
combining 31 live US FRED series + live Taiwan NDC 6099/6100 open data.
"""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = BASE


def pack_payload():
    us = json.load(open(os.path.join(BASE, "macro_data.json"), encoding="utf-8"))
    tw_fallback_path = os.path.join(BASE, "taiwan_macro_data.json")
    tw_manual = json.load(open(tw_fallback_path, encoding="utf-8")) if os.path.exists(tw_fallback_path) else {}
    tw_live = us.get("tw_live") or {}

    # Merge live NDC 6099/6100 data over manual fallback cleanly
    tw = {
        "as_of": tw_live.get("fetched_at_utc") or tw_manual.get("as_of", ""),
        "auto_enabled": bool(tw_live.get("ndc_signal") or tw_live.get("pmi_auto")),
        "ndc_signal": tw_live.get("ndc_signal") or tw_manual.get("ndc_signal", {}),
        "ndc_components_auto": tw_live.get("ndc_components_auto") or [],
        "customs_exports_ntd": tw_live.get("customs_exports_ntd"),
        "ndc_leading_extras": tw_live.get("ndc_leading_extras") or {},
        "pmi_auto": tw_live.get("pmi_auto") or {},
        "manual_ref": {
            "mof_trade": tw_manual.get("mof_trade"),
            "export_orders": tw_manual.get("export_orders"),
            "pmi_notes": tw_manual.get("pmi"),
        },
    }

    ser = us["series"]

    def trim_ser(arr, min_ym, dec=2):
        return [[d[:7], round(v, dec)] for d, v in arr if d[:7] >= min_ym]

    q_keys = ["REAL_GDP_YOY", "NOM_GDP_YOY", "GDP_INV_IND", "REAL_PCE_Q_YOY", "REAL_INV_Q_YOY", "PROD_YOY", "REAL_PROF_YOY"]
    m_keys = [
        "REAL_PCE_M_YOY", "REAL_DPI_M_YOY", "REAL_RETAIL_YOY",
        "CPI_YOY", "CORE_CPI_YOY", "CORE_PCE_YOY", "PPI_YOY", "STICKY_CORE_CPI",
        "FEDFUNDS", "REAL_RATE", "DGS10", "HY_OAS",
        "IMP_YOY", "WTI", "ISRATIO", "DGORDER_YOY", "UNRATE",
        "JTSJOL", "PSAVERT", "HOUST", "TOTALSA",
    ]
    w_keys = ["ICSA_MA13", "ICSA_PCT_ABOVE_LOW", "SP500"]

    def pack_group(keys, min_ym, dec_map=None):
        trimmed = {k: dict(trim_ser(ser.get(k, []), min_ym, (dec_map or {}).get(k, 2))) for k in keys}
        dates = sorted({dt for m in trimmed.values() for dt in m.keys()})
        return {"d": dates, "v": {k: [trimmed[k].get(dt, None) for dt in dates] for k in keys}}

    def fmt_q(dt):
        return f"{dt[:4]} Q{(int(dt[5:7]) - 1) // 3 + 1}"

    q_set, m_set = set(q_keys), set(m_keys)
    lat = {}
    for k, v in us["latest"].items():
        if isinstance(v, list) and len(v) == 2:
            dt = fmt_q(v[0]) if k in q_set else (v[0][:7] if k in m_set else v[0])
            lat[k] = [dt, round(v[1], 2)]
        elif isinstance(v, float):
            lat[k] = round(v, 2)
        else:
            lat[k] = v

    return {
        "generated_at": us["generated_at_utc"],
        "us_latest": lat,
        "q": pack_group(q_keys, "2016-01"),
        "m": pack_group(m_keys, "2019-01", {"JTSJOL": 0, "HOUST": 0}),
        "w": pack_group(w_keys, "2017-01", {"ICSA_MA13": 0, "ICSA_PCT_ABOVE_LOW": 1, "SP500": 1}),
        "tw": tw,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-title" content="景氣循環儀錶板" />
  <title>景氣循環儀錶板｜IZAAX 美台總經硬數據全自動監控</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20viewBox='0%200%2064%2064'%3E%3Cdefs%3E%3ClinearGradient%20id='f1'%20x1='0'%20y1='1'%20x2='1'%20y2='0'%3E%3Cstop%20offset='0%25'%20stop-color='%230284c7'/%3E%3Cstop%20offset='100%25'%20stop-color='%23059669'/%3E%3C/linearGradient%3E%3ClinearGradient%20id='f2'%20x1='1'%20y1='0'%20x2='0'%20y2='1'%3E%3Cstop%20offset='0%25'%20stop-color='%23f59e0b'/%3E%3Cstop%20offset='100%25'%20stop-color='%23e11d48'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect%20x='1.5'%20y='1.5'%20width='61'%20height='61'%20rx='16'%20fill='%23fff'%20stroke='%23cbd5e1'%20stroke-width='2'/%3E%3Cpath%20d='M14%2035A18%2018%200%200%201%2044%2017'%20fill='none'%20stroke='url(%23f1)'%20stroke-width='8'%20stroke-linecap='round'/%3E%3Cpath%20d='M50%2029A18%2018%200%200%201%2020%2047'%20fill='none'%20stroke='url(%23f2)'%20stroke-width='8'%20stroke-linecap='round'/%3E%3Ccircle%20cx='32'%20cy='32'%20r='5.8'%20fill='%230f172a'/%3E%3C/svg%3E" />
  <style>
    :root {
      --bg: #0b0f17;
      --card: #121826;
      --card2: #0f1522;
      --border: #243047;
      --fg: #eef2f8;
      --muted: #93a2bd;
      --primary: #3b82f6;
      --primary-fg: #ffffff;
      --ok: #22c55e;
      --warn: #f59e0b;
      --err: #ef4444;
      --c1: #60a5fa;
      --c2: #34d399;
      --c3: #f59e0b;
      --c4: #f472b6;
      --c5: #a78bfa;
      --c6: #22d3ee;
    }
    html.light {
      --bg: #f4f6fa;
      --card: #ffffff;
      --card2: #f8fafc;
      --border: #d9e1ee;
      --fg: #0f172a;
      --muted: #52607a;
      --primary: #2563eb;
      --primary-fg: #ffffff;
      --ok: #15803d;
      --warn: #b45309;
      --err: #dc2626;
      --c1: #2563eb;
      --c2: #059669;
      --c3: #d97706;
      --c4: #db2777;
      --c5: #7c3aed;
      --c6: #0891b2;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; padding: 0;
      background: var(--bg); color: var(--fg);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", "PingFang TC", "Microsoft JhengHei", sans-serif;
      font-size: 14px; line-height: 1.55;
      -webkit-font-smoothing: antialiased;
    }
    .wrap { max-width: 1240px; margin: 0 auto; padding: 14px 12px 32px; display: flex; flex-direction: column; gap: 16px; }
    @media (min-width: 640px) { .wrap { padding: 20px 22px 40px; gap: 18px; } }
    .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px; }
    @media (min-width: 640px) { .card { padding: 20px; } }
    .subcard { background: var(--card2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; }
    .row-between { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
    .row { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-variant-numeric: tabular-nums; }
    .muted { color: var(--muted); }
    .xs { font-size: 12px; }
    .sm { font-size: 13px; }
    h1 { margin: 4px 0; font-size: 20px; line-height: 1.3; }
    @media (min-width: 640px) { h1 { font-size: 24px; } }
    h2 { margin: 4px 0; font-size: 17px; line-height: 1.35; }
    h3 { margin: 0 0 4px; font-size: 14px; line-height: 1.35; }
    .badge { display: inline-flex; align-items: center; padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 600; white-space: nowrap; }
    .b-ok { background: color-mix(in srgb, var(--ok) 16%, transparent); color: var(--ok); border: 1px solid color-mix(in srgb, var(--ok) 42%, transparent); }
    .b-warn { background: color-mix(in srgb, var(--warn) 18%, transparent); color: var(--warn); border: 1px solid color-mix(in srgb, var(--warn) 45%, transparent); }
    .b-err { background: color-mix(in srgb, var(--err) 16%, transparent); color: var(--err); border: 1px solid color-mix(in srgb, var(--err) 45%, transparent); }
    .b-muted { background: color-mix(in srgb, var(--muted) 15%, transparent); color: var(--muted); border: 1px solid var(--border); }
    .tabs { display: flex; gap: 8px; overflow-x: auto; white-space: nowrap; padding: 12px 0 2px; margin-top: 12px; border-top: 1px solid var(--border); -webkit-overflow-scrolling: touch; }
    .btn { background: var(--card2); color: var(--fg); border: 1px solid var(--border); border-radius: 9px; padding: 7px 13px; font-size: 13px; font-weight: 600; cursor: pointer; transition: 0.15s; }
    .btn:hover { border-color: var(--primary); }
    .btn[data-active="true"] { background: var(--primary); color: var(--primary-fg); border-color: var(--primary); }
    .btn-sm { padding: 5px 10px; font-size: 12px; }
    .hidden { display: none !important; }
    .grid { display: grid; gap: 14px; }
    .g-2 { grid-template-columns: 1fr; }
    .g-3 { grid-template-columns: 1fr; }
    .g-4 { grid-template-columns: repeat(2, 1fr); }
    @media (min-width: 640px) { .g-3 { grid-template-columns: repeat(2, 1fr); } }
    @media (min-width: 960px) {
      .g-2 { grid-template-columns: repeat(2, 1fr); }
      .g-3 { grid-template-columns: repeat(3, 1fr); }
      .g-4 { grid-template-columns: repeat(4, 1fr); }
      .span-2 { grid-column: span 2; }
    }
    .stage-cur { border-color: var(--warn) !important; background: color-mix(in srgb, var(--warn) 14%, transparent) !important; }
    .table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    table { width: 100%; border-collapse: collapse; min-width: 620px; font-size: 13px; }
    th, td { padding: 10px 8px; text-align: left; border-bottom: 1px solid var(--border); vertical-align: top; }
    th { font-size: 12px; color: var(--muted); font-weight: 600; }
    .tr-r { text-align: right; }
    .kpi-val { font-size: 20px; font-weight: 800; margin: 4px 0; }
    .chart-box { position: relative; width: 100%; margin-top: 6px; }
    .chart-tip {
      position: absolute; top: 8px; left: 54px; z-index: 20;
      background: var(--card); border: 1px solid var(--border); border-radius: 9px;
      padding: 7px 10px; font-size: 12px; pointer-events: none;
      box-shadow: 0 8px 24px rgba(0,0,0,0.28);
    }
    .legend { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 12px; margin-bottom: 6px; }
    .leg-item { display: inline-flex; align-items: center; gap: 6px; }
    .leg-dot { width: 12px; height: 4px; border-radius: 2px; display: inline-block; }
    select, input[type="number"] {
      width: 100%; padding: 9px 11px; border-radius: 9px;
      background: var(--card2); color: var(--fg); border: 1px solid var(--border); font-size: 14px;
    }
    input[type="range"] { width: 100%; accent-color: var(--primary); }
    .bar-stack { display: flex; height: 18px; border-radius: 999px; overflow: hidden; border: 1px solid var(--border); }
    .chip { display: inline-block; padding: 4px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--card2); font-size: 12px; font-weight: 500; }
    footer { font-size: 12px; color: var(--muted); display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; padding: 4px; }
  </style>
</head>
<body>
  <div class="wrap">
    <!-- HEADER -->
    <header class="card">
      <div class="row-between">
        <div>
          <div class="row">
            <span class="badge b-ok">美台雙端全自動更新 v2.2</span>
            <span class="xs muted mono" id="stamp"></span>
          </div>
          <h1>景氣循環儀錶板</h1>
          <div class="xs muted">全自動串接 31 項美國 FRED 官方硬數據 ＋ 台灣國發會開放資料（6099 景氣燈號＆細項 ＋ 6100 PMI/NMI），每週五自動同步更新。</div>
        </div>
        <div class="row">
          <div class="subcard xs"><div class="muted">S&amp;P 500</div><div class="mono" style="font-size:15px;font-weight:800" id="h-sp500">-</div></div>
          <div class="subcard xs"><div class="muted">10Y 美債</div><div class="mono" style="font-size:15px;font-weight:800;color:var(--err)" id="h-dgs10">-</div></div>
          <div class="subcard xs"><div class="muted" id="h-tw-lbl">台灣燈號</div><div class="mono" style="font-size:15px;font-weight:800" id="h-tw">-</div></div>
          <button class="btn btn-sm" id="theme-toggle" title="切換深淺色主題">☀️ / 🌙</button>
        </div>
      </div>

      <nav class="tabs" role="tablist">
        <button class="btn" data-tab="overview" data-active="true">① 總覽與景氣位階</button>
        <button class="btn" data-tab="us">② 美國硬數據照妖鏡</button>
        <button class="btn" data-tab="inflation">③ 通膨・長波與股債開關</button>
        <button class="btn" data-tab="taiwan">④ 台灣燈號拆解＆PMI</button>
        <button class="btn" data-tab="audit2027">⑤ 2026–2027 體檢與三情境</button>
        <button class="btn" data-tab="calc">⑥ 榮景階梯持股計算機</button>
      </nav>
    </header>

    <!-- TAB 1: OVERVIEW -->
    <section id="tab-overview" class="tab-panel grid" style="gap:16px">
      <div class="card">
        <div class="row" style="margin-bottom:6px" id="diag-badges"></div>
        <h2 id="diag-title">目前位階：景氣「榮景期（中段偏後・實體極強但通膨反撲＋二次升息）」</h2>
        <p class="sm muted" style="margin:6px 0 12px" id="diag-desc"></p>
        <div class="grid g-4">
          <div class="subcard xs"><strong>① 復甦期</strong><div class="muted">去庫存尾聲・買在高通膨</div></div>
          <div class="subcard xs"><strong>② 成長期 (2023–25)</strong><div class="muted">所得&gt;消費・似易實難震盪</div></div>
          <div class="subcard xs stage-cur"><strong style="color:var(--warn)">③ 榮景期 ● 目前</strong><div>初領失業金探低＋通膨升溫・啟動階梯控倉</div></div>
          <div class="subcard xs"><strong>④ 衰退期 (未觸發)</strong><div class="muted">消費二度陡降・大舉切長債</div></div>
        </div>
      </div>

      <div class="grid g-3" id="kpi-grid"></div>

      <div class="card">
        <div class="row-between" style="margin-bottom:10px">
          <h3>五大照妖鏡實時記分板：分辨「多頭假摔」vs.「真牛轉熊」</h3>
          <div class="row" id="score-badges"></div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>監控維度</th><th>最新實時硬數據</th><th>燈號</th><th>愛榭克 v2.0 判讀與操作含義</th></tr>
            </thead>
            <tbody id="score-body"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 2: US CHARTS -->
    <section id="tab-us" class="tab-panel hidden grid" style="gap:14px">
      <div class="card row-between" style="padding:12px 16px">
        <div class="row">
          <span class="xs muted" style="font-weight:600">時間區間：</span>
          <button class="btn btn-sm range-btn" data-range="3Y">近 3 年</button>
          <button class="btn btn-sm range-btn" data-range="5Y" data-active="true">近 5 年 (2022–26)</button>
          <button class="btn btn-sm range-btn" data-range="ALL">完整區間 (2016–26)</button>
        </div>
        <label class="xs muted row" style="cursor:pointer;user-select:none">
          <input type="checkbox" id="clip-covid" checked /> 截斷 2020 疫情極端離群值（更清晰檢視近年斜率）
        </label>
      </div>
      <div class="grid g-2">
        <div class="card">
          <div class="row-between"><h3>A. 初領失業金 3M 均線＆距 24M 低點增幅</h3><span class="badge b-ok" id="b-icsa">護城河穩固</span></div>
          <div class="xs muted">防跨時代漂移指標：距 24M 低點增幅警戒線 +15%</div>
          <div id="ch-icsa" class="chart-box"></div>
        </div>
        <div class="card">
          <div class="row-between"><h3>B. GDP 兩階段逃頂：民間投資 vs. 民間消費 (70%)</h3><span class="badge b-ok">兩階段檢核</span></div>
          <div class="xs muted">警訊 1：民間投資率先轉弱；警訊 2：占 70% 民間消費二度陡降</div>
          <div id="ch-gdp" class="chart-box"></div>
        </div>
        <div class="card">
          <div class="row-between"><h3>C. 內需透支檢核：實質 PCE vs. 所得 DPI＆儲蓄率</h3><span class="badge b-warn">消費 vs. 所得</span></div>
          <div class="xs muted">消費長期高於所得＝消耗儲蓄，須防後續內需動能彎頭</div>
          <div id="ch-cons" class="chart-box"></div>
        </div>
        <div class="card">
          <div class="row-between"><h3>D. 美國商品進口額 YoY vs. WTI 原油價格</h3><span class="badge b-warn">原油雙面諜</span></div>
          <div class="xs muted">緊盯油價衝破 $100 是否排擠非石油消費品與資本財進口</div>
          <div id="ch-imp" class="chart-box"></div>
        </div>
        <div class="card span-2">
          <div class="row-between"><h3>E. 就業深度與利率敏感部門：JOLTS 職缺・新屋開工・汽車銷售</h3><span class="badge b-warn">就業／車房對照</span></div>
          <div class="xs muted">同步追蹤 JOLTS 勞動力需求與受高利率影響最直接的車市、房市動能</div>
          <div id="ch-extra" class="chart-box"></div>
        </div>
      </div>
    </section>

    <!-- TAB 3: INFLATION & BOND -->
    <section id="tab-inflation" class="tab-panel hidden grid" style="gap:14px">
      <div class="card">
        <h3>股債切換開關即時校驗：經典「3% + 2%」vs. v2.0 動態防呆規則</h3>
        <div class="grid g-3" style="margin-top:10px" id="bond-switch-cards"></div>
      </div>
      <div class="grid g-2">
        <div class="card">
          <div class="row-between"><h3>F. 通膨傳導鏈：PPI → CPI → Core PCE → 黏性通膨</h3><span class="badge b-err" id="b-inf">通膨監控</span></div>
          <div class="xs muted">原物料/PPI 領先 CPI 與 Core PCE，黏性通膨是最落後指標</div>
          <div id="ch-inf" class="chart-box"></div>
        </div>
        <div class="card">
          <div class="row-between"><h3>G. 利率與信用利差：Fed・10Y 殖利率・實質利率・HY OAS</h3><span class="badge b-warn">利率＆信用</span></div>
          <div class="xs muted">實質利率（Fed−CPI）與 10Y 殖利率決定長債與股市估值壓力</div>
          <div id="ch-rate" class="chart-box"></div>
        </div>
        <div class="card span-2">
          <div class="row-between"><h3>H. 長波雙引擎：GDP 投資指標（名目−實質）・勞動生產力・企業實質盈利</h3><span class="badge b-warn">生產力 vs. 通膨循環</span></div>
          <div class="xs muted">GDP 投資指標連季 &gt;3% 代表通膨吃掉實質成長、貨幣效率惡化</div>
          <div id="ch-long" class="chart-box"></div>
        </div>
      </div>
    </section>

    <!-- TAB 4: TAIWAN -->
    <section id="tab-taiwan" class="tab-panel hidden grid" style="gap:14px">
      <div class="grid g-2">
        <div class="card">
          <div class="row-between"><h3 id="tw-ndc-title">I. 台灣國發會景氣對策信號（近 24 個月・全自動更新）</h3><span class="badge b-err" id="tw-ndc-badge">-</span></div>
          <div class="xs muted" id="tw-ndc-sub">自動串接政府開放資料 6099；緊盯高基期紅燈何時斜率轉折跌向綠燈 (23–31)</div>
          <div id="ch-tw" class="chart-box"></div>
        </div>
        <div class="card">
          <div class="row-between"><h3 id="tw-pmi-title">J. 台灣製造業 PMI vs. 非製造業 NMI（近 24 個月・全自動更新）</h3><span class="badge b-warn" id="tw-pmi-badge">-</span></div>
          <div class="xs muted" id="tw-pmi-sub">自動串接政府開放資料 6100；50% 為榮枯分水嶺</div>
          <div id="ch-tw-pmi" class="chart-box"></div>
        </div>
      </div>

      <div class="grid g-3" id="tw-summary-cards"></div>

      <div class="card">
        <div class="row-between" style="margin-bottom:10px">
          <div>
            <h3>照妖鏡 2：國發會景氣構成項目「實體基本面 vs. 金融面」全自動拆解（資料集 6099）</h3>
            <div class="xs muted">依國發會開放資料原始月數值自動計算年增率（YoY）；若最新月部分落後項目尚未公布，自動顯示最新已公布月份。</div>
          </div>
          <span class="badge b-ok">自動抓取 6099</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>分類</th><th>構成項目</th><th>資料月份</th><th class="tr-r">前月 YoY</th><th class="tr-r">最新 YoY</th><th class="tr-r">月變動</th></tr>
            </thead>
            <tbody id="tw-body"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 5: 2026-2027 AUDIT & 3 SCENARIOS -->
    <section id="tab-audit2027" class="tab-panel hidden grid" style="gap:14px">
      <div class="card">
        <h3>2026/07 年中分享會論點 × 最新實時硬數據核對（去迎合檢核）</h3>
        <div class="table-wrap" style="margin-top:10px">
          <table>
            <thead>
              <tr><th>2026/07 分享會核心論點</th><th>最新實時硬數據</th><th>判定</th></tr>
            </thead>
            <tbody id="audit-body"></tbody>
          </table>
        </div>
      </div>

      <div class="grid g-3">
        <div class="card">
          <div class="row-between"><h3>情境 A：油價回穩・榮景續航</h3><span class="badge b-ok">機率 ~50%</span></div>
          <p class="xs muted">WTI 穩在 $85 以下、2027Q1 Core PCE 回落 &lt;3%、Fed 停止升息、ICSA &lt;21.5 萬。</p>
          <div class="subcard xs"><strong>配置行動：</strong>股票 50% (30–70%) 抱牢美台核心 ETF；債券 40% 限 5Y 以下短債吃息；黃金 10%。</div>
        </div>
        <div class="card">
          <div class="row-between"><h3>情境 B：通膨黏著・高利率殺估值</h3><span class="badge b-warn">機率 ~35%</span></div>
          <p class="xs muted">WTI 再破 $100 或 Core PCE &gt;3.5%、Fed 續升至 4.25%+、10Y 站穩 5.2%+，高估值面臨 -15%~-25% 修正。</p>
          <div class="subcard xs"><strong>配置行動：</strong>股票壓至階梯下緣 30%（轉能源/金融/定價權龍頭）；債券 55% 嚴守超短債；黃金 15%。</div>
        </div>
        <div class="card">
          <div class="row-between"><h3>情境 C：真牛轉熊・衰退確認</h3><span class="badge b-err">機率 ~15% (未觸發)</span></div>
          <p class="xs muted">至少 3 項共振：① ICSA 距低點 &gt;+15% ② PCE 二度陡降 &lt;1% ③ Core 通膨轉弱 ④ 台灣逼近綠燈。</p>
          <div class="subcard xs"><strong>配置行動：</strong>股票壓至 0–15%；債券 70% 正式大舉切換為長天期美國公債 (TLT/EDV)；黃金 15%。</div>
        </div>
      </div>
    </section>

    <!-- TAB 6: CALCULATOR -->
    <section id="tab-calc" class="tab-panel hidden grid g-2">
      <div class="card grid" style="gap:12px;align-content:start">
        <div>
          <h3>互動式「景氣循環現貨配置＆榮景階梯」試算器</h3>
          <div class="xs muted">依《IZZAX2020》後期階梯上限（70→50→30→15%）與全週期債/金修正規則計算，專供無槓桿現貨部位。</div>
        </div>
        <div>
          <label class="xs muted" style="display:block;margin-bottom:5px;font-weight:600">選擇目前景氣位階：</label>
          <select id="calc-stage">
            <option value="recovery">① 復甦期（藍燈轉折・賣長債重壓股票）</option>
            <option value="growth">② 成長期（穩健擴張・抱股＋短債/信用債）</option>
            <option value="boom1">③-1 榮景第 1 年（目標 70%｜區間 50–90%）</option>
            <option value="boom2" selected>③-2 榮景第 2 年・目前參考（目標 50%｜區間 30–70%）</option>
            <option value="boom3">③-3 榮景第 3 年（目標 30%｜區間 10–50%）</option>
            <option value="boom4">③-4 榮景第 4 年末段（目標 15%｜區間 0–30%）</option>
            <option value="recession">④ 衰退期（消費陡降確認・重壓長債＋黃金）</option>
          </select>
        </div>
        <div>
          <label class="xs muted" style="display:block;margin-bottom:5px;font-weight:600">無槓桿現貨總資金（萬元新台幣）：</label>
          <input id="calc-cap" type="number" min="10" step="50" value="1000" class="mono" />
        </div>
        <div>
          <div class="row-between xs" style="margin-bottom:4px">
            <span class="muted" style="font-weight:600">微調持股風險偏好（合法區間內）：</span>
            <strong class="mono" id="calc-eq-lbl">50%</strong>
          </div>
          <input id="calc-slider" type="range" min="30" max="70" value="50" />
          <div class="row-between xs muted mono"><span id="c-min">下限 30%</span><span id="c-mid">中樞 50%</span><span id="c-max">上限 70%</span></div>
        </div>
      </div>

      <div class="card grid" style="gap:12px;align-content:start">
        <div class="row-between"><h3 id="c-title">配置輸出</h3><span class="badge b-warn" id="c-tag">-</span></div>
        <div class="bar-stack" id="c-bar"></div>
        <div class="grid g-3" id="c-cards"></div>
        <div class="subcard xs">
          <strong style="display:block;margin-bottom:4px">操作守則＆美股 11 大類股強弱輪動</strong>
          <div class="muted" id="c-play"></div>
          <div class="row" style="margin-top:8px" id="c-sec"></div>
        </div>
      </div>
    </section>

    <footer>
      <span>全自動資料源：US FRED (31 項官方 CSV) ＋ 台灣政府資料開放平臺（國發會 6099 景氣指標與燈號、6100 臺灣 PMI/NMI）。</span>
      <span>支援 iPhone / Android / 平板 / 電腦瀏覽・每週五自動同步更新</span>
    </footer>
  </div>

  <script>
    const DATA = __PAYLOAD_JSON__;
    let currentRange = '5Y';
    let clipCovid = true;

    const savedTheme = localStorage.getItem('izaax_theme');
    if (savedTheme === 'light' || (!savedTheme && window.matchMedia('(prefers-color-scheme: light)').matches)) {
      document.documentElement.classList.add('light');
    }
    document.getElementById('theme-toggle').addEventListener('click', () => {
      document.documentElement.classList.toggle('light');
      localStorage.setItem('izaax_theme', document.documentElement.classList.contains('light') ? 'light' : 'dark');
      renderAllCharts();
      updateCalc(false);
    });

    function cssVar(n) { return getComputedStyle(document.documentElement).getPropertyValue(n).trim(); }
    function lightBadgeCls(light) {
      if (!light) return 'b-muted';
      if (light.includes('紅') && !light.includes('黃')) return 'b-err';
      if (light.includes('黃')) return 'b-warn';
      return 'b-ok';
    }
    function lightTextColor(light) {
      if (!light) return 'var(--fg)';
      if (light.includes('紅') && !light.includes('黃')) return 'var(--err)';
      if (light.includes('黃')) return 'var(--warn)';
      return 'var(--ok)';
    }

    function renderDynamic() {
      const L = DATA.us_latest, TW = DATA.tw;
      const ndc = TW.ndc_signal || {};
      const pmi = TW.pmi_auto || {};
      const expNtd = TW.customs_exports_ntd || {};
      const extras = TW.ndc_leading_extras || {};

      document.getElementById('stamp').textContent = `自動更新：${DATA.generated_at} ｜ 國發會燈號：${ndc.latest_month || '-'} ｜ 台灣 PMI：${pmi.latest_month || '-'}`;
      document.getElementById('h-sp500').textContent = L.SP500 ? L.SP500[1].toLocaleString() : '-';
      document.getElementById('h-dgs10').textContent = L.DGS10 ? L.DGS10[1].toFixed(2) + '%' : '-';

      const twHdr = document.getElementById('h-tw');
      document.getElementById('h-tw-lbl').textContent = `台灣燈號 (${ndc.latest_month || '-'})`;
      twHdr.textContent = `${ndc.score ?? '-'}分・連${ndc.streak_months ?? '-'}${ndc.light ? ndc.light.replace('燈','') : ''}`;
      twHdr.style.color = lightTextColor(ndc.light);

      // Dynamic diagnosis badges & description
      const icsaPct = L.ICSA_PCT_ABOVE_24M_LOW ? L.ICSA_PCT_ABOVE_24M_LOW[1] : 0;
      const icsaOk = icsaPct < 15;
      const cpiGtGdp = L.CPI_YOY && L.REAL_GDP_YOY && L.CPI_YOY[1] > L.REAL_GDP_YOY[1];
      document.getElementById('diag-badges').innerHTML = `
        <span class="badge b-warn">即時自動診斷</span>
        <span class="badge ${cpiGtGdp ? 'b-err' : 'b-ok'}">長波檢核：CPI ${L.CPI_YOY[1]}% ${cpiGtGdp ? '>' : '<='} Real GDP ${L.REAL_GDP_YOY[1]}%</span>
        <span class="badge ${icsaOk ? 'b-ok' : 'b-err'}">就業護城河：ICSA ${(L.ICSA[1]/1000).toFixed(1)}K (距低點 +${icsaPct}%)</span>
      `;
      document.getElementById('diag-desc').innerHTML = `
        <strong style="color:var(--fg)">即時硬數據摘要：</strong>
        美國初領失業金 <strong>${(L.ICSA[1]/1000).toFixed(1)}K</strong>（3M 均線 ${(L.ICSA_MA13[1]/1000).toFixed(1)}K，距 24M 低點 +${icsaPct}%）、JOLTS <strong>${(L.JTSJOL[1]/10).toFixed(1)} 萬</strong>、民間投資 <strong>+${L.REAL_INV_Q_YOY[1]}%</strong>、實質消費 <strong>+${L.REAL_PCE_M_YOY[1]}%</strong>（對比可支配所得 +${L.REAL_DPI_M_YOY[1]}%）；
        通膨端 Core PCE <strong>${L.CORE_PCE_YOY[1]}%</strong>、PPI <strong>+${L.PPI_YOY[1]}%</strong>、Fed 利率 <strong>${L.FEDFUNDS[1]}%</strong>、10Y 殖利率 <strong>${L.DGS10[1]}%</strong>（實質利率 ${L.REAL_RATE[1]}%）；
        台灣最新國發會燈號 <strong>${ndc.score} 分（${ndc.light}，連 ${ndc.streak_months} 個月）</strong>、台幣計價海關出口 <strong>+${expNtd.yoy_pct ?? '-'}% YoY</strong>、最新 PMI <strong>${pmi.mfg_pmi ?? '-'}%</strong>（NMI ${pmi.nmi ?? '-'}%）。
      `;

      // 6 KPI Cards
      const kpis = [
        { t:'美國初領失業金 (ICSA)', v:`${(L.ICSA[1]/1000).toFixed(1)}K`, s:`3M均線 ${(L.ICSA_MA13[1]/1000).toFixed(1)}K｜距低點 +${icsaPct}%｜JOLTS ${(L.JTSJOL[1]/10).toFixed(1)}萬`, d:L.ICSA[0], cls:icsaOk?'b-ok':'b-err', b:icsaOk?'🟢 護城河穩固':'🔴 反轉警戒' },
        { t:'美國實質消費 vs. 所得', v:`+${L.REAL_PCE_M_YOY[1]}% / +${L.REAL_DPI_M_YOY[1]}%`, s:`儲蓄率 ${L.PSAVERT[1]}%｜實質零售 +${L.REAL_RETAIL_YOY[1]}%`, d:L.REAL_PCE_M_YOY[0], cls:L.REAL_PCE_M_YOY[1]>L.REAL_DPI_M_YOY[1]?'b-warn':'b-ok', b:L.REAL_PCE_M_YOY[1]>L.REAL_DPI_M_YOY[1]?'🟡 消費>所得':'🟢 所得健康' },
        { t:'美國實質 GDP & 民間投資', v:`+${L.REAL_GDP_YOY[1]}% / +${L.REAL_INV_Q_YOY[1]}%`, s:`企業實質盈利 +${L.REAL_PROF_YOY[1]}%｜勞動生產力 +${L.PROD_YOY[1]}%`, d:L.REAL_GDP_YOY[0], cls:L.REAL_INV_Q_YOY[1]>=0?'b-ok':'b-warn', b:L.REAL_INV_Q_YOY[1]>=0?'🟢 無衰退':'🟡 投資轉弱' },
        { t:'通膨傳導鏈 & 實質利率', v:`Core PCE ${L.CORE_PCE_YOY[1]}%｜CPI ${L.CPI_YOY[1]}%`, s:`PPI +${L.PPI_YOY[1]}%｜Fed ${L.FEDFUNDS[1]}%｜實質利率 ${L.REAL_RATE[1]}%`, d:L.CPI_YOY[0], cls:L.CORE_PCE_YOY[1]>=3.0?'b-err':'b-warn', b:L.REAL_RATE[1]<0?'🔴 負實質利率':'🟡 緊盯通膨' },
        { t:'台灣國發會景氣對策信號', v:`${ndc.score} 分（${ndc.light}）`, s:`連 ${ndc.streak_months} 月｜領先 ${ndc.leading_index_no_trend} (${ndc.leading_mom_pct>=0?'+':''}${ndc.leading_mom_pct}%)`, d:ndc.latest_month, cls:lightBadgeCls(ndc.light), b:`${ndc.light} (${ndc.score>=38?'高基期':'常態'})` },
        { t:'台灣海關出口 & 製造業 PMI', v:`出口 +${expNtd.yoy_pct ?? '-'}%｜PMI ${pmi.mfg_pmi ?? '-'}%`, s:`台幣出口 ${expNtd.ntd_bn ?? '-'}B｜PMI 月變 ${pmi.mfg_pmi_mom>=0?'+':''}${pmi.mfg_pmi_mom}｜NMI ${pmi.nmi}%`, d:pmi.latest_month || expNtd.month, cls:(pmi.mfg_pmi>=50 && pmi.mfg_pmi_mom<0)?'b-warn':(pmi.mfg_pmi>=50?'b-ok':'b-err'), b:pmi.mfg_pmi>=50?(pmi.mfg_pmi_mom<0?'🟡 擴張放緩':'🟢 擴張加速'):'🔴 跌破榮枯線' }
      ];
      document.getElementById('kpi-grid').innerHTML = kpis.map(k => `
        <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;gap:6px">
          <div class="row-between"><span class="xs muted" style="font-weight:600">${k.t}</span><span class="badge ${k.cls}">${k.b}</span></div>
          <div class="kpi-val mono">${k.v}</div>
          <div class="row-between xs muted" style="border-top:1px solid var(--border);padding-top:6px">
            <span>${k.s}</span><span class="mono">${k.d}</span>
          </div>
        </div>
      `).join('');

      // 5-Mirror Scorecard
      const rows = [
        ['1. 美國初領失業金 & JOLTS', `ICSA ${(L.ICSA[1]/1000).toFixed(1)}K (+${icsaPct}%)｜JOLTS ${(L.JTSJOL[1]/10).toFixed(1)} 萬`, icsaOk?'b-ok':'b-err', icsaOk?'🟢 安全':'🔴 警戒', icsaOk?'未觸發 3M MA 反轉 +15% 警戒，榮景護城河仍穩固。':'3M MA 顯著墊高，已觸發榮景末段警戒！'],
        ['2. 美國 GDP 兩階段＆儲蓄車房', `投資 +${L.REAL_INV_Q_YOY[1]}%｜PCE +${L.REAL_PCE_M_YOY[1]}% vs 所得 +${L.REAL_DPI_M_YOY[1]}%｜儲蓄 ${L.PSAVERT[1]}%`, L.REAL_PCE_M_YOY[1]>L.REAL_DPI_M_YOY[1]?'b-warn':'b-ok', L.REAL_PCE_M_YOY[1]>L.REAL_DPI_M_YOY[1]?'🟡 警戒':'🟢 健康', '無衰退斷裂，惟消費增速高於所得（透支儲蓄）且車市、房市受高利率壓抑。'],
        ['3. 美國進口額 & 原油雙面諜', `商品進口 +${L.IMP_YOY[1]}%｜WTI $${L.WTI[1]}`, L.WTI[1]>=95?'b-err':(L.WTI[1]>=80?'b-warn':'b-ok'), L.WTI[1]>=95?'🔴 排擠警戒':(L.WTI[1]>=80?'🟡 留意油價':'🟢 油價溫和'), '美國總進口強勁擴張；須持續留意 WTI 是否再度突破 $100 排擠消費品進口。'],
        ['4. 通膨傳導・貨幣效率・股債開關', `Core PCE ${L.CORE_PCE_YOY[1]}%｜GDP投資指標 ${L.GDP_INV_IND[1]}%｜Fed ${L.FEDFUNDS[1]}%｜10Y ${L.DGS10[1]}%`, L.REAL_RATE[1]<0?'b-err':'b-warn', L.REAL_RATE[1]<0?'🔴 過熱避長債':'🟡 關注通膨', '實質利率轉負且通膨偏高，長天期美債風險極高，債券部位嚴格停泊 5Y 以下短債。'],
        ['5. 台灣實體基本面 & PMI (自動)', `燈號 ${ndc.score}分(${ndc.light})｜出口 +${expNtd.yoy_pct ?? '-'}%｜PMI ${pmi.mfg_pmi ?? '-'}% (${pmi.mfg_pmi_mom>=0?'+':''}${pmi.mfg_pmi_mom})`, (ndc.score>=38 && pmi.mfg_pmi_mom<0)?'b-warn':(ndc.score<=31?'b-err':'b-ok'), ndc.score>=38?'🟡 高基期鈍化':(ndc.score<=31?'🔴 逼近綠燈':'🟢 穩健擴張'), '實體面出口與設備進口極強，但須防連紅高基期斜率走平與 PMI 擴張速度放緩。']
      ];
      const nOk = rows.filter(r => r[2]==='b-ok').length, nW = rows.filter(r => r[2]==='b-warn').length, nE = rows.filter(r => r[2]==='b-err').length;
      document.getElementById('score-badges').innerHTML = `<span class="badge b-ok">${nOk} 安全</span><span class="badge b-warn">${nW} 警戒</span><span class="badge b-err">${nE} 過熱/紅燈</span>`;
      document.getElementById('score-body').innerHTML = rows.map(r => `<tr><td><strong>${r[0]}</strong></td><td class="mono xs">${r[1]}</td><td><span class="badge ${r[2]}">${r[3]}</span></td><td class="xs muted">${r[4]}</td></tr>`).join('');

      // Bond Switch Cards
      const sumMagic = +(L.REAL_GDP_YOY[1] + L.CORE_CPI_YOY[1]).toFixed(2);
      document.getElementById('bond-switch-cards').innerHTML = `
        <div class="subcard xs">
          <div class="row-between"><strong>① 經典 3% + 2% 靜態檢核</strong><span class="badge ${sumMagic>5?'b-warn':'b-err'}">${sumMagic>5?'合計>5%':'合計<5%'}</span></div>
          <div class="mono" style="font-size:14px;font-weight:800;margin:6px 0">GDP ${L.REAL_GDP_YOY[1]}% + Core CPI ${L.CORE_CPI_YOY[1]}% = ${sumMagic}%</div>
          <div class="muted">2016–19 榮景 GDP 僅 2.1%–2.3% 卻大漲 +85%，不可單靠 3% 固定線提早清倉。</div>
        </div>
        <div class="subcard xs">
          <div class="row-between"><strong>② 利率與實質利率檢核</strong><span class="badge ${L.REAL_RATE[1]<0?'b-err':'b-warn'}">${L.REAL_RATE[1]<0?'長債逆風':'緊盯Fed'}</span></div>
          <div class="mono" style="font-size:14px;font-weight:800;margin:6px 0">Fed ${L.FEDFUNDS[1]}% ｜ 10Y ${L.DGS10[1]}% ｜ 實質 ${L.REAL_RATE[1]}%</div>
          <div class="muted">Core PCE ${L.CORE_PCE_YOY[1]}% 偏高壓抑降息空間；長天期美債仍面臨殖利率高檔震盪風險。</div>
        </div>
        <div class="subcard xs">
          <div class="row-between"><strong>③ v2.0 共振防呆結論</strong><span class="badge ${icsaOk?'b-ok':'b-err'}">${icsaOk?'未達換長債點':'進入切換區'}</span></div>
          <div class="mono" style="font-size:14px;font-weight:800;margin:6px 0">${icsaOk?'短債守息・靜待失業金與消費反轉':'分批啟動長債切換'}</div>
          <div class="muted">須同時滿足「ICSA 3M MA 反轉 +15%」且「核心通膨轉弱或消費二度陡降」，才切長天期美債。</div>
        </div>
      `;

      // Taiwan Tab headers & summary cards
      const twBadge = document.getElementById('tw-ndc-badge');
      twBadge.textContent = `${ndc.score} 分・連 ${ndc.streak_months} ${ndc.light ? ndc.light.replace('燈','') : ''} (${ndc.latest_month})`;
      twBadge.className = 'badge ' + lightBadgeCls(ndc.light);
      document.getElementById('tw-ndc-sub').textContent = `自動串接政府開放資料 6099；領先指標不含趨勢 ${ndc.leading_index_no_trend} (${ndc.leading_mom_pct>=0?'+':''}${ndc.leading_mom_pct}%)、同時指標 ${ndc.coincident_index_no_trend} (${ndc.coincident_mom_pct>=0?'+':''}${ndc.coincident_mom_pct}%)`;

      const pmiBadge = document.getElementById('tw-pmi-badge');
      pmiBadge.textContent = `PMI ${pmi.mfg_pmi}% (${pmi.mfg_pmi_mom>=0?'+':''}${pmi.mfg_pmi_mom}) ｜ NMI ${pmi.nmi}%`;
      pmiBadge.className = 'badge ' + (pmi.mfg_pmi>=50 ? (pmi.mfg_pmi_mom<0 ? 'b-warn' : 'b-ok') : 'b-err');

      const mref = TW.manual_ref || {};
      const semi = extras.semi_equip_import || {};
      const ordD = extras.export_orders_diffusion || {};
      document.getElementById('tw-summary-cards').innerHTML = `
        <div class="card xs">
          <div class="row-between"><span class="muted">海關出口值（自動 6099）</span><span class="badge b-ok">${expNtd.month || '-'}</span></div>
          <div class="mono" style="font-size:18px;font-weight:800;margin:5px 0">NT$ ${expNtd.ntd_bn ?? '-'} 十億 (+${expNtd.yoy_pct ?? '-'}%)</div>
          <div class="muted">${mref.mof_trade ? `美元參考 (${mref.mof_trade.latest_month})：$${mref.mof_trade.exports_usd_bn}B，對美占 ${mref.mof_trade.us_share_pct}%` : '依國發會開放資料自動計算台幣年增率'}</div>
        </div>
        <div class="card xs">
          <div class="row-between"><span class="muted">半導體設備進口 & 外銷訂單動向（自動 6099）</span><span class="badge b-ok">${semi.month || '-'}</span></div>
          <div class="mono" style="font-size:18px;font-weight:800;margin:5px 0">設備 +${semi.yoy_pct ?? '-'}% ｜ 訂單動向 ${ordD.val ?? '-'}</div>
          <div class="muted">名目半導體設備進口 NT$${semi.ntd_bn ?? '-'} 十億（訂單動向 &gt;50 表預期擴張，前月 ${ordD.prev ?? '-'}）</div>
        </div>
        <div class="card xs">
          <div class="row-between"><span class="muted">台灣 PMI / NMI（自動 6100）</span><span class="badge ${pmi.mfg_pmi>=50?'b-warn':'b-err'}">${pmi.latest_month || '-'}</span></div>
          <div class="mono" style="font-size:18px;font-weight:800;margin:5px 0">PMI ${pmi.mfg_pmi ?? '-'}% ｜ NMI ${pmi.nmi ?? '-'}%</div>
          <div class="muted">${mref.pmi_notes ? `細項參考 (${mref.pmi_notes.latest_month})：客戶存貨 ${mref.pmi_notes.customer_inventories}%、NMI 未來6月展望 ${mref.pmi_notes.nmi_future_6m}%` : '每月 1 號公布後自動同步'}</div>
        </div>
      `;

      // Taiwan auto components table
      const comps = TW.ndc_components_auto || [];
      document.getElementById('tw-body').innerHTML = comps.map(c => {
        const diff = +(c.curr - c.prev).toFixed(2);
        const gCls = c.group === '實體基本面' ? 'b-ok' : 'b-muted';
        return `<tr>
          <td><span class="badge ${gCls}">${c.group}</span></td>
          <td><strong>${c.name}</strong></td>
          <td class="mono xs muted">${c.month}</td>
          <td class="tr-r mono muted">${c.prev>0?'+':''}${c.prev}%</td>
          <td class="tr-r mono"><strong>${c.curr>0?'+':''}${c.curr}%</strong></td>
          <td class="tr-r mono" style="color:${diff>=0?'var(--ok)':'var(--warn)'}">${diff>0?'+':''}${diff}pt</td>
        </tr>`;
      }).join('');

      // Audit table
      document.getElementById('audit-body').innerHTML = [
        ['就業典型榮景（ICSA 21.8 萬、JOLTS 755 萬、生產力 >2%）', `ICSA ${(L.ICSA[1]/1000).toFixed(1)}K、JOLTS ${(L.JTSJOL[1]/10).toFixed(1)}萬、時薪 ${L.WAGE_YOY[1]}%、生產力 +${L.PROD_YOY[1]}%`, 'b-ok', '✅ 更強印證'],
        ['民間投資與耐久財升溫（榮景高峰未到）', `民間投資 +${L.REAL_INV_Q_YOY[1]}%、耐久財 +${L.DGORDER_YOY[1]}%、進口 +${L.IMP_YOY[1]}%`, 'b-ok', '✅ 加速印證'],
        ['通膨高點已過、金髮少女經濟（6月 CPI MoM -0.4%）', `PPI +${L.PPI_YOY[1]}%、CPI +${L.CPI_YOY[1]}%、Core PCE +${L.CORE_PCE_YOY[1]}%、Fed ${L.FEDFUNDS[1]}%`, 'b-err', '❌ 遭數據推翻'],
        ['美伊 60 天期限 8–9 月落底、原油不缺', `WTI 10 月衝破 $107.56，最新 $${L.WTI[1]}`, 'b-warn', '⚠️ 衝擊超預期'],
        ['2026H2 拉長美債 Duration（赤字見頂收斂）', `10Y 殖利率由 4.75% 飆破 5.29%，最新 ${L.DGS10[1]}%`, 'b-err', '❌ 嚴重逆風'],
        ['台灣 AI 單引擎爆發、聚焦美台贏者圈', `國發會 ${ndc.score} 分(${ndc.light})、台幣出口 +${expNtd.yoy_pct ?? '-'}%、PMI ${pmi.mfg_pmi ?? '-'}%`, 'b-warn', '✅實體 / 🟡先行']
      ].map(r => `<tr><td><strong>${r[0]}</strong></td><td class="mono xs">${r[1]}</td><td><span class="badge ${r[2]}">${r[3]}</span></td></tr>`).join('');
    }

    function sliceRange(dates, seriesArr) {
      const minYm = currentRange === '3Y' ? '2024-01' : (currentRange === '5Y' ? '2022-01' : '2016-01');
      const idx = [];
      for (let i = 0; i < dates.length; i++) if (dates[i] >= minYm) idx.push(i);
      return { dates: idx.map(i => dates[i]), series: seriesArr.map(s => ({ ...s, values: idx.map(i => s.values[i]) })) };
    }

    function drawChart(id, dates, seriesCfg, opts = {}) {
      const el = document.getElementById(id);
      if (!el || !dates || !dates.length) return;
      const sl = opts.noSlice ? { dates, series: seriesCfg } : sliceRange(dates, seriesCfg);
      const D = sl.dates, S = sl.series;
      const W = 620, H = opts.h || 255, pL = 48, pR = opts.dual ? 48 : 18, pT = 18, pB = 34;
      const pW = W - pL - pR, pH = H - pT - pB;

      function bounds(axis) {
        const vals = [];
        S.filter(s => (s.axis || 'L') === axis).forEach(s => s.values.forEach((v, i) => {
          if (v === null || v === undefined) return;
          if (clipCovid && !opts.noClip && D[i] >= '2020-03' && D[i] <= '2021-06') {
            if ((s.cMin !== undefined && v < s.cMin) || (s.cMax !== undefined && v > s.cMax)) return;
          }
          vals.push(v);
        }));
        (opts.refs || []).filter(r => (r.axis || 'L') === axis).forEach(r => vals.push(r.val));
        if (!vals.length) return [0, 10];
        let mn = Math.min(...vals), mx = Math.max(...vals);
        if (axis === 'L' && opts.yMin !== undefined) mn = Math.min(mn, opts.yMin);
        if (axis === 'L' && opts.yMax !== undefined) mx = Math.max(mx, opts.yMax);
        const sp = (mx - mn) || 1;
        return [mn - sp * 0.1, mx + sp * 0.1];
      }

      const [minL, maxL] = bounds('L');
      const [minR, maxR] = opts.dual ? bounds('R') : [0, 1];
      const xOf = i => pL + (D.length <= 1 ? 0 : (i / (D.length - 1)) * pW);
      const yOf = (v, ax = 'L') => {
        const [mn, mx] = ax === 'R' ? [minR, maxR] : [minL, maxL];
        const c = Math.max(mn, Math.min(mx, v));
        return pT + pH - ((c - mn) / (mx - mn)) * pH;
      };

      const bd = cssVar('--border'), mu = cssVar('--muted'), fg = cssVar('--fg');
      let grid = '', refs = '', xt = '', paths = '';
      for (let g = 0; g <= 4; g++) {
        const f = g / 4, y = pT + pH * (1 - f), vL = minL + (maxL - minL) * f;
        grid += `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${W-pR}" y2="${y.toFixed(1)}" stroke="${bd}" stroke-opacity="0.55" stroke-dasharray="3 3"/>`;
        grid += `<text x="${pL-6}" y="${(y+4).toFixed(1)}" text-anchor="end" fill="${mu}" font-size="12" font-family="monospace">${opts.fL?opts.fL(vL):vL.toFixed(1)}</text>`;
        if (opts.dual) {
          const vR = minR + (maxR - minR) * f;
          grid += `<text x="${W-pR+6}" y="${(y+4).toFixed(1)}" text-anchor="start" fill="${mu}" font-size="12" font-family="monospace">${opts.fR?opts.fR(vR):vR.toFixed(0)}</text>`;
        }
      }
      (opts.refs || []).forEach(r => {
        const y = yOf(r.val, r.axis || 'L'), col = cssVar(r.col || '--warn');
        refs += `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${W-pR}" y2="${y.toFixed(1)}" stroke="${col}" stroke-width="1.3" stroke-dasharray="5 4"/>`;
        refs += `<text x="${W-pR-4}" y="${(y-5).toFixed(1)}" text-anchor="end" fill="${col}" font-size="12" font-weight="600">${r.lbl}</text>`;
      });
      const isQ = (id === 'ch-gdp' || id === 'ch-long');
      const fmtLbl = d => isQ ? (d.slice(0,4) + ' Q' + (Math.floor((+d.slice(5,7)-1)/3)+1)) : d;
      const step = Math.max(1, Math.floor((D.length - 1) / 5));
      for (let i = 0; i < D.length; i += step) xt += `<text x="${xOf(i).toFixed(1)}" y="${H-8}" text-anchor="middle" fill="${mu}" font-size="12" font-family="monospace">${fmtLbl(D[i])}</text>`;
      if ((D.length - 1) % step > step / 2) xt += `<text x="${xOf(D.length-1).toFixed(1)}" y="${H-8}" text-anchor="end" fill="${mu}" font-size="12" font-family="monospace">${fmtLbl(D[D.length-1])}</text>`;

      S.forEach(s => {
        const col = cssVar(s.col); let d = '', open = false;
        s.values.forEach((v, i) => {
          if (v === null || v === undefined) { open = false; return; }
          d += (open ? 'L' : 'M') + `${xOf(i).toFixed(1)},${yOf(v, s.axis||'L').toFixed(1)}`;
          open = true;
        });
        paths += `<path d="${d}" fill="none" stroke="${col}" stroke-width="${s.w||2.2}" ${s.dash?'stroke-dasharray="5 3"':''} stroke-linejoin="round" stroke-linecap="round"/>`;
        for (let i = s.values.length - 1; i >= 0; i--) {
          if (s.values[i] !== null && s.values[i] !== undefined) {
            paths += `<circle cx="${xOf(i).toFixed(1)}" cy="${yOf(s.values[i], s.axis||'L').toFixed(1)}" r="3.5" fill="${col}"/>`;
            break;
          }
        }
      });

      const leg = `<div class="legend">${S.map(s => {
        const lv = [...s.values].reverse().find(v => v !== null && v !== undefined);
        return `<span class="leg-item"><span class="leg-dot" style="background:${cssVar(s.col)}"></span><span class="muted">${s.n}</span><strong class="mono">${lv!==undefined?(s.fmt?s.fmt(lv):lv):'-'}</strong></span>`;
      }).join('')}</div>`;

      el.innerHTML = `${leg}<div style="position:relative">
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;user-select:none">
          ${grid}${refs}${paths}${xt}
          <line class="xh" x1="0" y1="${pT}" x2="0" y2="${H-pB}" stroke="${fg}" stroke-opacity="0.35" stroke-dasharray="2 2" style="display:none"/>
          <rect class="hz" x="${pL}" y="${pT}" width="${pW}" height="${pH}" fill="transparent" style="cursor:crosshair"/>
        </svg>
        <div class="chart-tip hidden mono"></div>
      </div>`;

      const svg = el.querySelector('svg'), hz = svg.querySelector('.hz'), xh = svg.querySelector('.xh'), tip = el.querySelector('.chart-tip');
      const showAt = clientX => {
        const r = svg.getBoundingClientRect();
        const mx = ((clientX - r.left) / r.width) * W;
        const i = Math.max(0, Math.min(D.length - 1, Math.round(((mx - pL) / pW) * (D.length - 1))));
        const cx = xOf(i);
        xh.setAttribute('x1', cx); xh.setAttribute('x2', cx); xh.style.display = 'block';
        tip.innerHTML = `<div style="font-weight:700;margin-bottom:3px">${fmtLbl(D[i])}</div>` + S.map(s => {
          const v = s.values[i];
          return `<div style="display:flex;justify-content:space-between;gap:12px"><span style="color:${cssVar(s.col)}">● ${s.sh||s.n}</span><span>${v!==null&&v!==undefined?(s.fmt?s.fmt(v):v):'N/A'}</span></div>`;
        }).join('');
        tip.classList.remove('hidden');
        if (cx > W * 0.56) { tip.style.left = 'auto'; tip.style.right = '14px'; }
        else { tip.style.right = 'auto'; tip.style.left = '54px'; }
      };
      hz.addEventListener('mousemove', e => showAt(e.clientX));
      hz.addEventListener('touchmove', e => { if (e.touches[0]) showAt(e.touches[0].clientX); }, { passive: true });
      hz.addEventListener('mouseleave', () => { xh.style.display = 'none'; tip.classList.add('hidden'); });
    }

    function renderAllCharts() {
      drawChart('ch-icsa', DATA.w.d, [
        { n:'ICSA 3M均線', sh:'ICSA 3M', values:DATA.w.v.ICSA_MA13.map(v=>v?+(v/1000).toFixed(1):null), col:'--c1', axis:'L', cMax:350, fmt:v=>v+'K' },
        { n:'距 24M 低點%', sh:'距低點%', values:DATA.w.v.ICSA_PCT_ABOVE_LOW, col:'--c3', axis:'R', cMax:40, fmt:v=>'+'+v+'%', dash:true }
      ], { dual:true, fL:v=>v.toFixed(0)+'K', fR:v=>v.toFixed(0)+'%', refs:[{val:15,axis:'R',col:'--warn',lbl:'+15% 警戒'}] });

      drawChart('ch-gdp', DATA.q.d, [
        { n:'實質 GDP', values:DATA.q.v.REAL_GDP_YOY, col:'--c1', cMin:-3, cMax:7, fmt:v=>v+'%' },
        { n:'實質民間消費', values:DATA.q.v.REAL_PCE_Q_YOY, col:'--c2', cMin:-3, cMax:8, fmt:v=>v+'%' },
        { n:'實質民間投資', values:DATA.q.v.REAL_INV_Q_YOY, col:'--c4', cMin:-6, cMax:12, fmt:v=>v+'%', dash:true }
      ], { fL:v=>v.toFixed(1)+'%', refs:[{val:0,col:'--err',lbl:'0% 萎縮線'},{val:3,col:'--muted',lbl:'經典 3%'}] });

      drawChart('ch-cons', DATA.m.d, [
        { n:'實質 PCE', values:DATA.m.v.REAL_PCE_M_YOY, col:'--c1', cMin:-4, cMax:9, fmt:v=>v+'%' },
        { n:'可支配所得 DPI', values:DATA.m.v.REAL_DPI_M_YOY, col:'--c2', cMin:-6, cMax:9, fmt:v=>v+'%' },
        { n:'儲蓄率 (右軸)', sh:'儲蓄率', values:DATA.m.v.PSAVERT, col:'--c3', axis:'R', cMax:12, fmt:v=>v+'%', dash:true }
      ], { dual:true, fL:v=>v.toFixed(1)+'%', fR:v=>v.toFixed(0)+'%', refs:[{val:0,col:'--err',lbl:'0%'}] });

      drawChart('ch-imp', DATA.m.d, [
        { n:'美國商品進口 YoY', sh:'進口YoY', values:DATA.m.v.IMP_YOY, col:'--c1', axis:'L', cMin:-18, cMax:32, fmt:v=>v+'%' },
        { n:'WTI 原油 (右軸)', sh:'WTI', values:DATA.m.v.WTI, col:'--c3', axis:'R', fmt:v=>'$'+v }
      ], { dual:true, fL:v=>v.toFixed(0)+'%', fR:v=>'$'+v.toFixed(0), refs:[{val:100,axis:'R',col:'--err',lbl:'WTI $100 排擠警戒'}] });

      drawChart('ch-extra', DATA.m.d, [
        { n:'JOLTS 職缺 (萬, 左軸)', sh:'JOLTS', values:DATA.m.v.JTSJOL.map(v=>v?+(v/10).toFixed(1):null), col:'--c1', axis:'L', fmt:v=>v+'萬' },
        { n:'汽車年化銷量 (百萬, 右軸)', sh:'車銷', values:DATA.m.v.TOTALSA, col:'--c3', axis:'R', cMin:12, fmt:v=>v+'M' },
        { n:'新屋開工 (十萬, 右軸)', sh:'新屋', values:DATA.m.v.HOUST.map(v=>v?+(v/100).toFixed(2):null), col:'--c2', axis:'R', fmt:v=>(v*10).toFixed(0)+'萬', dash:true }
      ], { dual:true, h:240, fL:v=>v.toFixed(0)+'萬', fR:v=>v.toFixed(1) });

      drawChart('ch-inf', DATA.m.d, [
        { n:'PPI 原物料 (右軸)', sh:'PPI', values:DATA.m.v.PPI_YOY, col:'--c4', axis:'R', fmt:v=>v+'%', dash:true },
        { n:'名目 CPI', values:DATA.m.v.CPI_YOY, col:'--c3', axis:'L', fmt:v=>v+'%' },
        { n:'Core PCE', values:DATA.m.v.CORE_PCE_YOY, col:'--c1', axis:'L', fmt:v=>v+'%' },
        { n:'黏性核心通膨', sh:'Sticky', values:DATA.m.v.STICKY_CORE_CPI, col:'--c5', axis:'L', fmt:v=>v+'%' }
      ], { dual:true, noClip:true, fL:v=>v.toFixed(1)+'%', fR:v=>v.toFixed(0)+'%', refs:[{val:2,axis:'L',col:'--ok',lbl:'2% 目標'}] });

      drawChart('ch-rate', DATA.m.d, [
        { n:'FedFunds', values:DATA.m.v.FEDFUNDS, col:'--c1', fmt:v=>v+'%' },
        { n:'10Y 殖利率', values:DATA.m.v.DGS10, col:'--c3', fmt:v=>v+'%' },
        { n:'實質利率', values:DATA.m.v.REAL_RATE, col:'--c2', fmt:v=>v+'%' },
        { n:'HY OAS', values:DATA.m.v.HY_OAS, col:'--c5', fmt:v=>v+'%', dash:true }
      ], { noClip:true, fL:v=>v.toFixed(1)+'%', refs:[{val:0,col:'--err',lbl:'實質利率 0%'}] });

      drawChart('ch-long', DATA.q.d, [
        { n:'實質 GDP', values:DATA.q.v.REAL_GDP_YOY, col:'--c1', cMin:-3, cMax:7, fmt:v=>v+'%' },
        { n:'GDP 投資指標 (名目-實質)', sh:'貨幣效率', values:DATA.q.v.GDP_INV_IND, col:'--c3', fmt:v=>v+'%' },
        { n:'非農勞動生產力', sh:'生產力', values:DATA.q.v.PROD_YOY, col:'--c2', cMin:-3, cMax:5, fmt:v=>v+'%' },
        { n:'企業實質盈利 (右軸)', sh:'實質盈利', values:DATA.q.v.REAL_PROF_YOY, col:'--c6', axis:'R', cMin:-10, cMax:20, fmt:v=>v+'%', dash:true }
      ], { dual:true, h:245, fL:v=>v.toFixed(1)+'%', fR:v=>v.toFixed(0)+'%', refs:[{val:3,col:'--warn',lbl:'通膨壓成長警戒 (3%)'}] });

      const th = (DATA.tw.ndc_signal && DATA.tw.ndc_signal.history) || [];
      if (th.length) {
        drawChart('ch-tw', th.map(x=>x[0]), [
          { n:'國發會景氣對策信號分數', sh:'分數', values:th.map(x=>x[1]), col:'--err', fmt:v=>v+'分', w:2.6 }
        ], { noSlice:true, noClip:true, yMin:16, yMax:45, fL:v=>v.toFixed(0), refs:[{val:38,col:'--err',lbl:'38 紅燈'},{val:32,col:'--warn',lbl:'32 黃紅燈'},{val:23,col:'--ok',lbl:'23 綠燈警戒'}] });
      }

      const pa = DATA.tw.pmi_auto || {};
      if (pa.history_dates && pa.history_dates.length) {
        drawChart('ch-tw-pmi', pa.history_dates, [
          { n:'台灣製造業 PMI', sh:'PMI', values:pa.history_pmi, col:'--c1', fmt:v=>v+'%', w:2.4 },
          { n:'台灣非製造業 NMI', sh:'NMI', values:pa.history_nmi, col:'--c2', fmt:v=>v+'%', dash:true }
        ], { noSlice:true, noClip:true, yMin:44, yMax:66, fL:v=>v.toFixed(0)+'%', refs:[{val:50,col:'--warn',lbl:'50% 榮枯線'}] });
      }
    }

    const STAGES = {
      recovery:{ t:'① 復甦期', min:70, mid:90, max:100, b:'賣長債換股；僅留現金/高收債', tag:'重壓股市', cls:'b-ok', g:5, p:'將衰退期長債獲利分批換回台美股 ETF，買在高通膨高峰已過處。', s:['非必需消費','科技','房地產','通訊服務','金融'] },
      growth:{ t:'② 成長期', min:70, mid:85, max:95, b:'限 5Y 以下短債或信用債；避長債', tag:'抱股避長債', cls:'b-ok', g:5, p:'確認消費未斷裂後逢換檔急殺加碼；強勢生產力下降息有限，長債風險偏高。', s:['金融','醫療','科技','必需消費','公用事業/房地產(弱轉強)'] },
      boom1:{ t:'③-1 榮景第 1 年', min:50, mid:70, max:90, b:'5Y 以下短債／現金（美債非買點）', tag:'持股中樞 70%', cls:'b-ok', g:5, p:'參與主升段並啟動階梯持股紀律，嚴禁開槓桿。', s:['科技','通訊服務','金融','工業'] },
      boom2:{ t:'③-2 榮景第 2 年 (目前參考)', min:30, mid:50, max:70, b:'5Y 以下短債 (SGOV/SHY) 吃息，嚴避長債', tag:'中樞 50%・防二次升息', cls:'b-warn', g:10, p:'就業火熱但通膨反撲、Fed 二次升息、消費透支所得。維持 30–70% 階梯持股，其餘停泊短債＋10% 黃金，待失業金與消費反轉再切長債。', s:['科技/通訊(前後皆強)','能源/原物料(通膨受惠)','金融','工業/公用事業'] },
      boom3:{ t:'③-3 榮景第 3 年', min:10, mid:30, max:50, b:'短債為主；待核心通膨轉弱分批建長債', tag:'中樞 30%・積極鎖利', cls:'b-warn', g:10, p:'末升段 EPS 最美但暗藏低本益比陷阱，不貪魚尾，積極鎖利。', s:['必需消費','醫療保健','公用事業','黃金/短債'] },
      boom4:{ t:'③-4 榮景第 4 年末段', min:0, mid:15, max:30, b:'大舉轉進長天期美國公債 (TLT/EDV)', tag:'中樞 15%・切換長債', cls:'b-err', g:15, p:'失業金反轉＋台灣逼近綠燈時將持股壓至 0–30%，主力轉長債防範大空頭。', s:['長天期美國公債','黃金(長多避險)','美元短債'] },
      recession:{ t:'④ 衰退期', min:0, mid:10, max:25, b:'主力重壓長天期美債賺價差＋匯差', tag:'重壓長債・等落底3指標', cls:'b-err', g:15, p:'抱緊長債與黃金；待民間投資止穩＋實質零售回升＋ISM 跌近 40 反彈再換股。', s:['長天期美國公債','黃金','觀察超跌科技ETF'] }
    };

    function updateCalc(reset = false) {
      const cfg = STAGES[document.getElementById('calc-stage').value];
      const cap = Math.max(10, Number(document.getElementById('calc-cap').value) || 1000);
      const sl = document.getElementById('calc-slider');
      sl.min = cfg.min; sl.max = cfg.max;
      if (reset) sl.value = cfg.mid;
      const eq = Number(sl.value), au = Math.min(cfg.g, 100 - eq), bd = Math.max(0, 100 - eq - au);
      document.getElementById('calc-eq-lbl').textContent = eq + '%';
      document.getElementById('c-min').textContent = '下限 ' + cfg.min + '%';
      document.getElementById('c-mid').textContent = '中樞 ' + cfg.mid + '%';
      document.getElementById('c-max').textContent = '上限 ' + cfg.max + '%';
      document.getElementById('c-title').textContent = '配置輸出：' + cfg.t;
      const tag = document.getElementById('c-tag');
      tag.textContent = cfg.tag; tag.className = 'badge ' + cfg.cls;
      const c1 = cssVar('--c1'), c2 = cssVar('--c2'), c3 = cssVar('--c3');
      document.getElementById('c-bar').innerHTML = `<div style="width:${eq}%;background:${c1}"></div><div style="width:${bd}%;background:${c2}"></div><div style="width:${au}%;background:${c3}"></div>`;
      const f = p => Math.round(cap * p / 100).toLocaleString() + ' 萬';
      document.getElementById('c-cards').innerHTML = `
        <div class="subcard xs"><div class="muted">● 台美股無槓桿 ETF</div><div class="mono" style="font-size:17px;font-weight:800;margin:4px 0;color:${c1}">${eq}%（${f(eq)}）</div><div class="muted">合法區間 ${cfg.min}%–${cfg.max}%</div></div>
        <div class="subcard xs"><div class="muted">● 債券＆類現金</div><div class="mono" style="font-size:17px;font-weight:800;margin:4px 0;color:${c2}">${bd}%（${f(bd)}）</div><div class="muted">${cfg.b}</div></div>
        <div class="subcard xs"><div class="muted">● 黃金戰術配置</div><div class="mono" style="font-size:17px;font-weight:800;margin:4px 0;color:${c3}">${au}%（${f(au)}）</div><div class="muted">通膨對沖／衰退避險</div></div>
      `;
      document.getElementById('c-play').textContent = cfg.p;
      document.getElementById('c-sec').innerHTML = cfg.s.map(x => `<span class="chip">${x}</span>`).join('');
    }

    document.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => {
      document.querySelectorAll('[data-tab]').forEach(x => x.dataset.active = 'false');
      b.dataset.active = 'true';
      document.querySelectorAll('.tab-panel').forEach(p => p.classList.add('hidden'));
      document.getElementById('tab-' + b.dataset.tab).classList.remove('hidden');
      renderAllCharts();
    }));
    document.querySelectorAll('.range-btn').forEach(b => b.addEventListener('click', () => {
      document.querySelectorAll('.range-btn').forEach(x => x.dataset.active = 'false');
      b.dataset.active = 'true';
      currentRange = b.dataset.range;
      renderAllCharts();
    }));
    document.getElementById('clip-covid').addEventListener('change', e => { clipCovid = e.target.checked; renderAllCharts(); });
    document.getElementById('calc-stage').addEventListener('change', () => updateCalc(true));
    document.getElementById('calc-cap').addEventListener('input', () => updateCalc(false));
    document.getElementById('calc-slider').addEventListener('input', () => updateCalc(false));

    renderDynamic();
    renderAllCharts();
    updateCalc(true);
  </script>
</body>
</html>
"""


def main():
    payload = pack_payload()
    payload_js = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    html = HTML_TEMPLATE.replace("__PAYLOAD_JSON__", payload_js)
    out_file = os.path.join(WEB_DIR, "index.html")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Built v2.2 dual US+Taiwan auto web dashboard -> {out_file} ({len(html):,} bytes)")


if __name__ == "__main__":
    main()
