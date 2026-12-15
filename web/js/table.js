/* Sortable, paginated table with CSV export. Cells are written as text, never HTML. */
"use strict";

const Table = (() => {
  const PAGE = 25;

  function csvCell(v) {
    const s = v == null ? "" : String(v);
    // Neutralise spreadsheet formula injection and quote when needed.
    const safe = /^[=+\-@]/.test(s) && Number.isNaN(Number(s)) ? `'${s}` : s;
    return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  }

  function download(name, columns, rows) {
    const lines = [columns.map((c) => csvCell(c.label)).join(",")];
    for (const r of rows) lines.push(columns.map((c) => csvCell(c.raw ? c.raw(r) : r[c.key])).join(","));
    const blob = new Blob([lines.join("\n")], { type: "text/csv" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  /**
   * columns: [{key, label, num, fmt(v,row), raw(row), sortKey(row)}]
   * opts: {caption, onRowClick(row), csvName, sort: {key, dir}}
   */
  function render(container, columns, rows, opts = {}) {
    const state = { page: 0, sort: opts.sort || null };
    container.replaceChildren();
    const bar = document.createElement("div");
    bar.className = "table-bar";
    const count = document.createElement("span");
    count.className = "muted";
    const right = document.createElement("div");
    right.className = "pager";
    bar.append(count, right);
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    const table = document.createElement("table");
    wrap.appendChild(table);
    container.append(bar, wrap);

    function sorted() {
      if (!state.sort) return rows;
      const col = columns.find((c) => c.key === state.sort.key);
      const get = col.sortKey || ((r) => r[col.key]);
      const dir = state.sort.dir;
      return [...rows].sort((a, b) => {
        const x = get(a);
        const y = get(b);
        return (x > y ? 1 : x < y ? -1 : 0) * dir;
      });
    }

    function draw() {
      const data = sorted();
      const pages = Math.max(1, Math.ceil(data.length / PAGE));
      state.page = Math.min(state.page, pages - 1);
      count.textContent = `${data.length.toLocaleString("en-GB")} ${opts.noun || "rows"}` +
        (opts.onRowClick ? " · click a row to see the payment lines" : "");
      const thead = document.createElement("thead");
      const hr = document.createElement("tr");
      for (const c of columns) {
        const th = document.createElement("th");
        th.textContent = c.label + (state.sort && state.sort.key === c.key ?
          (state.sort.dir > 0 ? " ▲" : " ▼") : "");
        if (c.num) th.className = "num";
        th.addEventListener("click", () => {
          const same = state.sort && state.sort.key === c.key;
          state.sort = { key: c.key, dir: same ? -state.sort.dir : (c.num ? -1 : 1) };
          draw();
        });
        hr.appendChild(th);
      }
      thead.appendChild(hr);
      const tbody = document.createElement("tbody");
      for (const r of data.slice(state.page * PAGE, (state.page + 1) * PAGE)) {
        const tr = document.createElement("tr");
        if (opts.onRowClick) {
          tr.className = "clickable";
          tr.tabIndex = 0;
          tr.addEventListener("click", () => opts.onRowClick(r));
          tr.addEventListener("keydown", (e) => { if (e.key === "Enter") opts.onRowClick(r); });
        }
        for (const c of columns) {
          const td = document.createElement("td");
          td.textContent = c.fmt ? c.fmt(r[c.key], r) : (r[c.key] ?? "");
          td.className = [c.num ? "num" : "", c.nowrap ? "nowrap" : ""].join(" ").trim();
          tr.appendChild(td);
        }
        tbody.appendChild(tr);
      }
      table.replaceChildren(thead, tbody);
      right.replaceChildren();
      const prev = button("‹ Prev", state.page === 0, () => { state.page--; draw(); });
      const info = document.createElement("span");
      info.textContent = `Page ${state.page + 1} of ${pages}`;
      const next = button("Next ›", state.page >= pages - 1, () => { state.page++; draw(); });
      right.append(prev, info, next);
      if (opts.csvName) {
        right.appendChild(button("Download CSV", false, () => download(opts.csvName, columns, data)));
      }
    }

    function button(label, disabled, onClick) {
      const b = document.createElement("button");
      b.className = "ghost";
      b.textContent = label;
      b.disabled = disabled;
      b.addEventListener("click", onClick);
      return b;
    }

    draw();
  }

  return { render, csvCell };
})();
