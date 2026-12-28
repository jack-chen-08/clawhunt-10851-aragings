# 构建说明 · 参考成品（03_reference）

**零构建**：纯静态，无 npm、无打包器、无 CDN。`index.html` 直接双击即可打开。

## 文件

| 文件 | 作用 |
|------|------|
| `index.html` | 唯一页面：顶栏（期间/分组）→ 4 张 KPI → 账龄分布 + 回款趋势 → 明细表 + 侧栏 |
| `src/data.js` | `window.__SCENE = {...}`，由 `02_inputs/tools/gen_inputs.py` 从 `scene.json` 生成，**勿手改** |
| `src/app.js` | 全部口径计算（K1–K13）+ SVG 绘图 + 交互 + `window.Dashboard` 契约 |
| `src/styles.css` | 浅色财务主题；色板由 `app.js` 从 `scene.json.palette` 注入 CSS 变量 |

## 运行

```bash
cd 03_reference
python3 -m http.server 8131     # 然后浏览器开 http://127.0.0.1:8131/index.html
# 或直接：file:///<绝对路径>/03_reference/index.html
```
视口 1440×900 下不出现滚动条；其它视口会重排（`resize` 触发重绘），但验收按 1440×900。

## 结构约定

- `index.html` 只放骨架与 `data-*` 钩子（见 `02_inputs/设计稿_账龄看板.md` §5），所有数值由 `app.js` 写 DOM，**不硬编码业务数值**。
- 所有日期比较用 ISO 字符串比较（`YYYY-MM-DD`），天数差用 UTC 毫秒差，避免时区漂移。
- 重绘模型：`state` 变化 → `render()` 全量重绘（8 户 + 31 张快照发票，规模小，无性能问题）。
- 对外接口：`window.Dashboard.getState()` 返回当前口径下的 KPI / 桶 / 行数 / 告警数；
  另有 `setPeriod / setGroup / setView / setBucket / sortBy`（验收器主要走真实点击，接口仅作兜底）。

## 自检

```bash
cd .. && python3 04_rubric/check_reference.py --out /tmp/r10851.json   # 32/32 passed, exit 0
```
