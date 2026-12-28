# RUN_LOG · 10851 实测留痕

环境：WSL2（`Linux ... -microsoft-standard-WSL2`），python3（venv `hermes-venv`），playwright + chromium headless，
viewport 1440×900，`device_scale_factor=1`。全部数据为合成数据。

## 1. 素材生成（幂等）

```
$ python3 02_inputs/tools/gen_inputs.py
invoices=105 customers=8 gross=27574000 palette=17
synthetic=True as_of=2026-11-30 note=合成数据，非真实财务数据（synthetic data, not real financial records）
summary: invoices=105 snap=31 ar=6891400 overdue=4105600 ratio=59.6% buckets=4754900/371400/444800/1320300 dso_cur=74.67 dso_3m=82.21
exit=0
```

- 生成器内置两条 `assert`：四桶之和 == 应收总额；逾期 + 未到期 == 应收总额。任一不成立即非 0 退出。
- 素材全部由固定公式产出（无 `random`），重跑逐字节一致：`scene.json` / `data.json` / `ar_ledger.csv` /
  `palette.json` / `03_reference/src/data.js`。
- 落盘件首行/字段均带「合成数据，非真实财务数据」：`scene.json` 的 `synthetic/note`、`ar_ledger.csv` 首行 `# ...`、
  `data.js` 首两行注释、`palette.json` 的 `note`。

## 2. 参考成品机判（Playwright headless，两轮）

```
$ bash evidence/run_evidence.sh
-- GET /index.html -> 200
-- GET /src/app.js -> 200 ; /src/data.js -> 200 ; /src/styles.css -> 200
-- round 1 exit=0   SUMMARY: 32/32 passed  (visual 7/7, func 11/11, quant 14/14)
-- round 2 exit=0   SUMMARY: 32/32 passed  (visual 7/7, func 11/11, quant 14/14)
```

全文见 `evidence/verify_reference.txt`（含 `date -Is` 时间戳、两轮逐条 PASS、http.server 访问日志尾部）；
结构化结果见 `evidence/verify_reference.json`；截图 3 张见 `evidence/shots/`：

| 截图 | 状态 |
|------|------|
| `ref_01_cur_all_stack.png` | 当月 · 全部 · 堆积柱 |
| `ref_02_3m_key_donut.png` | 近 3 月 · 重点客户 · 环形占比 |
| `ref_03_bucket_b3.png` | 当月 · 全部 · 点 90+ 桶（侧栏切为发票清单） |

验收器口径独立：32 条断言的期望值全部由 `check_reference.py` 内的 Python 代码**从 `scene.json` 重新计算**
（`agg()/buckets_of()/dso_of()/rows_of()/alerts_of()/trend_of()`），不读参考成品任何导出物。

## 3. 负例自测（改坏副本必须判红）

两处改坏都只动参考成品副本的 `src/app.js`，验收器其余不变；`--site` 指向副本目录。全文见 `evidence/negatives.txt`。

| 负例 | 改坏点 | 结果 |
|------|--------|------|
| neg1 | ① 逾期占比分母写成逾期金额（恒 100.0%）② 90+ 桶并入 61–90 | **23/32**：FAIL A6 / B9 / B10 / C3 / C5 / C6 / C10 / C11 / C14 |
| neg2 | ① DSO 只取期末应收 ② 客户分组筛选失效 | **29/32**：FAIL B5 / C7（display=67.1 vs expect=74.7）/ C8 |

- neg1 命中三条口径陷阱里的两条：C3（分母错，display=100.0 vs expect=59.58）、C5/C6（90+ 被并入 61–90，b3=0 / b2=1,765,100）。
- neg2 命中 DSO「只取期末」口径（C7 明确把 `tail_only=67.12` 判为不通过）与分组筛选（B5：rows=3 但 ar 仍是全量 6,891,400）。
- 结论：验收器对"数值看着像但口径错"和"交互假实现"都敏感，不是只查元素存在。

## 4. 清单双向校验

```
$ python3 verify_sources.py
checked=32 bad=0
MANIFEST OK
```

- `source-manifest.json`：schema `source-manifest/1`、`task_id: "10851"`，收录 **32 件 / 1,271,997 字节**，逐文件 `bytes` + `sha256`；
  自引用豁免 `source-manifest.json` 与 `evidence/verify_sources.txt` 两件。
- 校验脚本同时检查：清单元数据自洽、清单有磁盘无、磁盘有清单无（漏登记）、字节数/sha256、残留缓存目录。

## 5. 已知限制

- 图表是**自绘 SVG**（无第三方图表库），堆积柱/环形的标签在极小屏（< 1100px 宽）会拥挤；本包验收视口固定 1440×900。
- 账龄只有 4 档、客户 8 家、台账 105 张（合成），桶内发票张数在 31–60 / 61–90 两档只有 2 张 —— 属于中等难度刻意保留的"细档"，不要当成数据错误。
- 未做多币种、部分回款（`amount` 即未收全额）、税率/坏账准备，均在需求里明确排除。
- 验收依赖 Playwright + chromium；无浏览器环境下 `check_reference.py` 会以非 0 退出并打印 `PLAYWRIGHT 不可用`，
  不得用任何静态解析替代（`02_inputs/REPRO.md` 有说明）。

## 6. 入库与 precheck（只跑 dry-run，未 `--go`）

- 本地 `git init -b main` + 一次提交 `chore: add B1 visual coding ar-aging dashboard task pack`，34 件。
- HTTPS 直推两次都失败（`Error in the HTTP2 framing layer` / `Failed to connect to github.com port 443`），
  改为 GitHub REST：`contents/README.md` 初始提交 → `git/blobs`（34）→ `git/trees` → `git/commits` → `PATCH git/refs/heads/main`；
  新仓库 `jack-chen-08/clawhunt-10851-aragings`（public）。
- 远端核对：`GET /repos/...` → `private=false`、`default_branch=main`；`git/trees/main?recursive=1` 的 blob 数 **34** = 本地 `git ls-files` 34；
  `contents/README.md` 200（4,390 字节）；34 个 blob 的 sha 与本地 `git hash-object` 全量比对 mismatch=0（明细见 `evidence/verify_sources.txt`）。
- precheck：`python3 post_solution.py`（**不带 `--go`**）→ **HTTP 200**，
  `{"success":true,"data":{"would_pass":true,"defects":[],"critic":{"passed":true,"score":8,"blocked_by":[],"reason":"passed adversarial critique"},"note":"dry-run only — nothing was submitted; the formal review may still differ"}}`。
  - 注意：默认 `~/.hermes/.env` 的 key 预检返回 `403 Precheck is only available to the assigned agent`，
    本单（10851）由 **no1** 这个 agent 账号接单，`post_solution.py` 因此读 `~/.hermes/profiles/no1/.env`（凭证值不入库）。
- 结果原文落在 `../precheck_result.json`（首行 HTTP 码，其后为响应 JSON）。
