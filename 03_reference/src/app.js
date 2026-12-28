/* 10851 应收账款账龄与回款看板 —— 参考成品逻辑（零依赖，纯静态）
 * 口径全部集中在「口径实现」一节；
 * 真源：window.__SCENE（由 02_inputs/tools/gen_inputs.py 生成）。
 */
(function () {
  'use strict';

  var S = window.__SCENE, C = S.config;
  var VIEWS = [{ key: 'stack', label: '分组堆积柱' }, { key: 'donut', label: '环形占比' }];
  var BUCKET_ORDER = ['b0', 'b1', 'b2', 'b3'];

  /* ==================== 口径实现 ==================== */
  function utc(iso) { var p = iso.split('-'); return Date.UTC(+p[0], +p[1] - 1, +p[2]); }
  function dayDiff(a, b) { return Math.round((utc(b) - utc(a)) / 86400000); }
  function agingDays(r, asOf) { return Math.max(0, dayDiff(r.due_date, asOf)); }
  function isOverdue(r, asOf) { return r.due_date < asOf; }
  // 桶：0–30（逾期≤30天，含未到期）→ 31–60 → 61–90 → 90+（逾期>90 天，独立最老档，不并入 61–90）
  function bucketOf(r, asOf) {
    var ov = isOverdue(r, asOf), ag = agingDays(r, asOf);
    if (!ov || ag <= 30) return 'b0';
    if (ag <= 60) return 'b1';
    if (ag <= 90) return 'b2';
    return 'b3';
  }
  // 快照纳入：开票日 ≤ 基准日，且（未收 或 收款日 > 基准日）
  function snapshot(asOf, group) {
    var g = group === undefined ? state.group : group;
    return S.invoices.filter(function (r) {
      if (r.issue_date > asOf) return false;
      if (r.settled_date && r.settled_date <= asOf) return false;
      if (g && g !== '全部' && r.group !== g) return false;
      return true;
    });
  }
  function arAt(asOf) { return snapshot(asOf, '全部').reduce(function (s, r) { return s + r.amount; }, 0); }
  function revenueOf(months) { return months.reduce(function (s, m) { return s + S.revenue[m]; }, 0); }
  // DSO = 平均应收余额 ÷ 期间营业收入 × 期间天数；平均=(期初+期末)/2
  function dsoOf(periodKey) {
    var p = C.periods.filter(function (x) { return x.key === periodKey; })[0];
    var ar0 = arAt(p.ar_begin), ar1 = arAt(p.as_of), revenue = revenueOf(p.revenue_months);
    return { arBegin: ar0, arEnd: ar1, avg: (ar0 + ar1) / 2, revenue: revenue, days: p.days,
             value: ((ar0 + ar1) / 2) / revenue * p.days };
  }
  function prevMonthEnd(m) {
    var keys = Object.keys(C.month_end).sort(), i = keys.indexOf(m);
    return i > 0 ? C.month_end[keys[i - 1]] : null;
  }
  function monthDso(m) {
    var ar1 = arAt(C.month_end[m]), ar0 = arAt(prevMonthEnd(m));
    return ((ar0 + ar1) / 2) / S.revenue[m] * C.month_days[m];
  }
  // 回款：收款日落在该月的发票金额合计
  function collections(month, group) {
    var g = group === undefined ? state.group : group;
    return S.invoices.filter(function (r) {
      return r.settled_date && r.settled_date.slice(0, 7) === month &&
        (g === '全部' || r.group === g);
    }).reduce(function (s, r) { return s + r.amount; }, 0);
  }

  /* ==================== 状态 ==================== */
  var state = {
    period: C.default_period, group: C.default_group, view: C.default_view,
    bucket: null, sortKey: 'ar', sortDir: 'desc'
  };

  var COLS = [
    { key: 'name', label: '客户', type: 'text' },
    { key: 'group', label: '分组', type: 'text' },
    { key: 'ar', label: '应收余额', type: 'num' },
    { key: 'overdue', label: '逾期金额', type: 'num' },
    { key: 'ratio', label: '逾期占比', type: 'num' },
    { key: 'b90', label: '90+ 档', type: 'num' },
    { key: 'maxDays', label: '最长逾期(天)', type: 'num' },
    { key: 'coll', label: '期间回款', type: 'num' }
  ];

  /* ==================== 聚合 ==================== */
  function summarize() {
    var rows = snapshot(S.as_of), buckets = { b0: 0, b1: 0, b2: 0, b3: 0 };
    var ar = 0, overdue = 0;
    rows.forEach(function (r) {
      ar += r.amount;
      if (isOverdue(r, S.as_of)) overdue += r.amount;
      buckets[bucketOf(r, S.as_of)] += r.amount;
    });
    return { ar: ar, overdue: overdue, ratio: ar ? overdue / ar * 100 : 0, buckets: buckets, rows: rows };
  }
  function periodObj() { return C.periods.filter(function (p) { return p.key === state.period; })[0]; }
  function periodCollections() {
    var p = periodObj();
    return p.highlight.reduce(function (s, m) { return s + collections(m, state.group); }, 0);
  }
  function customerRows() {
    var p = periodObj(), map = {};
    S.customers.forEach(function (c) {
      if (state.group !== '全部' && c.group !== state.group) return;
      map[c.name] = { name: c.name, group: c.group, ar: 0, overdue: 0, b90: 0, maxDays: 0, coll: 0, invoices: 0 };
    });
    snapshot(S.as_of).forEach(function (r) {
      var o = map[r.customer]; if (!o) return;
      o.ar += r.amount; o.invoices++;
      var ag = agingDays(r, S.as_of);
      if (isOverdue(r, S.as_of)) { o.overdue += r.amount; o.maxDays = Math.max(o.maxDays, ag); }
      if (bucketOf(r, S.as_of) === 'b3') o.b90 += r.amount;
    });
    S.invoices.forEach(function (r) {
      if (!r.settled_date) return;
      var m = r.settled_date.slice(0, 7);
      if (p.highlight.indexOf(m) < 0) return;
      var o = map[r.customer]; if (!o) return;
      o.coll += r.amount;
    });
    var list = Object.keys(map).map(function (k) {
      var o = map[k]; o.ratio = o.ar ? o.overdue / o.ar * 100 : 0; return o;
    });
    list.sort(function (a, b) {
      var k = state.sortKey, x = a[k], y = b[k];
      if (typeof x === 'string') return state.sortDir === 'asc' ? x.localeCompare(y) : y.localeCompare(x);
      if (x === y) return a.name.localeCompare(b.name);
      return state.sortDir === 'asc' ? x - y : y - x;
    });
    return list;
  }
  function groupBuckets() {
    var out = {};
    C.groups.filter(function (g) { return g !== '全部'; }).forEach(function (g) {
      out[g] = { b0: 0, b1: 0, b2: 0, b3: 0 };
    });
    snapshot(S.as_of, '全部').forEach(function (r) {
      if (out[r.group]) out[r.group][bucketOf(r, S.as_of)] += r.amount;
    });
    return out;
  }
  function alertInvoices() {
    return snapshot(S.as_of).filter(function (r) { return bucketOf(r, S.as_of) === 'b3'; })
      .sort(function (a, b) { return b.amount - a.amount; })
      .slice(0, C.alert_top);
  }
  function bucketInvoices(b) {
    return snapshot(S.as_of).filter(function (r) { return bucketOf(r, S.as_of) === b; })
      .sort(function (a, b) { return b.amount - a.amount; });
  }

  /* ==================== 格式化 ==================== */
  function money(n) { return Math.round(n).toLocaleString('en-US'); }
  function wan(n) { return (n / 10000).toFixed(1); }
  function pct(n) { return n.toFixed(1) + '%'; }
  function bucketLabel(k) { return C.buckets.filter(function (b) { return b.key === k; })[0].label; }
  function bucketColor(k) { return S.palette[k]; }
  function el(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }

  /* ==================== 头部 / 控件 ==================== */
  function buildControls() {
    el('periodSeg').innerHTML = C.periods.map(function (p) {
      return '<button type="button" data-period="' + p.key + '" title="DSO 期间口径：' +
        p.revenue_months.join('、') + '，' + p.days + ' 天">' + p.label + '</button>';
    }).join('');
    el('viewSeg').innerHTML = VIEWS.map(function (v) {
      return '<button type="button" data-view="' + v.key + '">' + v.label + '</button>';
    }).join('');
    el('groupSel').innerHTML = C.groups.map(function (g) {
      return '<option value="' + g + '">' + g + '</option>';
    }).join('');
    el('bucketChips').innerHTML = BUCKET_ORDER.map(function (k) {
      return '<button type="button" class="chip" data-bucket="' + k + '">' +
        '<i style="background:' + bucketColor(k) + '"></i>' + bucketLabel(k) +
        '<span data-chip-pct="' + k + '"></span></button>';
    }).join('');
    el('theadRow').innerHTML = COLS.map(function (c) {
      return '<th data-sort="' + c.key + '" title="点击排序">' + c.label + '</th>';
    }).join('');
  }

  function syncControls() {
    Array.prototype.forEach.call(document.querySelectorAll('#periodSeg button'), function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-period') === state.period ? 'true' : 'false');
    });
    Array.prototype.forEach.call(document.querySelectorAll('#viewSeg button'), function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-view') === state.view ? 'true' : 'false');
    });
    Array.prototype.forEach.call(document.querySelectorAll('#bucketChips .chip'), function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-bucket') === state.bucket ? 'true' : 'false');
    });
    el('groupSel').value = state.group;
    Array.prototype.forEach.call(document.querySelectorAll('#theadRow th'), function (th) {
      if (th.getAttribute('data-sort') === state.sortKey) th.setAttribute('aria-sort', state.sortDir === 'asc' ? 'ascending' : 'descending');
      else th.removeAttribute('aria-sort');
    });
  }

  /* ==================== KPI ==================== */
  function renderKpis(s) {
    var dso = dsoOf(state.period);
    setKpi('receivable', money(s.ar), '期间回款 ' + wan(periodCollections()) + ' 万元');
    setKpi('overdue', money(s.overdue), '90+ 档 ' + wan(s.buckets.b3) + ' 万元');
    setKpi('overdueRatio', pct(s.ratio), '逾期金额 ÷ 应收总额');
    setKpi('dso', dso.value.toFixed(1) + ' 天',
      '平均应收 ' + wan(dso.avg) + ' 万 ÷ 营收 ' + wan(dso.revenue) + ' 万 × ' + dso.days + ' 天');
  }
  function setKpi(name, value, sub) {
    var node = document.querySelector('[data-kpi="' + name + '"]');
    node.querySelector('[data-kpi-value]').textContent = value;
    node.querySelector('[data-kpi-sub]').textContent = sub;
  }

  /* ==================== 账龄分布图 ==================== */
  function svgSize(svg, defW, defH) {
    var box = svg.getBoundingClientRect();
    return { w: Math.max(defW, Math.round(box.width)), h: Math.max(defH, Math.round(box.height)) };
  }
  function renderAging(s) {
    var svg = el('agingChart'), sz = svgSize(svg, 520, 150), W = sz.w, H = sz.h;
    BUCKET_ORDER.forEach(function (k) {
      var t = document.querySelector('[data-chip-pct="' + k + '"]');
      if (t) t.textContent = ' · ' + pct(s.ar ? s.buckets[k] / s.ar * 100 : 0);
    });
    if (state.view === 'donut') svg.innerHTML = donutSvg(s, W, H);
    else svg.innerHTML = stackSvg(s, W, H);
  }

  function niceMax(v) {
    var step = Math.pow(10, Math.floor(Math.log10(v || 1)));
    return Math.ceil(v / step) * step;
  }

  function stackSvg(s, W, H) {
    var gs = C.groups.filter(function (g) { return g !== '全部'; });
    var data = groupBuckets();
    var totals = gs.map(function (g) { return BUCKET_ORDER.reduce(function (a, k) { return a + data[g][k]; }, 0); });
    var max = niceMax(Math.max.apply(null, totals.concat([1])));
    var padL = 48, padR = 12, padT = 18, padB = 24;
    var plotW = W - padL - padR, plotH = H - padT - padB;
    var bw = Math.min(52, plotW / gs.length * 0.46);
    var out = [];
    out.push('<line x1="' + padL + '" y1="' + padT + '" x2="' + (W - padR) + '" y2="' + padT + '" stroke="' + S.palette.grid + '" stroke-width="1"/>');
    for (var i = 0; i <= 4; i++) {
      var tv = max * i / 4, y = padT + plotH - plotH * i / 4;
      out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) +
        '" stroke="' + S.palette.grid + '" stroke-width="1"/>');
      out.push('<text x="' + (padL - 6) + '" y="' + (y + 3.5).toFixed(1) + '" text-anchor="end" font-size="10" fill="' +
        S.palette.muted + '">' + (tv / 10000).toFixed(0) + '万</text>');
    }
    gs.forEach(function (g, gi) {
      var cx = padL + plotW * (gi + 0.5) / gs.length;
      var acc = 0;
      BUCKET_ORDER.forEach(function (k) {
        var v = data[g][k]; if (!v) return;
        var h = plotH * v / max, y = padT + plotH - plotH * (acc + v) / max;
        acc += v;
        out.push('<rect data-group="' + g + '" data-bucket="' + k + '" data-value="' + v +
          '" x="' + (cx - bw / 2).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1) +
          '" height="' + h.toFixed(1) + '" fill="' + bucketColor(k) + '" rx="2" data-tip="' +
          g + ' · ' + bucketLabel(k) + '|金额 ' + money(v) + ' 元|占该组 ' + (v / totals[gi] * 100).toFixed(1) + '%"></rect>');
      });
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (padT + plotH - plotH * totals[gi] / max - 5).toFixed(1) +
        '" text-anchor="middle" font-size="10.5" fill="' + S.palette.ink + '" font-weight="600">' +
        (totals[gi] / 10000).toFixed(0) + '万</text>');
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="11" fill="' +
        S.palette.muted + '">' + g + '</text>');
    });
    return out.join('');
  }

  function donutSvg(s, W, H) {
    var cx = W * 0.36, cy = H / 2 + 4, R = Math.min(H / 2 - 16, 74), r = R * 0.58;
    var total = s.ar || 1, a0 = -Math.PI / 2, out = [];
    BUCKET_ORDER.forEach(function (k) {
      var v = s.buckets[k], frac = v / total, a1 = a0 + frac * Math.PI * 2;
      var large = frac > 0.5 ? 1 : 0;
      function pt(rad, ang) { return [(cx + rad * Math.cos(ang)).toFixed(2), (cy + rad * Math.sin(ang)).toFixed(2)]; }
      var p1 = pt(R, a0), p2 = pt(R, a1), p3 = pt(r, a1), p4 = pt(r, a0);
      var d = 'M' + p1 + 'A' + R + ' ' + R + ' 0 ' + large + ' 1 ' + p2 +
        'L' + p3 + 'A' + r + ' ' + r + ' 0 ' + large + ' 0 ' + p4 + 'Z';
      out.push('<path data-bucket="' + k + '" data-value="' + v + '" data-pct="' + (frac * 100).toFixed(1) +
        '" d="' + d + '" fill="' + bucketColor(k) + '" stroke="#fff" stroke-width="1.5" data-tip="' +
        bucketLabel(k) + '|金额 ' + money(v) + ' 元|占应收总额 ' + (frac * 100).toFixed(1) + '%"></path>');
      if (frac > 0.04) {
        var am = (a0 + a1) / 2, pl = pt((R + r) / 2, am);
        out.push('<text x="' + pl[0] + '" y="' + (parseFloat(pl[1]) + 3.5) + '" text-anchor="middle" font-size="10" fill="#fff" font-weight="600">' +
          (frac * 100).toFixed(0) + '%</text>');
      }
      a0 = a1;
    });
    out.push('<text x="' + cx + '" y="' + (cy - 4) + '" text-anchor="middle" font-size="10" fill="' + S.palette.muted + '">应收总额</text>');
    out.push('<text x="' + cx + '" y="' + (cy + 14) + '" text-anchor="middle" font-size="14" font-weight="700" fill="' + S.palette.ink + '">' +
      (total / 10000).toFixed(0) + ' 万</text>');
    // 右侧图例
    var lx = W * 0.66, ly = 26;
    BUCKET_ORDER.forEach(function (k, i) {
      var y = ly + i * 26;
      out.push('<rect x="' + lx + '" y="' + (y - 9) + '" width="10" height="10" rx="2" fill="' + bucketColor(k) + '"></rect>');
      out.push('<text x="' + (lx + 16) + '" y="' + y + '" font-size="11" fill="' + S.palette.ink + '">' + bucketLabel(k) + '</text>');
      out.push('<text x="' + (lx + 16) + '" y="' + (y + 13) + '" font-size="10.5" fill="' + S.palette.muted + '">' +
        (s.buckets[k] / 10000).toFixed(1) + ' 万 · ' + (s.ar ? (s.buckets[k] / s.ar * 100).toFixed(1) : '0.0') + '%</text>');
    });
    return out.join('');
  }

  /* ==================== 回款趋势 + DSO 折线 ==================== */
  function renderTrend() {
    var svg = el('trendChart'), sz = svgSize(svg, 470, 150), W = sz.w, H = sz.h;
    var months = C.trend_months, hl = periodObj().highlight;
    var cols = months.map(function (m) { return collections(m, state.group); });
    var dsos = months.map(function (m) { return monthDso(m); });
    var maxC = niceMax(Math.max.apply(null, cols.concat([1]))), minD = Math.min.apply(null, dsos) * 0.9, maxD = Math.max.apply(null, dsos) * 1.08;
    var padL = 46, padR = 40, padT = 16, padB = 26;
    var plotW = W - padL - padR, plotH = H - padT - padB, out = [];
    for (var i = 0; i <= 3; i++) {
      var y = padT + plotH - plotH * i / 3;
      out.push('<line x1="' + padL + '" y1="' + y.toFixed(1) + '" x2="' + (W - padR) + '" y2="' + y.toFixed(1) +
        '" stroke="' + S.palette.grid + '"/>');
      out.push('<text x="' + (padL - 6) + '" y="' + (y + 3.5).toFixed(1) + '" text-anchor="end" font-size="10" fill="' +
        S.palette.muted + '">' + (maxC * i / 3 / 10000).toFixed(0) + '万</text>');
      out.push('<text x="' + (W - padR + 6) + '" y="' + (y + 3.5).toFixed(1) + '" font-size="10" fill="' +
        S.palette.muted + '">' + (minD + (maxD - minD) * i / 3).toFixed(0) + '</text>');
    }
    var bw = Math.min(26, plotW / months.length * 0.42);
    var pts = [];
    months.map(function (m, idx) {
      var cx = padL + plotW * (idx + 0.5) / months.length;
      var h = plotH * cols[idx] / maxC, y = padT + plotH - h;
      var dim = hl.indexOf(m) < 0;
      out.push('<rect class="trend-bar' + (dim ? ' dim' : '') + '" data-month="' + m + '" data-value="' + cols[idx] +
        '" x="' + (cx - bw / 2).toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + bw.toFixed(1) +
        '" height="' + Math.max(1, h).toFixed(1) + '" rx="2" fill="' + S.palette.accent +
        '" opacity="' + (dim ? 0.28 : 0.88) + '" data-tip="' + m + ' 回款|' + money(cols[idx]) +
        ' 元|' + (dim ? '不在当前期间' : '当期回款') + '"></rect>');
      out.push('<text x="' + cx.toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="10.5" fill="' +
        (dim ? S.palette.muted : S.palette.ink) + '">' + (+m.slice(5)) + '月</text>');
      var dy = padT + plotH - plotH * (dsos[idx] - minD) / (maxD - minD);
      pts.push(cx.toFixed(1) + ',' + dy.toFixed(1));
      out.push('<circle data-month="' + m + '" data-dso="' + dsos[idx].toFixed(2) + '" cx="' + cx.toFixed(1) +
        '" cy="' + dy.toFixed(1) + '" r="3" fill="#fff" stroke="#b0453f" stroke-width="1.6" data-tip="' +
        m + ' DSO|' + dsos[idx].toFixed(1) + ' 天|全公司口径"></circle>');
    });
    out.push('<polyline id="dsoLine" points="' + pts.join(' ') + '" fill="none" stroke="#b0453f" stroke-width="1.8" stroke-linejoin="round"></polyline>');
    svg.innerHTML = out.join('');
  }

  /* ==================== 明细表 ==================== */
  function renderTable() {
    var rows = customerRows(), body = el('detailBody');
    var cls = { '重点客户': 'g1', '区域经销': 'g2', '零星客户': 'g3' };
    el('tableHint').textContent = '共 ' + rows.length + ' 户 · 分组：' + state.group + ' · 基准日 ' + S.as_of;
    body.innerHTML = rows.map(function (r) {
      return '<tr data-customer="' + r.name + '" data-ar="' + r.ar + '" data-overdue="' + r.overdue +
        '" data-ratio="' + r.ratio.toFixed(1) + '" data-b90="' + r.b90 + '">' +
        '<td>' + r.name + '</td>' +
        '<td><span class="pill ' + (cls[r.group] || '') + '">' + r.group + '</span></td>' +
        '<td data-col="ar">' + money(r.ar) + '</td>' +
        '<td data-col="overdue" class="' + (r.overdue > 0 ? 'neg' : '') + '">' + money(r.overdue) + '</td>' +
        '<td data-col="ratio">' + pct(r.ratio) + '</td>' +
        '<td data-col="b90">' + money(r.b90) + '</td>' +
        '<td data-col="maxDays">' + r.maxDays + '</td>' +
        '<td data-col="coll">' + money(r.coll) + '</td></tr>';
    }).join('');
  }

  /* ==================== 侧栏（告警 / 桶内发票） ==================== */
  function renderPanel() {
    var list = el('panelList'), title = el('panelTitle'), hint = el('panelHint');
    if (state.bucket) {
      var all = bucketInvoices(state.bucket), show = all.slice(0, 6);
      title.textContent = bucketLabel(state.bucket) + ' · 发票清单';
      hint.textContent = '共 ' + all.length + ' 张，按金额降序显示前 ' + show.length + ' 张';
      list.innerHTML = show.length ? show.map(function (r) {
        return '<li data-invoice="' + r.id + '" data-bucket="' + state.bucket + '" data-value="' + r.amount + '">' +
          '<span class="who"><b>' + r.customer + '</b><span>' + r.id + ' · 到期 ' + r.due_date +
          ' · 逾期 ' + agingDays(r, S.as_of) + ' 天</span></span>' +
          '<span class="amt">' + money(r.amount) + '<small>' + bucketLabel(state.bucket) + '</small></span></li>';
      }).join('') : '<li class="empty">该桶内无发票</li>';
    } else {
      var list2 = alertInvoices();
      title.textContent = '超账期告警';
      hint.textContent = '逾期 > ' + C.alert_min_days + ' 天 · 按金额降序前 ' + C.alert_top + ' 张';
      list.innerHTML = list2.length ? list2.map(function (r) {
        return '<li class="alert" data-invoice="' + r.id + '" data-bucket="b3" data-value="' + r.amount + '">' +
          '<span class="who"><b>' + r.customer + '</b><span>' + r.id + ' · 到期 ' + r.due_date + '</span></span>' +
          '<span class="amt">' + money(r.amount) + '<small>逾期 ' + agingDays(r, S.as_of) + ' 天</small></span></li>';
      }).join('') : '<li class="empty">无超账期发票</li>';
    }
  }

  /* ==================== 渲染总入口 ==================== */
  function render() {
    var s = summarize();
    syncControls();
    renderKpis(s);
    renderAging(s);
    renderTrend();
    renderTable();
    renderPanel();
  }

  /* ==================== 事件 ==================== */
  function bind() {
    el('periodSeg').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-period]'); if (!b) return;
      state.period = b.getAttribute('data-period'); render();
    });
    el('viewSeg').addEventListener('click', function (e) {
      var b = e.target.closest('button[data-view]'); if (!b) return;
      state.view = b.getAttribute('data-view'); render();
    });
    el('groupSel').addEventListener('change', function (e) {
      state.group = e.target.value; render();
    });
    el('bucketChips').addEventListener('click', function (e) {
      var b = e.target.closest('[data-bucket]'); if (!b) return;
      var k = b.getAttribute('data-bucket');
      state.bucket = state.bucket === k ? null : k; render();
    });
    el('agingChart').addEventListener('click', function (e) {
      var t = e.target.closest('[data-bucket]'); if (!t) return;
      var k = t.getAttribute('data-bucket');
      state.bucket = state.bucket === k ? null : k; render();
    });
    el('theadRow').addEventListener('click', function (e) {
      var th = e.target.closest('th[data-sort]'); if (!th) return;
      var k = th.getAttribute('data-sort');
      if (state.sortKey === k) state.sortDir = state.sortDir === 'desc' ? 'asc' : 'desc';
      else { state.sortKey = k; state.sortDir = 'desc'; }
      renderTable(); syncControls();
    });
    // tooltip
    var tip = el('tooltip');
    document.addEventListener('mouseover', function (e) {
      var t = e.target.closest ? e.target.closest('[data-tip]') : null;
      if (!t) return;
      tip.textContent = t.getAttribute('data-tip').split('|').join('\n');
      tip.hidden = false;
    });
    document.addEventListener('mousemove', function (e) {
      if (tip.hidden) return;
      var x = e.clientX + 12, y = e.clientY + 12;
      var w = tip.offsetWidth, h = tip.offsetHeight;
      if (x + w > window.innerWidth - 6) x = e.clientX - w - 10;
      if (y + h > window.innerHeight - 6) y = e.clientY - h - 10;
      tip.style.left = x + 'px'; tip.style.top = y + 'px';
    });
    document.addEventListener('mouseout', function (e) {
      var t = e.target.closest ? e.target.closest('[data-tip]') : null;
      if (t) tip.hidden = true;
    });
    window.addEventListener('resize', render);
  }

  /* ==================== 对外契约 ==================== */
  window.Dashboard = {
    getState: function () {
      var s = summarize(), dso = dsoOf(state.period);
      return {
        period: state.period, group: state.group, view: state.view, bucket: state.bucket,
        sortKey: state.sortKey, sortDir: state.sortDir,
        kpi: {
          receivable: s.ar, overdue: s.overdue, overdueRatio: s.ratio,
          dso: dso.value, collections: periodCollections()
        },
        buckets: s.buckets,
        bucketPct: BUCKET_ORDER.reduce(function (o, k) { o[k] = s.ar ? s.buckets[k] / s.ar * 100 : 0; return o; }, {}),
        rows: customerRows().length,
        alerts: alertInvoices().length,
        bucketInvoices: state.bucket ? bucketInvoices(state.bucket).length : 0
      };
    },
    setPeriod: function (k) { state.period = k; render(); },
    setGroup: function (g) { state.group = g; render(); },
    setView: function (v) { state.view = v; render(); },
    setBucket: function (b) { state.bucket = b || null; render(); },
    sortBy: function (k) {
      if (state.sortKey === k) state.sortDir = state.sortDir === 'desc' ? 'asc' : 'desc';
      else { state.sortKey = k; state.sortDir = 'desc'; }
      renderTable(); syncControls();
    },
    dsoOf: dsoOf, collections: collections, monthDso: monthDso, snapshot: snapshot, bucketOf: bucketOf
  };

  function boot() {
    var root = document.documentElement.style;
    Object.keys(S.palette).forEach(function (k) {
      if (/^[a-z0-9_]+$/.test(k) && k.indexOf('g_') !== 0) root.setProperty('--' + k, S.palette[k]);
    });
    document.querySelector('[data-asof]').textContent = S.as_of;
    buildControls();
    bind();
    render();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
