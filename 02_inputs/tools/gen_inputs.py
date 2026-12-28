#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10851 应收账款账龄与回款看板 —— 输入素材生成器（唯一真源）。

用法：
    python3 02_inputs/tools/gen_inputs.py            # 写 scene.json / data.json / ar_ledger.csv / palette.json / src/data.js
    python3 02_inputs/tools/gen_inputs.py --shots    # 另用 Playwright 截 3 张参考图（需 03_reference 已就位）

全部数据为**合成数据，非真实财务数据**：客户名、金额、日期均由固定公式算得，
不调随机数、不读外部文件、不联网，任何机器重跑逐字节一致。
"""
import argparse
import calendar
import datetime
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS = os.path.dirname(HERE)
PKG = os.path.dirname(INPUTS)
REF = os.path.join(PKG, "03_reference")

SYNTHETIC_NOTE = "合成数据，非真实财务数据（synthetic data, not real financial records）"

# ---------------------------------------------------------------- 静态配置

PALETTE = {
    "bg": "#f4f6f9", "panel": "#ffffff", "ink": "#1b2430", "muted": "#6b7885",
    "line": "#e2e8f0", "grid": "#eef2f6", "accent": "#2f6fd0",
    "b0": "#3aa17e", "b1": "#e0a53a", "b2": "#e2703a", "b3": "#c94a4a",
    "g_重点客户": "#2f6fd0", "g_区域经销": "#5aa9a0", "g_零星客户": "#9aa4b2",
    "warn": "#c94a4a", "warn_bg": "#fdecec", "good": "#2f7d5f",
}
BUCKET_KEYS = ["b0", "b1", "b2", "b3"]

# 客户表：term = 账期天数（到期日 = 开票日 + term）
CUSTOMERS = [
    {"name": "恒昱汽配", "group": "重点客户", "term": 60, "base": 864000},
    {"name": "东澜电气", "group": "重点客户", "term": 60, "base": 768000},
    {"name": "中衡机电", "group": "重点客户", "term": 45, "base": 656000},
    {"name": "北屿工贸", "group": "区域经销", "term": 45, "base": 384000},
    {"name": "鹿鸣五金", "group": "区域经销", "term": 45, "base": 301000},
    {"name": "泰晟传动", "group": "区域经销", "term": 30, "base": 250000},
    {"name": "云栖精工", "group": "零星客户", "term": 30, "base": 160000},
    {"name": "松岚机械", "group": "零星客户", "term": 30, "base": 122000},
]
GROUPS = ["全部", "重点客户", "区域经销", "零星客户"]
# (年, 月, 金额系数)：老月份与临近到期月份各拆两张发票，使 90+ 桶与未到期余额都有足够样本
COHORTS = [
    (2026, 2, 0.5), (2026, 2, 0.5), (2026, 3, 0.5), (2026, 3, 0.5),
    (2026, 4, 0.5), (2026, 4, 0.5), (2026, 6, 1.0), (2026, 7, 1.0),
    (2026, 8, 1.0), (2026, 9, 1.0), (2026, 10, 1.0), (2026, 11, 1.0),
    (2026, 12, 0.5), (2026, 12, 0.5),
]

AS_OF = "2026-11-30"
MONTH_END = {
    "2026-05": "2026-05-31", "2026-06": "2026-06-30", "2026-07": "2026-07-31",
    "2026-08": "2026-08-31", "2026-09": "2026-09-30", "2026-10": "2026-10-31",
    "2026-11": "2026-11-30",
}
MONTH_DAYS = {k: calendar.monthrange(2026, int(k[-2:]))[1] for k in MONTH_END}
TREND_MONTHS = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]

# 月度营业收入（元）——合成，非真实经营数据
REVENUE = {
    "2026-06": 2620000, "2026-07": 2740000, "2026-08": 2680000,
    "2026-09": 2910000, "2026-10": 3140000, "2026-11": 3080000,
}

# 期间定义：账龄快照基准日恒为 AS_OF；期间只决定 DSO 的期间与回款高亮区间
PERIODS = [
    {"key": "cur", "label": "当月", "as_of": AS_OF, "days": 30, "ar_begin": "2026-10-31",
     "revenue_months": ["2026-11"], "highlight": ["2026-11"]},
    {"key": "3m", "label": "近 3 月", "as_of": AS_OF, "days": 91, "ar_begin": "2026-08-31",
     "revenue_months": ["2026-09", "2026-10", "2026-11"],
     "highlight": ["2026-09", "2026-10", "2026-11"]},
]

BUCKETS = [
    {"key": "b0", "label": "0–30 天", "max_days": 30},
    {"key": "b1", "label": "31–60 天", "max_days": 60},
    {"key": "b2", "label": "61–90 天", "max_days": 90},
    {"key": "b3", "label": "90+ 天", "max_days": None},
]

CALIBER = [
    "K1 应收余额 = 发票未收金额（本包 amount 即未收全额）。",
    "K2 快照纳入规则：开票日 issue_date ≤ 基准日，且（未收，或 settled_date > 基准日）。",
    "K3 逾期天数 = max(0, 基准日 − 到期日)，按日期差整日计算。",
    "K4 账龄桶：逾期天数 ≤30 → 0–30（含未到期）；31–60；61–90；>90 → 90+。90+ 为独立最老档，不得并入 61–90。",
    "K5 逾期金额 = 到期日早于基准日的未收发票金额之和（未到期的 0–30 天部分不计逾期）。",
    "K6 逾期占比 = 逾期金额 ÷ 应收总额 × 100（分母是应收总额，不是逾期金额），1 位小数。",
    "K7 DSO = 平均应收余额 ÷ 期间营业收入 × 期间天数；平均应收余额 =（期初 + 期末）÷ 2；当月 30 天，近 3 月 9/1–11/30 共 91 天，1 位小数。",
    "K8 DSO 为全公司口径，不随客户分组筛选变化（卡片须标注「全公司口径」）。",
    "K9 期间切换不影响账龄快照（基准日恒为 2026-11-30），只影响 DSO 的期间口径、回款趋势高亮区间与「期间回款」列。",
    "K10 某月回款额 = settled_date 落在该月的发票金额之和；回款趋势固定展示 2026-06…2026-11 六个月；月度 DSO 用该月实际天数。",
    "K11 超账期告警 = 90+ 桶（逾期天数 > 90）的未收发票，按金额降序取前 5 张。",
    "K12 明细表默认按应收余额降序；点击表头切换升/降序并显示箭头。",
    "K13 金额千分位、单位元；占比 1 位小数带 %；DSO 1 位小数带「天」。",
]


def D(s):
    return datetime.date.fromisoformat(s)


def _safe_age(due):
    """到期日不得贴在 30/60/90 天或逾期 0 天的边界上，避免判定歧义。"""
    for e in list(MONTH_END.values()) + ["2026-03-31", "2026-04-30"]:
        a = (D(e) - D(due)).days
        if -1 <= a <= 1:
            return False
        if any(abs(a - b) <= 2 for b in (30, 60, 90)):
            return False
    return True


def build_ledger():
    rows, seq = [], 0
    for ci, c in enumerate(CUSTOMERS):
        for k, (yy, dm, scale) in enumerate(COHORTS):
            day0 = 6 + ((ci * 5 + k * 7) % 16)
            due = None
            for shift in range(0, 9):
                day = day0 + shift
                if day > 27:
                    day -= 21
                cand = "%04d-%02d-%02d" % (yy, dm, day)
                if _safe_age(cand):
                    due = cand
                    break
            if due is None:
                continue
            issue = D(due) - datetime.timedelta(days=c["term"])
            if issue < datetime.date(2026, 1, 1):
                continue  # 账期跨年，不入本包台账
            seq += 1
            amt = int(round(scale * c["base"] * (0.55 + ((ci * 7 + k * 11) % 13) / 20.0) / 100.0)) * 100
            # 回款概率随账龄衰减：越老的发票越可能已收，仍挂账的老票即催收僵局（90+ 坏账）
            past = (D(AS_OF) - D(due)).days // 30
            if past >= 5:
                p = 88
            elif past >= 3:
                p = 94
            elif past >= 1:
                p = 72
            else:
                p = 55
            settled = None
            if ((ci * 37 + k * 61 + 17) % 100) < p:
                pay_days = 12 + ((ci * 11 + k * 7) % 40)
                cand_s = D(due) + datetime.timedelta(days=pay_days)
                if cand_s <= D(AS_OF):
                    settled = cand_s.isoformat()
            rows.append({
                "id": "INV-%s%03d" % (str(ci + 1), seq),
                "customer": c["name"], "group": c["group"],
                "issue_date": issue.isoformat(), "due_date": due,
                "term_days": c["term"], "amount": amt, "settled_date": settled,
            })
    return rows


def build_scene():
    rows = build_ledger()
    return {
        "schema": "clawhunt.b1.ar-aging/1",
        "task_id": 10851,
        "title": "衡川精密 · 应收账款账龄与回款看板（B1 Visual Coding 数据看板·财务报表·中等）",
        "synthetic": True,
        "note": SYNTHETIC_NOTE,
        "as_of": AS_OF,
        "currency": "CNY",
        "company": "衡川精密部件有限公司",
        "customers": [{k: c[k] for k in ("name", "group", "term", "base")} for c in CUSTOMERS],
        "invoices": rows,
        "revenue": REVENUE,
        "config": {
            "periods": PERIODS, "buckets": BUCKETS, "groups": GROUPS,
            "trend_months": TREND_MONTHS, "month_days": MONTH_DAYS, "month_end": MONTH_END,
            "default_group": "全部", "default_period": "cur",
            "default_view": "stack", "alert_top": 5, "alert_min_days": 90,
        },
        "caliber": CALIBER,
        "palette": PALETTE,
    }


def write_all():
    s = build_scene()
    with open(os.path.join(INPUTS, "scene.json"), "w", encoding="utf-8") as fh:
        json.dump(s, fh, ensure_ascii=False, indent=2)

    with open(os.path.join(INPUTS, "palette.json"), "w", encoding="utf-8") as fh:
        json.dump({"task_id": 10851, "note": SYNTHETIC_NOTE, "palette": PALETTE,
                   "bucket_keys": BUCKET_KEYS}, fh, ensure_ascii=False, indent=2)

    # 输入素材（客户给的账期明细）：JSON + CSV 两种形态
    data = {"note": SYNTHETIC_NOTE, "as_of": AS_OF, "currency": "CNY",
            "revenue": REVENUE, "customers": s["customers"], "invoices": s["invoices"]}
    with open(os.path.join(INPUTS, "data.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)

    cols = ["id", "customer", "group", "issue_date", "due_date", "term_days", "amount", "settled_date"]
    with open(os.path.join(INPUTS, "ar_ledger.csv"), "w", encoding="utf-8", newline="") as fh:
        fh.write("# " + SYNTHETIC_NOTE + "\n")
        fh.write(",".join(cols) + "\n")
        for r in s["invoices"]:
            fh.write(",".join(str(r[c]) for c in cols) + "\n")

    js = ("// 由 02_inputs/tools/gen_inputs.py 生成，勿手改（真源 = 02_inputs/scene.json）\n"
          "// 合成数据，非真实财务数据\n"
          "window.__SCENE = " + json.dumps(s, ensure_ascii=False, indent=2) + ";\n")
    os.makedirs(os.path.join(REF, "src"), exist_ok=True)
    with open(os.path.join(REF, "src", "data.js"), "w", encoding="utf-8") as fh:
        fh.write(js)

    # 自检摘要
    tot = sum(r["amount"] for r in s["invoices"])
    print("invoices=%d customers=%d gross=%d palette=%d" % (len(s["invoices"]), len(s["customers"]), tot, len(PALETTE)))
    print("synthetic=%s as_of=%s note=%s" % (s["synthetic"], s["as_of"], SYNTHETIC_NOTE))
    return s


def self_check(s):
    """自洽校验：四桶之和 == 应收总额；逾期 + 未到期 == 应收总额；DSO 可复算。"""
    import datetime

    def d(x):
        return datetime.date.fromisoformat(x)

    asof = s["as_of"]
    rows = [r for r in s["invoices"]
            if r["issue_date"] <= asof and (not r["settled_date"] or r["settled_date"] > asof)]
    ar = sum(r["amount"] for r in rows)
    overdue = sum(r["amount"] for r in rows if r["due_date"] < asof)
    unmatured = sum(r["amount"] for r in rows if r["due_date"] >= asof)
    bk = {"b0": 0, "b1": 0, "b2": 0, "b3": 0}
    for r in rows:
        ag = max(0, (d(asof) - d(r["due_date"])).days)
        if r["due_date"] >= asof or ag <= 30:
            k = "b0"
        elif ag <= 60:
            k = "b1"
        elif ag <= 90:
            k = "b2"
        else:
            k = "b3"
        bk[k] += r["amount"]

    def ar_at(x):
        return sum(r["amount"] for r in s["invoices"]
                   if r["issue_date"] <= x and (not r["settled_date"] or r["settled_date"] > x))

    dsos = []
    for p in s["config"]["periods"]:
        rev = sum(s["revenue"][m] for m in p["revenue_months"])
        dsos.append(((ar_at(p["ar_begin"]) + ar_at(p["as_of"])) / 2) / rev * p["days"])

    assert sum(bk.values()) == ar, "四桶之和 != 应收总额"
    assert overdue + unmatured == ar, "逾期 + 未到期 != 应收总额"
    assert ar > 0 and rev > 0 and bk["b3"] > 0, "数据退化"
    print("summary: invoices=%d snap=%d ar=%d overdue=%d ratio=%.1f%% "
          "buckets=%s dso_cur=%.2f dso_3m=%.2f"
          % (len(s["invoices"]), len(rows), ar, overdue, overdue / ar * 100,
             "/".join(str(bk[k]) for k in ("b0", "b1", "b2", "b3")), dsos[0], dsos[1]))
    return True


if __name__ == "__main__":
    _s = write_all()
    self_check(_s)
