# 10851 · B1 Visual Coding 财务报表·数据看板（中等）—— 应收账款账龄与回款看板

> **合成数据，非真实财务数据**（synthetic data, not real financial records）。
> 零第三方素材：无第三方图片、无字体文件、无 npm 包、无 CDN、无外部 API。

## 一句话

给「衡川精密部件有限公司」财务部做一个**应收账款账龄与回款看板**：账龄四档（0–30 / 31–60 / 61–90 / 90+ 天）
分布、客户分组筛选、期间切换（当月 / 近 3 月）、逾期金额与逾期占比、DSO、6 个月回款趋势 + 月度 DSO 折线、
客户明细表（点表头排序）、超账期告警（逾期 > 90 天取前 5），并且**三个口径陷阱必须做对**。

## 题包四部分

| 部分 | 路径 | 内容 |
|------|------|------|
| ① 原始需求 | `01_requirement/原始需求.md` | 委托人真实口吻 + 2 轮追加（① 账龄看板 ② 交互与 DSO ③ 口径与不外链），授权 AI 训练/改写 |
| ② 输入素材 | `02_inputs/` | `scene.json`（数值真源：105 张发票台账 + 8 客户 + 月度营收 + 口径 K1–K13 + 配置 + 色板）、`data.json`、`ar_ledger.csv`、`palette.json`、`设计稿_账龄看板.md`（布局/交互/DOM-JS 契约/数值对照表）、`参考图/`（3 张 1440×900 截图）、`tools/{gen_inputs.py,make_refs.py}`、`REPRO.md` |
| ③ 参考成品 | `03_reference/` | `index.html` + `src/{data.js,app.js,styles.css}`：纯静态零依赖、可直接打开；`BUILD.md` 写构建/自检 |
| ④ 验收 rubric | `04_rubric/` | `rubric.md`（100 分：视觉 25 / 功能 35 / 定量 40，含硬闸与反作弊）+ `check_reference.py`（**32 条断言**，数值全部从 `scene.json` 独立复算） |

## 三个口径陷阱（rubric 硬闸）

1. **逾期占比分母是应收总额**，不是逾期金额（写成逾期金额会恒等于 100.0%）。
2. **DSO = 平均应收余额 ÷ 期间营业收入 × 期间天数**，平均 = 期初、期末均值（不是只取期末）；当月 30 天、近 3 月 91 天。
3. **90+ 桶是最老档，独立成桶**，不并入 61–90；未到期发票计入 0–30 桶但不计入逾期金额。

另外：**客户分组筛选不改变 DSO**（DSO 全公司口径，卡片须标注）；**期间切换不改变账龄快照**（基准日固定 2026-11-30）。

## 速查数字（当月 · 全部客户）

| 指标 | 值 |
|------|----|
| 应收总额 | 6,891,400 元 |
| 逾期金额 | 4,105,600 元（逾期占比 59.6%） |
| 未到期 | 2,785,800 元 |
| 四桶 | 0–30 4,754,900 / 31–60 371,400 / 61–90 444,800 / 90+ 1,320,300 |
| DSO | 当月 74.7 天 / 近 3 月 82.2 天 |
| 回款（6 个月） | 638,800 / 1,268,600 / 1,650,500 / 2,580,100 / 2,958,100 / 3,142,400 |
| 超账期告警 | 5 张（441,600 / 384,000 / 246,000 / 196,800 / 51,900） |

## 复现命令

```bash
cd pkg
python3 02_inputs/tools/gen_inputs.py             # 素材幂等重生成（固定公式，含自洽 assert）
python3 04_rubric/check_reference.py --out /tmp/r10851.json   # 32/32 passed, exit 0
bash evidence/run_evidence.sh                     # 两轮机判 + 3 张截图 + http 200 访问日志
python3 verify_sources.py                         # 清单双向校验 → MANIFEST OK, exit 0
cd 03_reference && python3 -m http.server 8131    # 看成品：http://127.0.0.1:8131/index.html
```

验收别人的实现（换目录）：

```bash
python3 04_rubric/check_reference.py --site /path/to/impl --out /tmp/x.json
```

## 目录

```
pkg/
├── 01_requirement/原始需求.md
├── 02_inputs/{scene.json,data.json,ar_ledger.csv,palette.json,设计稿_账龄看板.md,REPRO.md}
│   ├── 参考图/{参考图_01_当月_全部_堆叠柱.png,参考图_02_近3月_重点客户_环形.png,参考图_03_当月_全部_桶选中61-90.png}
│   └── tools/{gen_inputs.py,make_refs.py}
├── 03_reference/{index.html,BUILD.md,src/{data.js,app.js,styles.css}}
├── 04_rubric/{rubric.md,check_reference.py}
├── 05_license/{LICENSE,来源说明.md}
├── evidence/{run_evidence.sh,verify_reference.txt,verify_reference.json,negatives.txt,shots/*.png,verify_sources.txt}
├── README.md  RUN_LOG.md  source-manifest.json  verify_sources.py  .gitignore
```

见 `RUN_LOG.md`（实测留痕：两轮 32/32、两个改坏副本 23/32 与 29/32、清单校验）。
