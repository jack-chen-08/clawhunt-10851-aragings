#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10851 应收账款账龄与回款看板 —— 参考成品验收器（32 条断言：A 视觉 7 / B 功能 11 / C 定量 14）。

用法：
    python3 04_rubric/check_reference.py [--out /tmp/r.json] [--shots DIR]

口径真源：02_inputs/scene.json（台账 + 收入 + config）。本脚本用 Python 独立复算全部期望值，
不读取参考成品内部任何计算结果，因此可同时用于验收别的实现。
需要：playwright（Chromium headless）、Pillow。
"""
import argparse
import datetime
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
SCENE = os.path.join(PKG, "02_inputs", "scene.json")
INDEX = os.path.join(PKG, "03_reference", "index.html")

# ---------------------------------------------------------------- 独立复算（口径）
S = json.load(open(SCENE, encoding="utf-8"))
CFG = S["config"]
INV = S["invoices"]
AS_OF = S["as_of"]
PALETTE = S["palette"]


def d(iso):
    return datetime.date.fromisoformat(iso)


def snapshot(as_of, group="全部"):
    """K2 快照纳入：开票日 ≤ 基准日 且（未收 或 收款日 > 基准日）。"""
    out = []
    for r in INV:
        if r["issue_date"] > as_of:
            continue
        if r.get("settled_date") and r["settled_date"] <= as_of:
            continue
        if group != "全部" and r["group"] != group:
            continue
        out.append(r)
    return out


def aging(r, as_of):
    """K3 逾期天数 = max(0, 基准日 − 到期日)。"""
    return max(0, (d(as_of) - d(r["due_date"])).days)


def overdue(r, as_of):
    """K5 逾期的判据：到期日 < 基准日（未到期不算逾期）。"""
    return r["due_date"] < as_of


def bucket(r, as_of):
    """K4 桶：0–30（含未到期与逾期≤30天）→ 31–60 → 61–90 → 90+（>90 天，独立最老档）。"""
    if not overdue(r, as_of) or aging(r, as_of) <= 30:
        return "b0"
    if aging(r, as_of) <= 60:
        return "b1"
    if aging(r, as_of) <= 90:
        return "b2"
    return "b3"


def agg(group="全部", as_of=AS_OF):
    rows = snapshot(as_of, group)
    ar = sum(r["amount"] for r in rows)
    od = sum(r["amount"] for r in rows if overdue(r, as_of))
    bk = defaultdict(int)
    for r in rows:
        bk[bucket(r, as_of)] += r["amount"]
    return {"ar": ar, "overdue": od, "ratio": od / ar * 100 if ar else 0.0,
            "buckets": {k: bk.get(k, 0) for k in ("b0", "b1", "b2", "b3")},
            "rows": rows, "unmatured": ar - od}


def ar_at(as_of):
    return sum(r["amount"] for r in snapshot(as_of, "全部"))


def revenue_of(months):
    return sum(S["revenue"][m] for m in months)


def period(key):
    return [p for p in CFG["periods"] if p["key"] == key][0]


def dso(key):
    """K7 DSO = ((期初+期末)/2) ÷ 期间营收 × 期间天数。"""
    p = period(key)
    avg = (ar_at(p["ar_begin"]) + ar_at(p["as_of"])) / 2
    return avg / revenue_of(p["revenue_months"]) * p["days"]


def dso_tail_only(key):
    """反例口径（陷阱）：只用期末余额 → 若实现错到这，数值会明显偏小。"""
    p = period(key)
    return ar_at(p["as_of"]) / revenue_of(p["revenue_months"]) * p["days"]


def monthly_dso(m):
    keys = sorted(CFG["month_end"])
    prev = CFG["month_end"][keys[keys.index(m) - 1]] if keys.index(m) > 0 else CFG["month_end"][m]
    return (ar_at(prev) + ar_at(CFG["month_end"][m])) / 2 / S["revenue"][m] * CFG["month_days"][m]


def collections(month, group="全部"):
    """K10 回款额 = 收款日落在该月的发票金额合计。"""
    return sum(r["amount"] for r in INV
               if r.get("settled_date") and r["settled_date"][:7] == month
               and (group == "全部" or r["group"] == group))


def rows_truth(group="全部", key="cur"):
    """客户级明细真值（K12 + 期间回款）。"""
    p = period(key)
    acc = {c["name"]: {"name": c["name"], "group": c["group"], "ar": 0, "overdue": 0,
                       "b90": 0, "maxDays": 0, "coll": 0}
           for c in S["customers"] if group == "全部" or c["group"] == group}
    for r in snapshot(AS_OF, group):
        o = acc[r["customer"]]
        o["ar"] += r["amount"]
        if overdue(r, AS_OF):
            o["overdue"] += r["amount"]
            o["maxDays"] = max(o["maxDays"], aging(r, AS_OF))
        if bucket(r, AS_OF) == "b3":
            o["b90"] += r["amount"]
    for r in INV:
        if not r.get("settled_date"):
            continue
        if r["settled_date"][:7] not in p["highlight"]:
            continue
        if r["customer"] in acc:
            acc[r["customer"]]["coll"] += r["amount"]
    for o in acc.values():
        o["ratio"] = o["overdue"] / o["ar"] * 100 if o["ar"] else 0.0
    return acc


def bucket_invoices(b, group="全部"):
    rows = [r for r in snapshot(AS_OF, group) if bucket(r, AS_OF) == b]
    return sorted(rows, key=lambda r: -r["amount"])


# ---------------------------------------------------------------- 断言框架
RES = []


def check(aid, group, title, ok, detail=""):
    RES.append({"id": aid, "group": group, "title": title, "ok": bool(ok), "detail": str(detail)[:300]})
    print("[%s] %-4s %s%s" % ("PASS" if ok else "FAIL", aid, title, ("  ← " + str(detail)[:180]) if (detail and not ok) else ""))


def num(text, drop=("元", "%", "天", ",", " ")):
    t = str(text)
    for ch in drop:
        t = t.replace(ch, "")
    return float(t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--shots", default="")
    ap.add_argument("--site", default="", help="被测站点目录（默认 03_reference），用于验收别的实现或负例自测")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright
    from PIL import Image
    import io

    site = args.site or os.path.dirname(INDEX)
    url = "file://" + os.path.join(os.path.abspath(site), "index.html")
    shots = args.shots or ""
    if shots:
        os.makedirs(shots, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        errors, reqs = [], []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: reqs.append(r.url))

        def load():
            page.goto(url, wait_until="load")
            page.wait_for_selector("#detailBody tr")
            page.wait_for_timeout(180)

        def state():
            return page.evaluate("Dashboard.getState()")

        def kpi(name):
            return page.inner_text('[data-kpi="%s"] [data-kpi-value]' % name)

        # ================= A 视觉（7） =================
        load()
        # A1 无 console 错误 + 无外部请求（纯静态零依赖）
        ext = [u for u in reqs if not (u.startswith("file://") or u.startswith("data:"))]
        check("A1", "visual", "无控制台错误、无外部请求（纯静态零依赖）",
              not errors and not ext, "errors=%s ext=%s" % (errors[:2], ext[:3]))
        # A2 1440x900 无滚动溢出
        sw, sh = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.scrollHeight]")
        check("A2", "visual", "1440×900 视口内无横向/纵向滚动溢出",
              sw <= 1440 and sh <= 900, "scroll=%sx%s" % (sw, sh))
        # A3 四张 KPI 卡齐备
        ks = page.evaluate("""Array.from(document.querySelectorAll('[data-kpi]')).map(n=>[n.dataset.kpi, n.querySelector('[data-kpi-value]').textContent.trim()])""")
        kmap = {k: v for k, v in ks}
        check("A3", "visual", "四张 KPI 卡齐备且取值非空（应收总额/逾期金额/逾期占比/DSO）",
              set(kmap) == {"receivable", "overdue", "overdueRatio", "dso"} and all(v for v in kmap.values()), kmap)
        # A4 四个账龄桶图例
        chips = page.evaluate("""Array.from(document.querySelectorAll('#bucketChips .chip')).map(n=>[n.dataset.bucket, n.textContent.trim()])""")
        labels = " ".join(t for _, t in chips)
        check("A4", "visual", "四个账龄桶图例齐全（0–30 / 31–60 / 61–90 / 90+）",
              len(chips) == 4 and all(x in labels for x in ("0–30", "31–60", "61–90", "90+")), chips)
        # A5 浅色财务主题（截图平均亮度）
        img = Image.open(io.BytesIO(page.screenshot())).convert("L")
        mean_l = sum(img.tobytes()) / (img.width * img.height)
        check("A5", "visual", "浅色主题：整屏平均亮度 ≥ 200（非暗色/非高饱和）",
              mean_l >= 200, "mean_luma=%.1f" % mean_l)
        # A6 四桶配色互异且取自 palette.json
        fills = page.evaluate("""Array.from(document.querySelectorAll('#agingChart rect[data-bucket]')).map(n=>[n.dataset.bucket, n.getAttribute('fill')])""")
        fset = defaultdict(set)
        for b, f in fills:
            fset[b].add(f)
        ok6 = (len(fset) == 4 and all(len(v) == 1 for v in fset.values())
               and all(fset[b] == {PALETTE[b]} for b in fset))
        check("A6", "visual", "四个账龄桶配色互不相同且与 palette.json 一致", ok6, dict(fset))
        # A7 明细表 8 行 8 列、单元格不溢出
        cells = page.evaluate("""Array.from(document.querySelectorAll('#detailBody tr')).map(tr=>Array.from(tr.children).map(td=>[td.scrollWidth, td.clientWidth]))""")
        ncol = page.evaluate("document.querySelectorAll('#theadRow th').length")
        overflow = [(i, j) for i, r in enumerate(cells) for j, (s, c) in enumerate(r) if s > c + 1]
        check("A7", "visual", "客户明细表 8 户 8 列，单元格文字无溢出",
              len(cells) == 8 and ncol == 8 and not overflow, "rows=%d cols=%d overflow=%s" % (len(cells), ncol, overflow[:3]))

        # ================= B 功能（11） =================
        load()
        # B1 默认态：当月 / 全部 / 堆积柱 / 无桶过滤 / 应收余额降序
        st = state()
        check("B1", "func", "默认态：期间=当月、分组=全部、视图=堆积柱、无桶过滤、按应收余额降序",
              st["period"] == "cur" and st["group"] == "全部" and st["view"] == "stack"
              and st["bucket"] is None and st["sortKey"] == "ar" and st["sortDir"] == "desc", st)
        # B2 期间切换：aria-pressed 互斥
        page.click('#periodSeg button[data-period="3m"]')
        page.wait_for_timeout(120)
        pr = page.evaluate("""Array.from(document.querySelectorAll('#periodSeg button')).map(b=>[b.dataset.period, b.getAttribute('aria-pressed')])""")
        check("B2", "func", "期间切换后按钮 aria-pressed 互斥（近3月=true / 当月=false）",
              dict(pr) == {"cur": "false", "3m": "true"}, pr)
        # B3 期间切换改变 DSO；B4 期间切换不改变账龄快照（K9）
        s3 = state()
        page.click('#periodSeg button[data-period="cur"]')
        page.wait_for_timeout(120)
        s1 = state()
        check("B3", "func", "期间切换生效：DSO 当月≠近3月（差异 > 0.5 天）",
              abs(s3["kpi"]["dso"] - s1["kpi"]["dso"]) > 0.5, "%s vs %s" % (s3["kpi"]["dso"], s1["kpi"]["dso"]))
        check("B4", "func", "期间切换不改变账龄快照：应收总额与四桶金额不变（基准日固定 2026-11-30）",
              s3["kpi"]["receivable"] == s1["kpi"]["receivable"] and s3["buckets"] == s1["buckets"],
              "%s vs %s" % (s3["buckets"], s1["buckets"]))
        # B5 分组筛选：行数 + 应收总额
        page.select_option("#groupSel", "重点客户")
        page.wait_for_timeout(150)
        sg = state()
        tr_g = agg("重点客户")
        check("B5", "func", "客户分组筛选生效：行数=该分组客户数、应收总额=分组复算值",
              sg["rows"] == len(rows_truth("重点客户")) and abs(sg["kpi"]["receivable"] - tr_g["ar"]) < 1,
              "rows=%s ar=%s expect=%s" % (sg["rows"], sg["kpi"]["receivable"], tr_g["ar"]))
        # B6 分组筛选不影响 DSO（K8）+ 卡片标注全公司口径
        badge = page.inner_text('[data-kpi="dso"]')
        check("B6", "func", "分组筛选时 DSO 不变（全公司口径，卡片有「全公司口径」标注）",
              abs(sg["kpi"]["dso"] - s1["kpi"]["dso"]) < 1e-6 and "全公司口径" in badge,
              "dso=%s badge=%s" % (sg["kpi"]["dso"], badge.replace("\n", " ")))
        page.select_option("#groupSel", "全部")
        page.wait_for_timeout(120)
        # B7 视图切换 → 环形：4 段 path、百分比合计 100.0
        page.click('#viewSeg button[data-view="donut"]')
        page.wait_for_timeout(150)
        pcts = page.evaluate("""Array.from(document.querySelectorAll('#agingChart path[data-bucket]')).map(p=>Number(p.dataset.pct))""")
        check("B7", "func", "视图切换（堆积柱→环形）：4 段 path 且百分比合计 100.0±0.3",
              len(pcts) == 4 and abs(sum(pcts) - 100.0) <= 0.3, pcts)
        page.click('#viewSeg button[data-view="stack"]')
        page.wait_for_timeout(120)
        # B8 表头点击排序：降序→升序，aria-sort 跟随
        page.click('#theadRow th[data-sort="overdue"]')
        page.wait_for_timeout(150)
        v1 = [num(t) for t in page.evaluate("""Array.from(document.querySelectorAll('#detailBody td[data-col=overdue]')).map(td=>td.textContent)""")]
        ar1 = page.get_attribute('#theadRow th[data-sort="overdue"]', "aria-sort")
        page.click('#theadRow th[data-sort="overdue"]')
        page.wait_for_timeout(150)
        v2 = [num(t) for t in page.evaluate("""Array.from(document.querySelectorAll('#detailBody td[data-col=overdue]')).map(td=>td.textContent)""")]
        ar2 = page.get_attribute('#theadRow th[data-sort="overdue"]', "aria-sort")
        check("B8", "func", "明细表点击表头可排序：逾期金额降序→再点击升序，aria-sort 同步",
              v1 == sorted(v1, reverse=True) and v2 == sorted(v2) and ar1 == "descending" and ar2 == "ascending",
              "desc=%s asc=%s" % (v1[:3], v2[:3]))
        # B9 桶切换：点击 90+ 桶 → 侧栏切为发票清单
        n_b3 = len(bucket_invoices("b3", "全部"))
        page.click('#bucketChips .chip[data-bucket="b3"]')
        page.wait_for_timeout(150)
        title = page.inner_text("#panelTitle")
        items = page.evaluate("document.querySelectorAll('#panelList li[data-invoice]').length")
        check("B9", "func", "点击 90+ 桶：侧栏切为该桶发票清单，条目数 = min(6, 桶内张数)",
              "90+ 天" in title and items == min(6, n_b3), "title=%s items=%s truth=%s" % (title, items, n_b3))
        # B10 再次点击取消 → 回到超账期告警
        page.click('#bucketChips .chip[data-bucket="b3"]')
        page.wait_for_timeout(150)
        title2 = page.inner_text("#panelTitle")
        items2 = page.evaluate("document.querySelectorAll('#panelList li[data-invoice]').length")
        check("B10", "func", "再次点击取消桶过滤：侧栏回到超账期告警（前 5 张）",
              "告警" in title2 and items2 == min(5, n_b3) and state()["bucket"] is None,
              "title=%s items=%s" % (title2, items2))
        # B11 hover tooltip 可见且含金额
        page.hover('#agingChart rect[data-bucket]')
        page.wait_for_timeout(150)
        tip = page.evaluate("""(() => { const t = document.getElementById('tooltip'); return [t.hidden, t.textContent.trim(), getComputedStyle(t).display]; })()""")
        check("B11", "func", "hover 柱段出现 tooltip，内容含「金额」与元值",
              tip[0] is False and "金额" in tip[1] and "元" in tip[1], tip)

        # ================= C 定量（14） =================
        load()
        t_all = agg("全部")
        # C1 应收总额
        v = num(kpi("receivable"))
        check("C1", "quant", "应收总额 = 未收发票余额合计（复算，精确到元）",
              abs(v - t_all["ar"]) < 1, "%s vs %s" % (v, t_all["ar"]))
        # C2 逾期金额
        v = num(kpi("overdue"))
        check("C2", "quant", "逾期金额 = 到期日早于基准日的未收余额合计（不含未到期）",
              abs(v - t_all["overdue"]) < 1 and v < t_all["ar"], "%s vs %s" % (v, t_all["overdue"]))
        # C3 逾期占比（分母陷阱）
        vr = num(kpi("overdueRatio"))
        check("C3", "quant", "逾期占比 = 逾期金额÷应收总额（分母是应收总额，不是逾期金额）",
              abs(vr - round(t_all["ratio"], 1)) <= 0.051 and vr != 100.0 and t_all["ratio"] < 100,
              "display=%s expect=%.2f" % (vr, t_all["ratio"]))
        # C4 未到期部分不进逾期
        un = t_all["unmatured"]
        objs = page.evaluate("Dashboard.getState().kpi")
        check("C4", "quant", "未到期余额单列：应收总额−逾期金额 = 未到期复算值，且未到期发票未计逾期",
              abs((t_all["ar"] - t_all["overdue"]) - un) < 1 and abs(objs["overdue"] + un - t_all["ar"]) < 1,
              "unmatured=%s" % un)
        # C5 90+ 桶独立且等于复算
        bk = page.evaluate("Dashboard.getState().buckets")
        check("C5", "quant", "90+ 桶单独成档（不并入 61–90）：金额=复算值且与 61–90 桶不同",
              bk["b3"] == t_all["buckets"]["b3"] and bk["b3"] > 0 and bk["b3"] != bk["b2"],
              "b3=%s expect=%s b2=%s" % (bk["b3"], t_all["buckets"]["b3"], bk["b2"]))
        # C6 30/60/90 桶界正确（b0/b1/b2）
        check("C6", "quant", "0–30 / 31–60 / 61–90 三桶金额 = 按 30/60/90 天边界的复算值，四桶之和 = 应收总额",
              all(bk[k] == t_all["buckets"][k] for k in ("b0", "b1", "b2")) and sum(bk.values()) == t_all["ar"],
              "%s vs %s" % (bk, t_all["buckets"]))
        # C7 DSO 当月 = 平均口径
        vd = num(kpi("dso"))
        exp = dso("cur")
        check("C7", "quant", "DSO（当月）= (期初+期末)/2 ÷ 当月营收 × 30 天，且非「只取期末」口径",
              abs(vd - exp) <= 0.06 and abs(vd - dso_tail_only("cur")) > 1,
              "display=%s expect=%.2f tail_only=%.2f" % (vd, exp, dso_tail_only("cur")))
        # C8 DSO 近3月 = 91 天 / 3 个月营收
        page.click('#periodSeg button[data-period="3m"]')
        page.wait_for_timeout(150)
        vd3 = num(kpi("dso"))
        check("C8", "quant", "DSO（近 3 月）= (8/31 应收 + 11/30 应收)/2 ÷ 9–11 月营收 × 91 天",
              abs(vd3 - dso("3m")) <= 0.06, "display=%s expect=%.2f" % (vd3, dso("3m")))
        # C9 期间回款（KPI 副行）随期间切换且等于复算
        sub_now = page.inner_text('[data-kpi="receivable"] [data-kpi-sub]')
        coll3 = sum(collections(m) for m in period("3m")["highlight"])
        page.click('#periodSeg button[data-period="cur"]')
        page.wait_for_timeout(150)
        sub_cur = page.inner_text('[data-kpi="receivable"] [data-kpi-sub]')
        coll1 = sum(collections(m) for m in period("cur")["highlight"])
        check("C9", "quant", "期间回款 = 期间内收款日发票金额合计（当月/近3月 均复算，且两者不同）",
              abs(num(sub_cur.split()[-2]) - coll1 / 10000) <= 0.15
              and abs(num(sub_now.split()[-2]) - coll3 / 10000) <= 0.15 and coll1 != coll3,
              "cur=%s/%s 3m=%s/%s" % (sub_cur, coll1, sub_now, coll3))
        # C10 明细表逐行复算
        rows_dom = page.evaluate("""Array.from(document.querySelectorAll('#detailBody tr')).map(tr=>({c:tr.dataset.customer,
            ar:tr.querySelector('td[data-col=ar]').textContent, ov:tr.querySelector('td[data-col=overdue]').textContent,
            r:tr.querySelector('td[data-col=ratio]').textContent, b:tr.querySelector('td[data-col=b90]').textContent,
            coll:tr.querySelector('td[data-col=coll]').textContent}))""")
        tr_rows = rows_truth("全部", "cur")
        bad = []
        for r in rows_dom:
            t = tr_rows.get(r["c"])
            if t is None:
                bad.append((r["c"], "unknown"))
                continue
            if (abs(num(r["ar"]) - t["ar"]) > 1 or abs(num(r["ov"]) - t["overdue"]) > 1
                    or abs(num(r["b"]) - t["b90"]) > 1 or abs(num(r["coll"]) - t["coll"]) > 1
                    or abs(num(r["r"]) - t["ratio"]) > 0.06):
                bad.append((r["c"], r["ar"], t["ar"], r["ov"], t["overdue"], r["r"], round(t["ratio"], 1), r["coll"], t["coll"]))
        check("C10", "quant", "客户明细表逐行复算一致（应收余额/逾期金额/逾期占比/90+ 档/期间回款）", not bad, bad[:3])
        # C11 告警 top5 = 90+ 桶金额降序前 5
        al = page.evaluate("""Array.from(document.querySelectorAll('#panelList li[data-invoice]')).map(li=>Number(li.dataset.value))""")
        exp_al = [r["amount"] for r in bucket_invoices("b3", "全部")[:5]]
        check("C11", "quant", "超账期告警 = 90+ 桶发票按金额降序取前 5（金额逐一复算）",
              al == exp_al and al == sorted(al, reverse=True) and len(exp_al) == min(5, n_b3), "%s vs %s" % (al, exp_al))
        # C12 回款趋势 6 个月柱值
        bars = page.evaluate("""Array.from(document.querySelectorAll('#trendChart rect.trend-bar')).map(n=>[n.dataset.month, Number(n.dataset.value)])""")
        exp_bars = [[m, collections(m)] for m in CFG["trend_months"]]
        check("C12", "quant", "回款趋势 6 个月柱值 = 各月收款日发票金额合计（复算）", bars == exp_bars, "%s vs %s" % (bars[:2], exp_bars[:2]))
        # C13 DSO 折线 6 点 + 期间高亮区间
        pts = page.evaluate("""Array.from(document.querySelectorAll('#trendChart circle[data-dso]')).map(n=>[n.dataset.month, Number(n.dataset.dso)])""")
        dim = page.evaluate("""Array.from(document.querySelectorAll('#trendChart rect.trend-bar.dim')).map(n=>n.dataset.month)""")
        ok14 = (len(pts) == 6 and all(abs(p[1] - monthly_dso(p[0])) <= 0.06 for p in pts)
                and dim == ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10"])
        check("C13", "quant", "DSO 折线 6 个月点 = 各月(月初+月末)应收均值÷当月营收×当月天数；当月视图仅 11 月高亮",
              ok14, "pts=%s dim=%s" % (pts, dim))
        # C14 桶内发票数复算（b2）
        n_b2 = len(bucket_invoices("b2", "全部"))
        page.click('#bucketChips .chip[data-bucket="b2"]')
        page.wait_for_timeout(150)
        it2 = page.evaluate("document.querySelectorAll('#panelList li[data-invoice]').length")
        hint = page.inner_text("#panelHint")
        check("C14", "quant", "61–90 桶发票张数复算一致（侧栏条目数 = min(6, 张数)，提示含总张数）",
              it2 == min(6, n_b2) and str(n_b2) in hint, "items=%s truth=%s hint=%s" % (it2, n_b2, hint))

        if shots:
            load()
            page.screenshot(path=os.path.join(shots, "ref_01_cur_all_stack.png"))
            page.click('#periodSeg button[data-period="3m"]')
            page.select_option("#groupSel", "重点客户")
            page.click('#viewSeg button[data-view="donut"]')
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(shots, "ref_02_3m_key_donut.png"))
            page.click('#viewSeg button[data-view="stack"]')
            page.select_option("#groupSel", "全部")
            page.click('#bucketChips .chip[data-bucket="b3"]')
            page.wait_for_timeout(200)
            page.screenshot(path=os.path.join(shots, "ref_03_bucket_b3.png"))
        browser.close()

    total = len(RES)
    passed = sum(1 for r in RES if r["ok"])
    by_group = defaultdict(lambda: [0, 0])
    for r in RES:
        by_group[r["group"]][0] += 1 if r["ok"] else 0
        by_group[r["group"]][1] += 1
    print("\nSUMMARY: %d/%d passed  (visual %d/%d, func %d/%d, quant %d/%d)" % (
        passed, total,
        by_group["visual"][0], by_group["visual"][1],
        by_group["func"][0], by_group["func"][1],
        by_group["quant"][0], by_group["quant"][1]))
    fails = [r["id"] for r in RES if not r["ok"]]
    print("FAILED: %s" % (", ".join(fails) if fails else "none"))
    if args.out:
        json.dump({"task_id": S["task_id"], "passed": passed, "total": total,
                   "failed": fails, "by_group": {k: {"passed": v[0], "total": v[1]} for k, v in by_group.items()},
                   "results": RES}, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
