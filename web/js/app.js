/* P2P audit dashboard: loads data/dashboard.json and renders one tab at a time. */
"use strict";

const App = (() => {
  const state = {
    data: null,
    tab: "overview",
    filters: { dir: "", sup: "", min: 0, excludeCare: true },
    dupView: "exact",
    splitThreshold: 0,
    histThreshold: 5000,
    benfordSet: "all",
    benfordDigits: 1,
  };
  const FILTERED_TABS = new Set(["duplicates", "splits", "calendar", "round"]);

  // ------------------------------------------------------------ formatting and DOM helpers
  const nf = new Intl.NumberFormat("en-GB");
  const gbp = (v) => `${v < 0 ? "-" : ""}£${nf.format(Math.round(Math.abs(v)))}`;
  const gbp2 = (v) => `£${Number(v).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  const gbpShort = (v) => (Math.abs(v) >= 1e6 ? `£${(v / 1e6).toFixed(1)}m` :
    Math.abs(v) >= 1e3 ? `£${(v / 1e3).toFixed(0)}k` : `£${Math.round(v)}`);
  const pct = (v, d = 1) => `${(v * 100).toFixed(d)}%`;
  const num = (v) => nf.format(v);

  function h(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v);
    }
    for (const c of children.flat()) {
      if (c == null || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }

  const card = (...children) => h("div", { class: "card" }, ...children);
  const kpi = (label, value, note) => h("div", { class: "kpi" }, h("div", { class: "l" }, label),
    h("div", { class: "v" }, value), note ? h("div", { class: "note" }, note) : null);

  function seg(options, current, onPick) {
    return h("div", { class: "seg", role: "group" }, options.map(([value, label]) =>
      h("button", { "aria-pressed": String(value === current), onclick: () => onPick(value) }, label)));
  }

  // ------------------------------------------------------------ data access and filters
  const line = (id) => {
    const [txn, date, supplier, amount, purpose, directorate] = state.data.lines[id];
    return { txn, date, supplier, amount, purpose, directorate };
  };

  function annotate(rows) {
    for (const r of rows) {
      if (r.lines) r.dirs = [...new Set(r.lines.map((id) => state.data.lines[id][5]))];
    }
  }

  function applyFilters(rows, amountOf) {
    const { dir, sup, min, excludeCare } = state.filters;
    const q = sup.trim().toUpperCase();
    return rows.filter((r) => {
      if (excludeCare && r.care === true) return false;
      if (dir && r.dirs && !r.dirs.includes(dir)) return false;
      if (q && !`${r.supplier || ""} ${r.supplier_a || ""} ${r.supplier_b || ""}`.includes(q)) return false;
      return amountOf(r) >= min;
    });
  }

  function sumBy(rows, keyOf, valueOf) {
    const m = new Map();
    for (const r of rows) {
      for (const k of [].concat(keyOf(r))) m.set(k, (m.get(k) || 0) + valueOf(r));
    }
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }

  // ------------------------------------------------------------ drill-down drawer
  function openLines(title, note, ids) {
    const rows = ids.map(line);
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-note").textContent =
      `${note} ${rows.length} payment line(s), total ${gbp2(rows.reduce((s, r) => s + r.amount, 0))}.`;
    Table.render(document.getElementById("drawer-body"), [
      { key: "date", label: "Date paid", nowrap: true },
      { key: "txn", label: "Voucher", nowrap: true },
      { key: "supplier", label: "Supplier" },
      { key: "amount", label: "Amount", num: true, fmt: gbp2 },
      { key: "purpose", label: "Purpose" },
      { key: "directorate", label: "Directorate" },
    ], rows, { noun: "payment lines", csvName: "payment_lines.csv", sort: { key: "date", dir: 1 } });
    const drawer = document.getElementById("drawer");
    drawer.hidden = false;
    document.getElementById("scrim").hidden = false;
    document.getElementById("drawer-close").focus();
  }

  function closeDrawer() {
    document.getElementById("drawer").hidden = true;
    document.getElementById("scrim").hidden = true;
  }

  function directorateChart(container, rows, valueOf, title) {
    const top = sumBy(rows, (r) => r.dirs || [], valueOf).slice(0, 10);
    container.replaceChildren(h("h3", {}, title),
      h("p", { class: "note" }, "Click a bar to filter to that directorate."));
    const box = h("div", { class: "chart" });
    container.appendChild(box);
    if (!top.length) { box.textContent = "No flags match the filters."; return; }
    Charts.hbars(box, { labels: top.map((t) => t[0]), values: top.map((t) => t[1]), fmt: gbpShort,
      tipRows: (i) => [["Value", gbp(top[i][1])]],
      onClick: (i) => setFilter("dir", top[i][0]) });
  }

  // ------------------------------------------------------------ tabs
  // Where each report finding is explored in the app: [tab, filter overrides, view state].
  const FINDING_LINKS = {
    F1: ["duplicates", {}, { dupView: "exact" }],
    F2: ["duplicates", { excludeCare: false }, { dupView: "fuzzy" }],
    F3: ["splits", {}, {}],
    F4: ["duplicates", { sup: "QUALIA", excludeCare: false }, { dupView: "exact" }],
    F5: ["calendar", {}, {}],
    F6: ["benford", {}, {}],
    F7: ["duplicates", { sup: "ALCEDO", excludeCare: false }, { dupView: "exact" }],
    F8: ["concentration", {}, {}],
  };

  function openFinding(id) {
    const [tab, filters, view] = FINDING_LINKS[id];
    resetFilters();
    for (const [k, v] of Object.entries(filters)) setFilter(k, v, false);
    Object.assign(state, view);
    go(tab);
  }

  function overview(root) {
    const p = state.data.summary.profile;
    const months = p.by_month;
    const chart = h("div", { class: "chart" });
    const ratingClass = (r) => r.toLowerCase().split(/[ /(]/)[0];
    root.replaceChildren(
      h("div", { class: "hero" },
        h("h2", {}, `Every one of ${num(p.lines)} council payments, tested for duplicates, ` +
          "split orders and other red flags"),
        h("p", {}, `Rochdale Borough Council published ${gbp(p.gross_payments)} of supplier ` +
          `payments for ${p.date_min} to ${p.date_max}. This dashboard runs ten internal-audit ` +
          "analytics over the full population and lets you drill from each flag down to the " +
          "individual payment lines."),
        h("p", {}, "Flags are indicators for follow-up, not findings of error or fraud."),
        h("button", { class: "ghost", onclick: () => go("about") }, "How the tests work →")),
      h("div", { class: "kpis" },
        kpi("Payment lines", num(p.lines), `${p.date_min} to ${p.date_max}`),
        kpi("Gross payments", gbp(p.gross_payments), `Net ${gbp(p.net)} after credits`),
        kpi("Vouchers", num(p.vouchers)),
        kpi("Named suppliers", num(p.named_suppliers)),
        kpi("Redacted lines", num(p.redacted_lines), `${pct(p.redacted_lines / p.lines)} of lines`)),
      h("div", { class: "section-title" }, h("h2", {}, "Findings"),
        h("span", { class: "note" }, "Ratings are a provisional view of follow-up priority")),
      h("div", { class: "findings" }, state.data.report.findings.map((f) =>
        h("article", { class: `fcard ${ratingClass(f.rating)}` },
          h("div", { class: "id" }, `${f.id} · `, h("span", { class: `badge ${
            ratingClass(f.rating) === "high" ? "flag" : ""}` }, f.rating)),
          h("h3", {}, f.area), h("p", {}, f.detail),
          h("button", { class: "ghost", onclick: () => openFinding(f.id) }, "Explore the data →")))),
      card(h("h2", {}, "Spend by month"), chart,
        h("p", { class: "note" }, "Value of all payment lines, net of credits.")));
    Charts.bars(chart, { labels: months.map((m) => m.date), values: months.map((m) => m.sum),
      yFmt: gbpShort, ariaLabel: "Spend by month", height: 220,
      tipRows: (i) => [["Value", gbp(months[i].sum)], ["Lines", num(months[i].size)]] });
  }

  function about(root) {
    const r = state.data.report;
    const testsBox = h("div");
    const mapBox = h("div");
    root.replaceChildren(
      h("div", { class: "card prose" },
        h("h2", {}, "About this dashboard"),
        h("p", {}, "A portfolio internal-audit analytics project. It applies standard " +
          "procure-to-pay tests to a real, openly licensed public-sector ledger and presents the " +
          "results so a reviewer can check every flag against the underlying payments."),
        h("h3", {}, "Data"),
        h("p", {}, `${state.data.meta.source}. Licence: ${state.data.meta.licence}. Fields: ` +
          "directorate, supplier, date paid, amount, purpose and voucher number. Supplier names " +
          "redacted as personal data stay in totals and Benford but are excluded from " +
          "supplier-level tests."),
        h("h3", {}, "Limits"),
        h("ul", {},
          h("li", {}, "No invoice numbers, purchase orders, approvers or bank details are " +
            "published, so fuzzy invoice matching could not run; supplier-name matching stands in."),
          h("li", {}, state.data.meta.thresholds_note),
          h("li", {}, "Care placements paid per client at standard tariffs are tagged and can be " +
            "hidden with the filter; the keyword list is a judgement to agree with the council."),
          h("li", {}, "Results describe the files as downloaded on 15 December 2026.")),
        h("p", {}, "Code, tests, the full findings report (PDF) and the notebook are in the ",
          h("a", { href: "https://github.com/Alpha-analyst/p2p-audit-analytics" }, "GitHub repository"),
          ".")),
      card(h("h2", {}, "The tests"), testsBox),
      card(h("h2", {}, "Mapping to professional standards"),
        h("p", { class: "note" }, "IIA Global Internal Audit Standards (effective 9 January " +
          "2025) and ICAI Standards on Internal Audit (compendium as on February 2026). ICAI " +
          "mapping is by standard title; the compendium text was not available."), mapBox));
    Table.render(testsBox, [{ key: "test", label: "Test" }, { key: "rule", label: "Rule" }],
      r.tests, { noun: "tests" });
    Table.render(mapBox, [{ key: "element", label: "Work element / finding" },
      { key: "iia", label: "IIA GIAS (2024)" }, { key: "icai", label: "ICAI SIA (2026)" }],
    r.mapping, { noun: "rows" });
  }

  const DUP_VIEWS = [["exact", "Exact duplicates"], ["near", "Same amount within 7 days"],
    ["fuzzy", "Similar supplier names"]];

  function duplicates(root) {
    const view = state.dupView;
    const side = h("div", { class: "card" });
    const tableBox = h("div");
    root.replaceChildren(seg(DUP_VIEWS, view, (v) => { state.dupView = v; render(); }));
    if (view === "fuzzy") {
      const rows = applyFilters(state.data.fuzzy, (r) => r.amount);
      root.append(card(h("h2", {}, "Same date and amount, near-identical supplier names"),
        h("p", { class: "note" }, "Token-sort similarity ≥ 90. Could be one supplier set up " +
          "twice in the vendor master. The directorate filter does not apply here."), tableBox));
      Table.render(tableBox, [
        { key: "date", label: "Date", nowrap: true }, { key: "amount", label: "Amount", num: true, fmt: gbp2 },
        { key: "supplier_a", label: "Supplier A" }, { key: "supplier_b", label: "Supplier B" },
        { key: "score", label: "Similarity", num: true },
      ], rows, { noun: "matches", csvName: "fuzzy_supplier_names.csv" });
      return;
    }
    const exact = view === "exact";
    const source = exact ? state.data.exact : state.data.near;
    const valueOf = exact ? (r) => r.value_at_risk : (r) => r.amount;
    const rows = applyFilters(source, (r) => r.amount);
    const total = rows.reduce((s, r) => s + valueOf(r), 0);
    root.append(
      h("div", { class: "kpis" },
        kpi(exact ? "Duplicate groups" : "Payment pairs", num(rows.length)),
        kpi(exact ? "Value at risk" : "Value of the second payment", gbp(total),
          exact ? "Amount × (vouchers − 1)" : null)),
      h("div", { class: "grid2" }, side, card(h("h3", {}, "How to read this"), h("p", { class: "muted" },
        exact ? "The same supplier was paid the same amount on the same date on more than one " +
          "voucher. Care placements paid per client at a standard tariff produce many legitimate " +
          "matches; tick the filter to hide them." :
          "The same supplier received the same amount twice, 1 to 7 days apart, on different " +
          "vouchers. Agency staffing (e.g. weekly timesheets) explains many pairs."))),
      card(tableBox));
    directorateChart(side, rows, valueOf, exact ? "Value at risk by directorate" :
      "Pair value by directorate");
    const cols = exact ? [
      { key: "supplier", label: "Supplier" }, { key: "date", label: "Date", nowrap: true },
      { key: "amount", label: "Amount", num: true, fmt: gbp2 },
      { key: "vouchers", label: "Vouchers", num: true },
      { key: "value_at_risk", label: "Value at risk", num: true, fmt: gbp2 },
      { key: "purpose", label: "Purpose" }, { key: "directorate", label: "Directorate" },
    ] : [
      { key: "supplier", label: "Supplier" }, { key: "amount", label: "Amount", num: true, fmt: gbp2 },
      { key: "date_a", label: "First paid", nowrap: true }, { key: "date_b", label: "Second paid", nowrap: true },
      { key: "days_apart", label: "Days apart", num: true },
      { key: "purpose", label: "Purpose" }, { key: "directorate", label: "Directorate" },
    ];
    Table.render(tableBox, cols, rows, {
      noun: exact ? "groups" : "pairs", csvName: `${view}_duplicates.csv`,
      sort: { key: exact ? "value_at_risk" : "amount", dir: -1 },
      onRowClick: (r) => openLines(r.supplier, exact ?
        `Exact duplicate on ${r.date}: ${r.vouchers} vouchers of ${gbp2(r.amount)}.` :
        `Paid ${gbp2(r.amount)} on ${r.date_a} and ${r.date_b}.`, r.lines),
    });
  }

  function splits(root) {
    const thresholds = state.data.meta.thresholds;
    const pick = state.splitThreshold;
    const rows = applyFilters(state.data.splits, (r) => r.combined)
      .filter((r) => !pick || r.threshold === pick);
    const side = h("div", { class: "card" });
    const tableBox = h("div");
    root.replaceChildren(
      seg([[0, "All thresholds"], ...thresholds.map((t) => [t, `£${num(t)}`])], pick,
        (v) => { state.splitThreshold = v; render(); }),
      h("div", { class: "kpis" }, kpi("Clusters", num(rows.length)),
        kpi("Combined value", gbp(rows.reduce((s, r) => s + r.combined, 0)))),
      h("div", { class: "grid2" }, side, card(h("h3", {}, "How to read this"),
        h("p", { class: "muted" }, "Two or more payments to one supplier within 7 days, each " +
          "between 50% and 100% of an approval threshold, that together exceed it. That is the " +
          "pattern of an order split to stay under an approval limit."),
        h("p", { class: "note" }, state.data.meta.thresholds_note))),
      card(tableBox));
    directorateChart(side, rows, (r) => r.combined, "Combined value by directorate");
    Table.render(tableBox, [
      { key: "supplier", label: "Supplier" },
      { key: "threshold", label: "Threshold", num: true, fmt: gbp },
      { key: "first_date", label: "First", nowrap: true }, { key: "last_date", label: "Last", nowrap: true },
      { key: "n_payments", label: "Payments", num: true },
      { key: "combined", label: "Combined", num: true, fmt: gbp2 },
      { key: "max_single", label: "Largest", num: true, fmt: gbp2 },
      { key: "purpose", label: "Purpose" },
    ], rows, { noun: "clusters", csvName: "split_payments.csv", sort: { key: "combined", dir: -1 },
      onRowClick: (r) => openLines(r.supplier, `${r.n_payments} payments under the ` +
        `£${num(r.threshold)} threshold, ${r.first_date} to ${r.last_date}.`, r.lines) });
  }

  function thresholds(root) {
    const t = state.histThreshold;
    const hist = state.data.histograms.find((x) => x.threshold === t);
    const clus = state.data.clustering;
    const chart = h("div", { class: "chart" });
    const tableBox = h("div");
    root.replaceChildren(
      seg(state.data.meta.thresholds.map((x) => [x, `£${num(x)}`]), t,
        (v) => { state.histThreshold = v; render(); }),
      card(h("h2", {}, `Payment amounts around £${num(t)}`),
        h("p", { class: "note" }, "Each bar is a 1% band of the threshold. Orange bars are the 10% " +
          "band just below it, where split or engineered amounts would pile up."), chart),
      card(h("h3", {}, "Below-to-above ratio, all thresholds"),
        h("p", { class: "note" }, "Expected ratio assumes amounts are spread like 1/x " +
          "(Benford-like), which gives slightly more payments below a round number than above. " +
          state.data.meta.thresholds_note), tableBox));
    const n = hist.counts.length;
    const mid = n / 2;
    const below = mid - n / 4;
    Charts.bars(chart, {
      labels: hist.edges.slice(0, n).map((e) => gbp(e)), values: hist.counts,
      color: (i) => (i >= below && i < mid ? "--series-2" : "--series-1"),
      yFmt: (v) => num(Math.round(v)), xEvery: 5, marker: { index: mid, label: `£${num(t)}` },
      ariaLabel: `Histogram of payments around £${num(t)}`,
      legendItems: [{ name: "10% band below threshold", color: "--series-2" },
        { name: "Other bands", color: "--series-1" }],
      tipTitle: (i) => `${gbp(hist.edges[i])} to ${gbp(hist.edges[i + 1])}`,
      tipRows: (i) => [["Payments", num(hist.counts[i])]],
    });
    Table.render(tableBox, [
      { key: "threshold", label: "Threshold", num: true, fmt: gbp },
      { key: "just_below", label: "Just below (10%)", num: true, fmt: num },
      { key: "just_above", label: "Just above (10%)", num: true, fmt: num },
      { key: "ratio_below_to_above", label: "Ratio", num: true, fmt: (v) => `${v.toFixed(2)}x` },
      { key: "expected_ratio", label: "Expected", num: true, fmt: (v) => `${v.toFixed(2)}x` },
      { key: "flag", label: "Signal", fmt: (_, r) => r.ratio_below_to_above > r.expected_ratio * 1.1 ?
        "Above expected" : "In line or below" },
    ], clus, { noun: "thresholds" });
  }

  function benford(root) {
    const key = `${state.benfordSet}_${state.benfordDigits}d`;
    const rows = state.data.benford[key];
    const stats = state.data.summary.benford[key];
    const chart = h("div", { class: "chart" });
    const tableBox = h("div");
    const ok = /acceptable|close/i.test(stats.conformity);
    root.replaceChildren(
      seg([["all", "All payments"], ["ex_tariffs", "Standard tariffs removed"]], state.benfordSet,
        (v) => { state.benfordSet = v; render(); }),
      seg([[1, "First digit"], [2, "First two digits"]], state.benfordDigits,
        (v) => { state.benfordDigits = v; render(); }),
      h("div", { class: "kpis" }, kpi("Payments tested", num(stats.n), "Amounts ≥ £10"),
        kpi("Mean absolute deviation", stats.mad.toFixed(4)),
        kpi("Nigrini conformity", h("span", { class: `badge ${ok ? "ok" : "flag"}` }, stats.conformity)),
        kpi("Chi-square", num(Math.round(stats.chi2)), "Large n makes this always significant")),
      card(h("h2", {}, "Observed vs Benford expected"), chart,
        h("p", { class: "note" }, `${num(state.data.summary.benford.tariff_lines_removed)} lines ` +
          "at amounts paid 100+ times (standard care tariffs such as £1,512.00) explain most of the " +
          "excess. With them removed, the ledger conforms.")),
      card(tableBox));
    Charts.bars(chart, {
      labels: rows.map((r) => String(r[0])), values: rows.map((r) => r[2]),
      overlay: { name: "Benford expected", values: rows.map((r) => r[3]) },
      yFmt: (v) => pct(v, 0), xEvery: state.benfordDigits === 1 ? 1 : 10,
      ariaLabel: "Benford observed vs expected",
      legendItems: [{ name: "Observed share", color: "--series-1" },
        { name: "Benford expected", color: "--text-primary", line: true }],
      tipTitle: (i) => `Leading digits ${rows[i][0]}`,
      tipRows: (i) => [["Observed", pct(rows[i][2], 2)], ["Expected", pct(rows[i][3], 2)],
        ["Count", num(rows[i][1])], ["z", rows[i][4].toFixed(1)]],
    });
    Table.render(tableBox, [
      { key: "d", label: "Digits", num: true }, { key: "n", label: "Count", num: true, fmt: num },
      { key: "o", label: "Observed", num: true, fmt: (v) => pct(v, 2) },
      { key: "e", label: "Expected", num: true, fmt: (v) => pct(v, 2) },
      { key: "z", label: "z-statistic", num: true, fmt: (v) => v.toFixed(2) },
      { key: "sig", label: "Significant (|z| > 1.96)", fmt: (_, r) => (Math.abs(r.z) > 1.96 ? "Yes" : "") },
    ], rows.map(([d, n, o, e, z]) => ({ d, n, o, e, z })), { noun: "digit groups" });
  }

  function lineFlags(root, rows, opts) {
    const side = h("div", { class: "card" });
    const tableBox = h("div");
    root.replaceChildren(
      h("div", { class: "kpis" }, kpi("Payment lines", num(rows.length)),
        kpi("Value", gbp(rows.reduce((s, r) => s + r.amount, 0))), ...(opts.extraKpis || [])),
      h("div", { class: "grid2" }, side, card(h("h3", {}, "How to read this"),
        h("p", { class: "muted" }, opts.explain))),
      card(tableBox));
    directorateChart(side, rows, (r) => r.amount, "Value by directorate");
    Table.render(tableBox, opts.columns, rows, { noun: "payment lines", csvName: opts.csv,
      sort: { key: "amount", dir: -1 },
      onRowClick: (r) => openLines(r.supplier, opts.drill(r), r.lines) });
  }

  function calendar(root) {
    const rows = applyFilters(state.data.calendar, (r) => r.amount);
    const dates = sumBy(rows, (r) => r.date, () => 1);
    lineFlags(root, rows, {
      csv: "weekend_holiday_payments.csv",
      extraKpis: [kpi("Distinct dates", num(dates.length), dates.map((d) => d[0]).join(", "))],
      explain: "Payments dated on a Saturday, Sunday or English bank holiday. All of them fall " +
        "on Sunday 26 April 2026 across many suppliers and directorates, which points to a " +
        "scheduled payment run rather than individual out-of-hours payments. Confirm the run " +
        "was authorised.",
      drill: (r) => `Paid on ${r.date} (${r.reason}).`,
      columns: [
        { key: "date", label: "Date", nowrap: true }, { key: "reason", label: "Day" },
        { key: "supplier", label: "Supplier" }, { key: "amount", label: "Amount", num: true, fmt: gbp2 },
        { key: "purpose", label: "Purpose" }, { key: "directorate", label: "Directorate" },
        { key: "txn", label: "Voucher", nowrap: true },
      ],
    });
  }

  function round(root) {
    const rows = applyFilters(state.data.round, (r) => r.amount);
    lineFlags(root, rows, {
      csv: "round_amounts.csv",
      explain: "Payments of £1,000 or more that are exact multiples of £1,000. Round sums can " +
        "indicate estimates, advances or grants rather than invoiced amounts; check for supporting " +
        "invoices.",
      drill: (r) => `Round amount paid on ${r.date}.`,
      columns: [
        { key: "date", label: "Date", nowrap: true }, { key: "supplier", label: "Supplier" },
        { key: "amount", label: "Amount", num: true, fmt: gbp2 },
        { key: "purpose", label: "Purpose" }, { key: "directorate", label: "Directorate" },
        { key: "txn", label: "Voucher", nowrap: true },
      ],
    });
  }

  function concentration(root) {
    const c = state.data.concentration;
    const o = state.data.summary.other;
    const chart = h("div", { class: "chart" });
    const topBox = h("div");
    const dirBox = h("div");
    root.replaceChildren(
      h("div", { class: "kpis" }, kpi("Named suppliers paid", num(o.suppliers)),
        kpi("HHI", o.hhi.toFixed(4), "Below 0.15 is unconcentrated"),
        kpi("Top 10 share", pct(o.top10_share)), kpi("Largest supplier", c.top[0].supplier,
          `${pct(c.top[0].share)} of named spend`)),
      card(h("h2", {}, "Cumulative share of spend by supplier rank"), chart,
        h("p", { class: "note" }, "Named suppliers only; redacted lines excluded. Log scale.")),
      h("div", { class: "grid2" }, card(h("h3", {}, "Top 50 suppliers"), topBox),
        card(h("h3", {}, "Largest supplier in each directorate"), dirBox)));
    Charts.line(chart, {
      points: c.pareto, logX: true, xTicks: [1, 10, 100, 1000],
      xFmt: (v) => num(v), yFmt: (v) => pct(v, 0), xTitle: "Supplier rank (log scale)",
      ariaLabel: "Supplier concentration curve",
      tipTitle: (p) => `Top ${num(p[0])} suppliers`, tipRows: (p) => [["Share of spend", pct(p[1])]],
    });
    Table.render(topBox, [
      { key: "rank", label: "#", num: true }, { key: "supplier", label: "Supplier" },
      { key: "spend", label: "Spend", num: true, fmt: gbp },
      { key: "share", label: "Share", num: true, fmt: (v) => pct(v, 2) },
      { key: "cum_share", label: "Cumulative", num: true, fmt: (v) => pct(v) },
    ], c.top.map((r, i) => ({ ...r, rank: i + 1 })), { noun: "suppliers", csvName: "top_suppliers.csv" });
    Table.render(dirBox, [
      { key: "directorate", label: "Directorate" }, { key: "supplier", label: "Supplier" },
      { key: "amount", label: "Spend", num: true, fmt: gbp },
      { key: "share", label: "Share of directorate", num: true, fmt: (v) => pct(v) },
    ], c.by_directorate, { noun: "directorates", sort: { key: "share", dir: -1 } });
  }

  const RENDERERS = { overview, duplicates, splits, thresholds, benford, calendar, round, concentration, about };

  // ------------------------------------------------------------ navigation and filters
  function render() {
    for (const [name] of Object.entries(RENDERERS)) {
      document.getElementById(`tab-${name}`).hidden = name !== state.tab;
    }
    document.querySelectorAll(".tabs button").forEach((b) =>
      b.setAttribute("aria-selected", String(b.dataset.tab === state.tab)));
    document.getElementById("filters").hidden = !FILTERED_TABS.has(state.tab);
    RENDERERS[state.tab](document.getElementById(`tab-${state.tab}`));
  }

  function go(tab) {
    state.tab = RENDERERS[tab] ? tab : "overview";
    if (location.hash.slice(1) !== state.tab) history.pushState(null, "", `#${state.tab}`);
    closeDrawer();
    render();
    window.scrollTo(0, 0);
  }

  function setFilter(key, value, rerender = true) {
    state.filters[key] = value;
    const ids = { dir: "f-dir", sup: "f-sup", min: "f-min" };
    if (ids[key]) document.getElementById(ids[key]).value = value;
    if (key === "excludeCare") document.getElementById("f-care").checked = value;
    if (rerender) render();
  }

  function resetFilters() {
    state.filters = { dir: "", sup: "", min: 0, excludeCare: true };
    document.getElementById("f-dir").value = "";
    document.getElementById("f-sup").value = "";
    document.getElementById("f-min").value = 0;
    document.getElementById("f-care").checked = true;
  }

  function wireControls() {
    document.querySelectorAll(".tabs button").forEach((b) =>
      b.addEventListener("click", () => go(b.dataset.tab)));
    const dir = document.getElementById("f-dir");
    const dirs = [...new Set(state.data.lines.map((l) => l[5]))].sort();
    for (const d of dirs) dir.append(h("option", { value: d }, d));
    dir.addEventListener("change", () => setFilter("dir", dir.value));
    let timer;
    document.getElementById("f-sup").addEventListener("input", (e) => {
      clearTimeout(timer);
      timer = setTimeout(() => setFilter("sup", e.target.value), 200);
    });
    document.getElementById("f-min").addEventListener("change", (e) =>
      setFilter("min", Math.max(0, Number(e.target.value) || 0)));
    document.getElementById("f-care").addEventListener("change", (e) =>
      setFilter("excludeCare", e.target.checked));
    document.getElementById("f-reset").addEventListener("click", () => { resetFilters(); render(); });
    document.getElementById("drawer-close").addEventListener("click", closeDrawer);
    document.getElementById("scrim").addEventListener("click", closeDrawer);
    let lastWidth = window.innerWidth;
    let resizeTimer;
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        if (Math.abs(window.innerWidth - lastWidth) < 40) return;
        lastWidth = window.innerWidth;
        render();
      }, 200);
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  }

  function showError(message) {
    const status = document.getElementById("status");
    status.className = "status error";
    status.replaceChildren(h("p", {}, "The dashboard data could not be loaded."),
      h("p", { class: "note" }, message),
      h("button", { class: "ghost", onclick: () => location.reload() }, "Retry"));
    document.getElementById("source-line").textContent = "Data unavailable";
  }

  async function init() {
    document.getElementById("filters").hidden = true;
    try {
      const res = await fetch("data/dashboard.json");
      if (!res.ok) throw new Error(`Server returned HTTP ${res.status} for data/dashboard.json.`);
      state.data = await res.json();
    } catch (err) {
      showError(err instanceof Error ? err.message : String(err));
      return;
    }
    for (const k of ["exact", "near", "splits", "calendar", "round"]) annotate(state.data[k]);
    const p = state.data.summary.profile;
    document.getElementById("source-line").textContent = `${state.data.meta.source}. ` +
      `${num(p.lines)} payment lines.`;
    document.getElementById("licence").textContent = state.data.meta.licence;
    document.getElementById("status").hidden = true;
    wireControls();
    window.addEventListener("hashchange", () => {
      const tab = location.hash.slice(1);
      if (tab && tab !== state.tab) go(tab);
    });
    go(location.hash.slice(1) || "overview");
  }

  return { init, state, applyFilters };
})();

App.init();
