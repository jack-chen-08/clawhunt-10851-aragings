# REPRO · 素材与验收的复现步骤（10851）

全部命令在 `pkg/` 下执行。素材由**固定公式**生成（不用随机数），所以每次重跑
`scene.json` / `data.json` / `ar_ledger.csv` / `palette.json` / `src/data.js` 逐字节一致。

## 0. 生成素材（幂等）

```bash
cd pkg
python3 02_inputs/tools/gen_inputs.py
```

期望输出：

```
invoices=105 customers=8 gross=27574000 palette=17
synthetic=True as_of=2026-11-30 note=合成数据，非真实财务数据（synthetic data, not real financial records）
summary: invoices=105 snap=31 ar=6891400 overdue=4105600 ratio=59.6% buckets=4754900/371400/444800/1320300 dso_cur=74.67 dso_3m=82.21
```

生成器同时校验两条自洽约束（`assert`，不成立即非 0 退出）：四桶之和 == 应收总额；逾期 + 未到期 == 应收总额。

## 1. 跑验收器（参考成品必须 32/32）

```bash
python3 04_rubric/check_reference.py --out /tmp/r10851.json
# 期望末行：SUMMARY: 32/32 passed  (exit 0)
# 单跑某个实现副本：python3 04_rubric/check_reference.py --site /path/to/other/site --out /tmp/x.json
```

## 2. 重截参考图（可选，需 playwright）

```bash
python3 02_inputs/tools/make_refs.py     # 写 02_inputs/参考图/*.png 三张
```

## 3. 重跑证据四件套

```bash
bash evidence/run_evidence.sh            # 写 evidence/{verify_reference.txt,verify_reference.json,shots/*.png,http_server.log}
```

## 4. 清单双向校验

```bash
python3 verify_sources.py                # 期望：checked=N bad=0 / MANIFEST OK，exit 0
```

## 5. 看参考成品的两种起法

```bash
cd 03_reference && python3 -m http.server 8131   # http://127.0.0.1:8131/index.html
# 或 file:///<pkg>/03_reference/index.html（验收器即用 file:// 加载）
```

## 环境

- Python 3（`playwright` + `Pillow`）；Chromium 由 `playwright install chromium` 提供。
- 无网络依赖：验收器会断言"零外部请求"，页面只有本地 `src/*.js|css`。
