#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""10851 参考图生成：用 Playwright 打开参考成品，抓三种状态的截图到 02_inputs/参考图/。

用法：
    python3 02_inputs/tools/make_refs.py

依赖：playwright（chromium）。参考图是**本包参考成品自截图**，不是客户原件；
它们只用于给实现方看视觉基调与三种交互状态，不参与机判断言。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS = os.path.dirname(HERE)
PKG = os.path.dirname(INPUTS)
OUT = os.path.join(INPUTS, "参考图")

SHOTS = [
    ("参考图_01_当月_全部_堆积柱.png", {}),
    ("参考图_02_近3月_重点客户_环形占比.png", {"period": "3m", "group": "重点客户", "view": "donut"}),
    ("参考图_03_当月_全部_桶选中61-90.png", {"bucket": "b2"}),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    from playwright.sync_api import sync_playwright

    url = "file://" + os.path.join(PKG, "03_reference", "index.html")
    with sync_playwright() as p:
        b = p.chromium.launch()
        for name, st in SHOTS:
            pg = b.new_page(viewport={"width": 1440, "height": 900})
            pg.goto(url)
            pg.wait_for_selector("#detailBody tr")
            if st.get("period"):
                pg.click('#periodSeg button[data-period="%s"]' % st["period"])
            if st.get("group"):
                pg.select_option("#groupSel", st["group"])
            if st.get("view"):
                pg.click('#viewSeg button[data-view="%s"]' % st["view"])
            if st.get("bucket"):
                pg.click('#bucketChips button[data-bucket="%s"]' % st["bucket"])
            pg.wait_for_timeout(250)
            path = os.path.join(OUT, name)
            pg.screenshot(path=path)
            print("wrote %s (%d B)" % (path, os.path.getsize(path)))
            pg.close()
        b.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
