// Cost per Token Meter - single-page frontend, no build step, no external dependencies.
(function () {
  "use strict";
  const $ = s => document.querySelector(s);
  const F = Charts.fmt;
  const state = { token: localStorage.getItem("ctm_token") || "", lang: localStorage.getItem("ctm_lang") || (navigator.language.startsWith("de") ? "de" : "en"), me: null, period: "24h", from: "", to: "" };
  const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];
  const colorOf = (() => { const m = {}; return k => (m[k] = m[k] || SERIES[Object.keys(m).length % SERIES.length]); })();

  const t = k => (I18N[state.lang] && I18N[state.lang][k]) || I18N.en[k] || k;
  const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  function applyI18n() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll("[data-i18n]").forEach(e => e.textContent = t(e.dataset.i18n));
    document.querySelectorAll("button.lang").forEach(b => b.classList.toggle("on", b.dataset.lang === state.lang));
  }

  async function api(path, opts = {}) {
    const headers = Object.assign({ Authorization: "Bearer " + state.token }, opts.json ? { "Content-Type": "application/json" } : {});
    const r = await fetch(path, { method: opts.method || (opts.json || opts.body ? "POST" : "GET"), headers, body: opts.json ? JSON.stringify(opts.json) : opts.body });
    if (r.status === 401) { logout(); throw new Error("401"); }
    if (!r.ok) { let d; try { d = (await r.json()).detail; } catch { d = r.statusText; } throw new Error(typeof d === "string" ? d : JSON.stringify(d)); }
    const ct = r.headers.get("content-type") || "";
    return ct.includes("json") ? r.json() : r.blob();
  }
  async function download(path, name) {
    const b = await api(path); const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  function periodQuery() {
    const now = new Date(); now.setMinutes(0, 0, 0); const end = new Date(now.getTime() + 3600e3);
    if (state.period === "custom" && state.from && state.to) return `start=${state.from}T00:00:00Z&end=${state.to}T00:00:00Z`;
    const h = { "24h": 24, "7d": 168, "30d": 720 }[state.period] || 24;
    return `start=${new Date(end - h * 3600e3).toISOString()}&end=${end.toISOString()}`;
  }
  const hourLabel = iso => { const d = new Date(iso); return { short: d.toISOString().slice(11, 13) + "h", long: d.toISOString().slice(0, 16).replace("T", " ") + " UTC" }; };

  function table(rows, cols, opts = {}) {
    if (!rows || !rows.length) return `<p class="muted">${t("no_data")}</p>`;
    const head = cols.map(c => `<th class="${c.n ? "n" : ""}">${esc(c.label || t(c.key))}</th>`).join("");
    const body = rows.map(r => "<tr>" + cols.map(c => {
      let v = typeof c.f === "function" ? c.f(r) : r[c.key];
      if (!c.html) v = c.n && v != null && v !== "" && !isNaN(v) ? F(v, c.d ?? 2) : esc(typeof v === "object" && v !== null ? JSON.stringify(v) : v);
      return `<td class="${c.n ? "n" : ""}">${v ?? ""}</td>`;
    }).join("") + "</tr>").join("");
    return `<div class="scroll"><table${opts.id ? ` id="${opts.id}"` : ""}><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
  }
  function periodBar() {
    return `<div class="row"><label>${t("period")}<select id="per">${["24h", "7d", "30d", "custom"].map(p => `<option value="${p}" ${state.period === p ? "selected" : ""}>${t({ "24h": "last_24h", "7d": "last_7d", "30d": "last_30d", custom: "custom" }[p])}</option>`).join("")}</select></label>
      <label>${t("from")}<input type="date" id="pfrom" value="${state.from}"></label><label>${t("to")}<input type="date" id="pto" value="${state.to}"></label>
      <button id="papply">${t("apply")}</button></div>`;
  }
  function bindPeriod(reload) {
    $("#papply").onclick = () => { state.period = $("#per").value; state.from = $("#pfrom").value; state.to = $("#pto").value; if (state.from && state.to && state.period !== "custom") state.period = "custom"; reload(); };
  }
  const msg = (text, err) => `<div class="msg ${err ? "err" : ""}">${esc(text)}</div>`;

  // ------------------------------------------------------------------ pages
  const PAGES = {
    dashboard: { roles: ["operator", "finance", "auditor"], async render(m) {
      m.innerHTML = `<h1>${t("nav_dashboard")}</h1>${periodBar()}<div id="dash">${t("loading")}</div>`;
      bindPeriod(() => PAGES.dashboard.render(m));
      const d = await api("/api/v1/dashboard?" + periodQuery());
      const c = d.costs, s = c.summary;
      const gap = d.meter_gap.length ? d.meter_gap[0].gap_ratio : null;
      const pue = d.pue.length ? Number(d.pue[0].pue) : null;
      const kpi = (l, v, sub) => `<div class="kpi"><div class="l">${l}</div><div class="v">${v}</div>${sub ? `<div class="s">${sub}</div>` : ""}</div>`;
      let html = `<div class="kpis">
        ${kpi(t("kpi_full_cost"), s.full_cost_per_m_eot != null ? "$" + F(s.full_cost_per_m_eot, 2) : "–")}
        ${kpi(t("kpi_energy_share"), s.energy_share != null ? F(s.energy_share * 100, 1) + " %" : "–")}
        ${c.deployments.map(x => kpi(`${t("joule_per_eot")} · ${esc(x.deployment_id)}`, F(x.joule_per_useful_eot, 2) + " J", `${x.tier || ""} · $${F(x.full_cost_per_m_eot, 2)} / 1M EOT`)).join("")}
        ${kpi(t("kpi_waste"), d.waste_ratio != null ? F(d.waste_ratio * 100, 2) + " %" : "–")}
        ${kpi(t("kpi_facility_kwh"), F(s.facility_kwh, 1) + " kWh")}
        ${kpi(t("kpi_meter_gap"), gap != null ? F(gap * 100, 1) + " %" : "–", d.meter_gap.length ? esc(d.meter_gap[0].rack_id) : "")}
        ${kpi(t("kpi_pue"), pue ? F(pue, 2) : "–")}
        ${kpi(t("kpi_adapters"), `${d.adapters.healthy} / ${d.adapters.total}`)}
      </div>
      <div class="card"><h3>${t("chart_energy")}</h3><div id="ch1"></div></div>
      <div class="card"><h3>${t("chart_cost_stack")}</h3><div id="ch2"></div></div>
      <div class="card"><h3>${t("deployments")}</h3>${table(c.deployments, [{ key: "deployment_id", label: "Deployment" }, { key: "tier" },
        { key: "gpus_reserved", label: t("gpus"), n: 1, d: 0 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1, d: 2 },
        { key: "energy_cost", n: 1 }, { key: "fixed_cost", n: 1 }, { key: "full_cost_per_m_eot", label: t("cost_per_m"), n: 1, d: 4 },
        { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }])}</div>
      <div class="card"><h3>${t("alerts")}</h3>${table(d.alerts, [{ key: "ts", f: r => r.ts.slice(0, 16) }, { key: "severity", f: r => `<span class="${r.severity === "critical" ? "crit" : "warn"}">${r.severity}</span>`, html: 1 }, { key: "kind" }, { key: "message" }])}</div>`;
      $("#dash").innerHTML = html;
      const hours = [...new Set(d.series.map(r => r.hour))].sort();
      const deps = [...new Set(d.series.map(r => r.deployment_id))].sort();
      const idx = Object.fromEntries(hours.map((h, i) => [h, i]));
      const series = deps.map(dep => { const v = new Array(hours.length).fill(0); d.series.filter(r => r.deployment_id === dep).forEach(r => v[idx[r.hour]] = Number(r.facility_kwh)); return { name: dep, color: colorOf(dep), values: v }; });
      if (hours.length) Charts.stackedBars($("#ch1"), hours.map(hourLabel), series, "kWh"); else $("#ch1").innerHTML = `<p class="muted">${t("no_data")}</p>`;
      const items = {}; c.racks.forEach(r => Object.entries(r.items).forEach(([k, v]) => items[k] = (items[k] || 0) + v));
      const tot = Object.values(items).reduce((a, b) => a + b, 0);
      Charts.hbars($("#ch2"), Object.entries(items).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ name: k, value: v, note: tot ? F(v / tot * 100, 1) + " %" : "" })), "$");
    } },

    meters: { roles: ["operator", "finance", "auditor"], async render(m) {
      const [ad, ms] = await Promise.all([api("/api/v1/adapters"), api("/api/v1/meters")]);
      const st = r => !r.enabled ? `<span class="muted">off</span>` : r.last_error ? `<span class="crit" title="${esc(r.last_error)}">error</span>` : r.last_ok && (Date.now() - new Date(r.last_ok)) < 5 * 60e3 ? `<span class="ok">ok</span>` : `<span class="warn">stale</span>`;
      m.innerHTML = `<h1>${t("nav_meters")}</h1>
        <div class="card"><h3>${t("adapters")}</h3>${table(ad.instances, [{ key: "adapter_id", label: "ID" }, { key: "adapter_type", label: "Type" }, { key: "name" },
          { key: "interval_s", label: "s", n: 1, d: 0 }, { key: "meters", label: t("meters"), n: 1, d: 0 }, { key: "status", f: st, html: 1 }, { key: "owner", label: t("owner") },
          { key: "last_ok", label: t("last_reading"), f: r => (r.last_ok || "").slice(0, 19) }, { key: "samples_total", n: 1, d: 0 }, { key: "last_error", f: r => r.last_error || "" }])}</div>
        <div class="card"><h3>${t("meters")}</h3><div id="mchart"></div>${table(ms, [{ key: "meter_point", label: t("meter_point") }, { key: "meter_id", f: r => `<a href="#" data-meter="${esc(r.meter_id)}">${esc(r.meter_id)}</a>`, html: 1 },
          { key: "name" }, { key: "level" }, { key: "quantity" }, { key: "protocol" }, { key: "accuracy_class" }, { key: "revenue_grade", f: r => r.revenue_grade ? "✓" : "" },
          { key: "last_power_w", label: t("last_power"), n: 1, d: 0 }, { key: "last_ts", label: t("last_reading"), f: r => (r.last_ts || "").slice(11, 19) }])}</div>
        <div class="card"><h3>${t("adapter_types")}</h3>${table(ad.types, [{ key: "type" }, { key: "description" }, { key: "meter_points", f: r => r.meter_points.join(", ") }, { key: "config", f: r => Object.entries(r.config).map(([k, v]) => `<code>${esc(k)}</code>: ${esc(v)}`).join("<br>"), html: 1 }])}
        <p class="muted">M1 facility · M2a rack feed · M2 PDU / power shelf · M3 BMC · M4 GPU · M5 gateway (usage) · M6 heat meter (MT in the article)</p></div>`;
      m.querySelectorAll("[data-meter]").forEach(a => a.onclick = async e => {
        e.preventDefault(); const id = a.dataset.meter; const rows = await api(`/api/v1/meters/${encodeURIComponent(id)}/readings?` + periodQuery());
        $("#mchart").innerHTML = `<h3>${t("hourly_energy")}: ${esc(id)}</h3><div id="mline"></div>`;
        if (rows.length) Charts.line($("#mline"), rows.map(r => hourLabel(r.hour)), rows.map(r => Number(r.energy_kwh)), "kWh"); else $("#mline").innerHTML = t("no_data");
      });
    } },

    allocation: { roles: ["operator", "finance", "auditor"], async render(m) {
      m.innerHTML = `<h1>${t("nav_allocation")}</h1>${periodBar()}<div class="row"><button id="realloc">${t("run_allocation")}</button></div><div id="out"></div><div id="al">${t("loading")}</div>`;
      bindPeriod(() => PAGES.allocation.render(m));
      $("#realloc").onclick = async () => { const q = new URLSearchParams(periodQuery()); try { const r = await api("/api/v1/jobs/allocate", { json: { start: q.get("start"), end: q.get("end") } }); $("#out").innerHTML = msg(JSON.stringify(r)); PAGES.allocation.render(m); } catch (e) { $("#out").innerHTML = msg(e.message, 1); } };
      const rows = await api("/api/v1/allocation?" + periodQuery());
      $("#al").innerHTML = `<p class="muted">IT kWh = GPU kWh (M4) + node overhead (M3 − M4) + share of rack residual (M2 − M3). Facility kWh = IT kWh × PUE.</p>` + table(rows, [{ key: "ts_start", label: "Hour (UTC)", f: r => r.ts_start.slice(0, 16) }, { key: "rack_id" }, { key: "deployment_id" },
        { key: "gpu_kwh", n: 1, d: 3 }, { key: "node_overhead_kwh", n: 1, d: 3 }, { key: "residual_kwh", n: 1, d: 3 }, { key: "it_kwh", n: 1, d: 3 }, { key: "facility_kwh", n: 1, d: 3 },
        { key: "useful_eot", n: 1, d: 0 }, { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }]);
    } },

    costs: { roles: ["operator", "finance", "auditor"], async render(m) {
      m.innerHTML = `<h1>${t("nav_costs")}</h1>${periodBar()}<div id="cs">${t("loading")}</div>`;
      bindPeriod(() => PAGES.costs.render(m));
      const c = await api("/api/v1/costs?" + periodQuery());
      const stack = c.racks.flatMap(r => Object.entries(r.items).map(([k, v]) => ({ rack_id: r.rack_id, item: k, amount: v, share: v / r.total })));
      $("#cs").innerHTML = `<div class="card"><h3>${t("cost_stack")}</h3>${table(stack, [{ key: "rack_id" }, { key: "item", label: t("item") }, { key: "amount", label: t("amount"), n: 1 }, { key: "share", label: t("share"), n: 1, f: r => F(r.share * 100, 1) + " %" }])}
        ${table(c.racks, [{ key: "rack_id" }, { key: "total", label: t("total"), n: 1 }, { key: "energy_share", n: 1, f: r => F(r.energy_share * 100, 1) + " %" }, { key: "useful_eot", n: 1, d: 0 }, { key: "full_cost_per_m_eot", label: t("cost_per_m"), n: 1, d: 4 }, { key: "energy_cost_per_m_eot", n: 1, d: 4 }, { key: "avg_it_kw", n: 1 }, { key: "utilization", n: 1, f: r => r.utilization != null ? F(r.utilization * 100, 1) + " %" : "" }, { key: "peak_kw", n: 1 }])}</div>
        <div class="card"><h3>${t("deployments")}</h3>${table(c.deployments, [{ key: "deployment_id" }, { key: "tier" }, { key: "gpus_reserved", n: 1, d: 1 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1 }, { key: "energy_cost", n: 1 }, { key: "fixed_cost", n: 1 }, { key: "full_cost", n: 1 }, { key: "full_cost_per_m_eot", label: t("cost_per_m"), n: 1, d: 4 }, { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }])}</div>
        <div class="card"><h3>${t("tools")}</h3>${table(c.tools, [{ key: "app_id" }, { key: "tenant_id" }, { key: "deployment_id" }, { key: "requests", n: 1, d: 0 }, { key: "failed_requests", n: 1, d: 0 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1 }, { key: "energy_cost", n: 1 }, { key: "fixed_cost", n: 1 }, { key: "full_cost_per_m_eot", label: t("cost_per_m"), n: 1, d: 4 }, { key: "wh_per_1000_eot", n: 1, d: 3 }])}</div>
        <div class="card"><h3>${t("price_list")} (margin ${F(c.margin * 100, 0)} %)</h3>${table(c.price_list, [{ key: "deployment_id" }, { key: "token_class" }, { key: "weight", n: 1, d: 2 }, { key: "cost_per_million", n: 1, d: 4 }, { key: "price_per_million", n: 1, d: 4 }])}
        <div class="row"><label>Rate card<input id="rcid" value="standard"></label><label>${t("valid_from")}<input type="date" id="rcvf"></label><button id="rcpub">${t("publish_rate_card")}</button></div><div id="rcout"></div></div>`;
      $("#rcpub").onclick = async () => { const q = new URLSearchParams(periodQuery()); try { const r = await api("/api/v1/costs/rate-card", { json: { start: q.get("start"), end: q.get("end"), rate_card_id: $("#rcid").value, valid_from: $("#rcvf").value || undefined } }); $("#rcout").innerHTML = msg(`${t("rate_card_published")}: ${r.rate_card_id}, ${r.valid_from}, ${r.prices}`); } catch (e) { $("#rcout").innerHTML = msg(e.message, 1); } };
    } },

    usage: { roles: ["operator", "finance", "auditor", "tenant_admin", "tenant_viewer"], async render(m) {
      m.innerHTML = `<h1>${t("nav_usage")}</h1>${state.me.is_global ? "" : msg(t("tenant_view_note"))}${periodBar()}<div id="us">${t("loading")}</div>`;
      bindPeriod(() => PAGES.usage.render(m));
      const [byApp, byDay] = await Promise.all([api("/api/v1/usage?group_by=app&" + periodQuery()), api("/api/v1/usage?group_by=day&" + periodQuery())]);
      $("#us").innerHTML = `<div class="card"><h3>${t("tools")}</h3>${table(byApp.rows, [{ key: "tenant_id" }, { key: "app_id" }, { key: "deployment_id" }, { key: "requests", n: 1, d: 0 }, { key: "failed_requests", n: 1, d: 0 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1, d: 3 }, { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }, { key: "waste_ratio", n: 1, f: r => r.waste_ratio != null ? F(r.waste_ratio * 100, 2) + " %" : "" }])}
        <p class="muted">Estimated amount at rate card "standard": ${Object.entries(byApp.estimated_amount_by_deployment).map(([k, v]) => `${esc(k)} $${F(v, 2)}`).join(" · ") || "–"}</p></div>
        <div class="card"><h3>${t("day")}</h3><div id="uch"></div>${table(byDay.rows, [{ key: "period", f: r => r.period.slice(0, 10) }, { key: "requests", n: 1, d: 0 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1, d: 3 }, { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }])}</div>`;
    } },

    invoices: { roles: ["operator", "finance", "auditor", "tenant_admin", "tenant_viewer"], async render(m) {
      const fin = ["operator", "finance"].includes(state.me.role);
      const list = await api("/api/v1/invoices");
      let tenants = [];
      if (fin) tenants = await api("/api/v1/registry/tenant");
      const today = new Date().toISOString().slice(0, 10), first = today.slice(0, 8) + "01";
      m.innerHTML = `<h1>${t("nav_invoices")}</h1>
        ${fin ? `<div class="card"><h3>${t("generate_invoice")}</h3><div class="row"><label>${t("tenant")}<select id="itn">${tenants.map(x => `<option value="${esc(x.tenant_id)}">${esc(x.name)}</option>`).join("")}</select></label>
        <label>${t("period_start")}<input type="date" id="ips" value="${first}"></label><label>${t("period_end")}<input type="date" id="ipe" value="${today}"></label><button id="igen">${t("generate_invoice")}</button></div><div id="iout"></div></div>` : ""}
        <div class="card">${table(list, [{ key: "invoice_id", f: r => `<a href="#" data-inv="${esc(r.invoice_id)}">${esc(r.invoice_id)}</a>`, html: 1 }, { key: "tenant_id" }, { key: "period_start" }, { key: "period_end" }, { key: "status" }, { key: "corrects", label: t("corrects") }, { key: "total", label: t("total"), n: 1 }, { key: "currency" }])}</div><div id="idetail"></div>`;
      if (fin) $("#igen").onclick = async () => { try { const r = await api("/api/v1/invoices", { json: { tenant_id: $("#itn").value, period_start: $("#ips").value, period_end: $("#ipe").value } }); $("#iout").innerHTML = msg(`${r.invoice_id}: ${F(r.total, 2)}`); PAGES.invoices.render(m); } catch (e) { $("#iout").innerHTML = msg(e.message, 1); } };
      m.querySelectorAll("[data-inv]").forEach(a => a.onclick = async e => {
        e.preventDefault(); const id = a.dataset.inv; const inv = await api("/api/v1/invoices/" + encodeURIComponent(id));
        $("#idetail").innerHTML = `<div class="card"><h3>${esc(id)} · ${esc(inv.status)} · ${t("total")} ${F(inv.total, 2)} ${esc(inv.currency)}</h3>
          ${inv.corrects ? `<p>${t("corrects")}: ${esc(inv.corrects)}</p>` : ""}${inv.corrected_by ? `<p>${t("corrected_by")}: ${esc(inv.corrected_by)}</p>` : ""}
          ${table(inv.lines, [{ key: "line_no", n: 1, d: 0 }, { key: "line_type" }, { key: "description" }, { key: "quantity", n: 1, d: 0 }, { key: "unit_price_per_million", n: 1, d: 4 }, { key: "amount", label: t("amount"), n: 1 }, { key: "info_kwh", n: 1, d: 3 }, { key: "info_co2_kg", n: 1, d: 3 }])}
          <div class="row">${fin && inv.status === "draft" ? `<button id="ifin">${t("finalize")}</button>` : ""}${fin && inv.status === "final" && !inv.corrected_by ? `<button id="icor">${t("create_correction")}</button>` : ""}<button class="ghost" id="icsv">${t("export_csv")}</button><button class="ghost" id="itr">${t("trace")}</button></div><div id="itrace"></div></div>`;
        const act = path => async () => { try { await api(`/api/v1/invoices/${encodeURIComponent(id)}/${path}`, { method: "POST" }); PAGES.invoices.render(m); } catch (e) { $("#itrace").innerHTML = msg(e.message, 1); } };
        if ($("#ifin")) $("#ifin").onclick = act("finalize");
        if ($("#icor")) $("#icor").onclick = act("correction");
        $("#icsv").onclick = () => download(`/api/v1/invoices/${encodeURIComponent(id)}/export.csv`, id + ".csv");
        const trace = async live => { const tr = await api(`/api/v1/invoices/${encodeURIComponent(id)}/trace${live ? "?live=true" : ""}`); const ev = tr.evidence;
          $("#itrace").innerHTML = msg(`${t("evidence_" + ev.state)}${ev.reason ? " " + ev.reason : ""}${ev.digest ? " SHA-256 " + ev.digest.slice(0, 16) + "…" : ""}`, ev.state === "damaged")
          + (inv.status === "final" ? `<button class="ghost" id="ilive">${t(live ? "show_frozen" : "show_live")}</button>` : "") + `<p class="muted">${tr.usage_rows.length} usage rows · ${tr.energy_hours.length} energy hours · ${tr.meter_readings.length} meter/quality groups</p>`
          + table(tr.meter_readings, [{ key: "meter_point", label: t("meter_point") }, { key: "meter_id" }, { key: "level" }, { key: "quality" }, { key: "intervals", n: 1, d: 0 }, { key: "energy_kwh", label: "kWh", n: 1, d: 3 }])
          + `<pre>${esc(JSON.stringify(tr.energy_hours.slice(0, 24), null, 1))}</pre>`;
          if ($("#ilive")) $("#ilive").onclick = () => trace(!live); };
        $("#itr").onclick = () => trace(false);
      });
    } },

    catalog: { roles: ["operator", "finance", "auditor", "tenant_admin", "tenant_viewer"], async render(m) {
      const c = await api("/api/v1/catalog");
      const op = state.me.role === "operator";
      const tierName = Object.fromEntries(c.tiers.map(x => [x, t("tier_" + x)]));
      m.innerHTML = `<h1>${t("nav_catalog")}</h1>
        <div class="tiers">${c.tiers.map(tr => `<div class="card tier"><h3>${tr} · ${tierName[tr]}</h3>${c.deployments.filter(d => d.tier === tr).map(d => `<div><a href="#" data-dep="${esc(d.deployment_id)}">${esc(d.deployment_id)}</a> <span class="pill">${esc(d.kind || "")}</span><br><small class="muted">${esc(d.model_name)}${d.gpus ? ` · ${d.gpus} GPUs` : ""}</small></div>`).join("") || `<span class="muted">–</span>`}</div>`).join("")}</div>
        <div id="depedit"></div>
        ${op ? `<div class="card"><h3>${t("add_deployment")}</h3><div class="row"><label>deployment_id<input id="nd_id"></label><label>model_name<input id="nd_name"></label>
          <label>${t("tier")}<select id="nd_tier">${c.tiers.map(x => `<option>${x}</option>`).join("")}</select></label><label>${t("kind")}<select id="nd_kind">${c.kinds.map(x => `<option>${x}</option>`).join("")}</select></label><button id="nd_add">${t("save")}</button></div><div id="ndout"></div></div>` : ""}
        <div class="card"><h3>${t("characteristics")}</h3>${table(c.characteristics, [{ key: "key" }, { key: "entity" }, { key: state.lang === "de" ? "label_de" : "label_en", label: "Label" }, { key: "datatype" }, { key: "unit" }, { key: "enum_values", f: r => (r.enum_values || []).join(", ") }, { key: "applies_to_kinds", f: r => (r.applies_to_kinds || ["all"]).join(", ") }, { key: "required", f: r => r.required ? "✓" : "" }])}
        ${op ? `<h3>${t("add_characteristic")}</h3><div class="row"><label>key<input id="cd_key" placeholder="e.g. carbon_intensity"></label><label>entity<select id="cd_ent"><option>deployment</option><option>app</option><option>meter</option><option>node</option><option>gpu</option></select></label>
          <label>label (EN)<input id="cd_en"></label><label>label (DE)<input id="cd_de"></label><label>datatype<select id="cd_dt"><option>number</option><option>integer</option><option>text</option><option>boolean</option><option>enum</option></select></label>
          <label>unit<input id="cd_unit" size="6"></label><label>enum values (comma)<input id="cd_enum"></label><label>kinds (comma, empty = all)<input id="cd_kinds"></label><button id="cd_add">${t("save")}</button></div><div id="cdout"></div>` : ""}</div>`;
      const defs = c.characteristics.filter(d => d.entity === "deployment");
      m.querySelectorAll("[data-dep]").forEach(a => a.onclick = e => {
        e.preventDefault(); const d = c.deployments.find(x => x.deployment_id === a.dataset.dep); const at = d.attributes || {};
        const fields = defs.filter(x => !x.applies_to_kinds || x.applies_to_kinds.includes(d.kind)).map(x => {
          const v = at[x.key]; const lab = (state.lang === "de" && x.label_de) || x.label_en;
          const inp = x.datatype === "enum" ? `<select data-k="${x.key}" data-t="enum"><option></option>${x.enum_values.map(o => `<option ${v === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</select>`
            : x.datatype === "boolean" ? `<select data-k="${x.key}" data-t="boolean"><option></option><option value="true" ${v === true ? "selected" : ""}>true</option><option value="false" ${v === false ? "selected" : ""}>false</option></select>`
            : `<input data-k="${x.key}" data-t="${x.datatype}" value="${esc(v ?? "")}">`;
          return `<label>${esc(lab)}${x.unit ? ` (${esc(x.unit)})` : ""}${inp}</label>`; }).join("");
        $("#depedit").innerHTML = `<div class="card"><h3>${esc(d.deployment_id)} · ${esc(d.model_name)} · ${esc(d.tier || "")} · ${esc(d.kind || "")}</h3><p class="muted">${esc(d.description || "")}</p><div class="row">${fields}</div>${op ? `<button id="dep_save">${t("save")}</button>` : ""}<div id="depout"></div></div>`;
        if (op) $("#dep_save").onclick = async () => {
          const attrs = Object.assign({}, at);
          $("#depedit").querySelectorAll("[data-k]").forEach(i => { const k = i.dataset.k, tp = i.dataset.t, v = i.value; if (v === "") delete attrs[k]; else attrs[k] = tp === "number" ? Number(v) : tp === "integer" ? parseInt(v, 10) : tp === "boolean" ? v === "true" : v; });
          try { await api("/api/v1/registry/deployment", { json: { deployment_id: d.deployment_id, kind: d.kind, attributes: attrs } }); $("#depout").innerHTML = msg("✓"); } catch (err) { $("#depout").innerHTML = msg(err.message, 1); }
        };
      });
      if (op) {
        $("#nd_add").onclick = async () => { try { await api("/api/v1/registry/deployment", { json: { deployment_id: $("#nd_id").value, model_name: $("#nd_name").value || $("#nd_id").value, tier: $("#nd_tier").value, kind: $("#nd_kind").value, valid_from: new Date().toISOString() } }); PAGES.catalog.render(m); } catch (e) { $("#ndout").innerHTML = msg(e.message, 1); } };
        $("#cd_add").onclick = async () => { const list = s => s.split(",").map(x => x.trim()).filter(Boolean); try { await api("/api/v1/registry/characteristic_def", { json: { key: $("#cd_key").value, entity: $("#cd_ent").value, label_en: $("#cd_en").value || $("#cd_key").value, label_de: $("#cd_de").value || null, datatype: $("#cd_dt").value, unit: $("#cd_unit").value || null, enum_values: list($("#cd_enum").value).length ? list($("#cd_enum").value) : null, applies_to_kinds: list($("#cd_kinds").value).length ? list($("#cd_kinds").value) : null } }); PAGES.catalog.render(m); } catch (e) { $("#cdout").innerHTML = msg(e.message, 1); } };
      }
    } },

    router: { roles: ["operator", "finance", "auditor", "tenant_admin", "tenant_viewer"], async render(m) {
      const [ri, mix] = await Promise.all([api("/api/v1/router/input?hours=24"), api("/api/v1/router/mix?" + periodQuery())]);
      m.innerHTML = `<h1>${t("nav_router")}</h1><p class="muted">Take the cheapest tier that meets the quality target; climb only when the cheaper tier can't (article, Table 13). The gateway reads <code>GET /api/v1/router/input</code>.</p>
        <div class="card"><h3>${t("router_input")}</h3>${table(ri.deployments, [{ key: "tier" }, { key: "deployment_id" }, { key: "kind" }, { key: "joule_per_useful_eot", label: t("joule_per_eot"), n: 1, d: 3 }, { key: "full_cost_per_m_eot", label: t("cost_per_m"), n: 1, d: 4 }, { key: "energy_cost_per_m_eot", n: 1, d: 4 }, { key: "energy_per_call_j_documented", label: "J/call (doc.)", n: 1, d: 4 }, { key: "quality_score", n: 1, d: 2 }, { key: "deterministic", f: r => r.deterministic == null ? "" : r.deterministic ? "✓" : "–" }, { key: "explainability" }, { key: "measured", f: r => r.measured ? "✓" : "" }])}</div>
        <div class="card"><h3>${t("policies")}</h3>${table(mix.policies, [{ key: "policy_id" }, { key: "app_id" }, { key: "task_type" }, { key: "quality_metric" }, { key: "quality_target", n: 1 }, { key: "allowed_tiers", f: r => (r.allowed_tiers || []).join(", ") }, { key: "deterministic_required", f: r => r.deterministic_required ? "✓" : "" }, { key: "max_latency_ms", n: 1, d: 0 }, { key: "can_defer", f: r => r.can_defer ? `✓ ${r.max_defer_hours} h` : "" }])}</div>
        <div class="card"><h3>${t("route_mix")}</h3>${table(mix.mix, [{ key: "app_id" }, { key: "route_tier" }, { key: "deployment_id" }, { key: "requests", n: 1, d: 0 }, { key: "useful_eot", n: 1, d: 0 }, { key: "facility_kwh", n: 1, d: 3 }])}</div>`;
    } },

    tenants: { roles: ["operator", "finance", "auditor", "tenant_admin", "tenant_viewer"], async render(m) {
      const op = state.me.role === "operator";
      const [tn, apps, keys, con] = await Promise.all(["tenant", "app", "api_key", "tenant_contract"].map(x => api("/api/v1/registry/" + x)));
      const pr = op ? await api("/api/v1/principals") : [];
      m.innerHTML = `<h1>${t("nav_tenants")}</h1>${state.me.is_global ? "" : msg(t("tenant_view_note"))}
        <div class="card"><h3>${t("tenants")}</h3>${table(tn, [{ key: "tenant_id" }, { key: "name" }, { key: "cost_center" }, { key: "billing_mode" }, { key: "currency" }])}</div>
        <div class="card"><h3>${t("apps")}</h3>${table(apps, [{ key: "app_id" }, { key: "tenant_id" }, { key: "name" }, { key: "owner" }, { key: "attributes" }])}</div>
        <div class="card"><h3>${t("api_keys")}</h3>${table(keys, [{ key: "api_key_id" }, { key: "app_id" }, { key: "created", f: r => (r.created || "").slice(0, 10) }, { key: "revoked", f: r => (r.revoked || "").slice(0, 10) }])}</div>
        <div class="card"><h3>${t("contracts")}</h3>${table(con, [{ key: "tenant_id" }, { key: "valid_from" }, { key: "tariff" }, { key: "reserved_gpus", n: 1, d: 1 }, { key: "capacity_fee_per_gpu_month", n: 1 }, { key: "base_energy_price_per_kwh", n: 1, d: 4 }, { key: "rate_card_id" }])}</div>
        ${op ? `<div class="card"><h3>${t("principals")}</h3>${table(pr, [{ key: "principal_id" }, { key: "name" }, { key: "role" }, { key: "tenant_id" }, { key: "disabled", f: r => r.disabled ? "✓" : "" }])}
          <h3>${t("create_account")}</h3><div class="row"><label>principal_id<input id="np_id"></label><label>role<select id="np_role">${["operator", "finance", "auditor", "tenant_admin", "tenant_viewer", "ingest"].map(r => `<option>${r}</option>`).join("")}</select></label>
          <label>${t("tenant")}<select id="np_t"><option value=""></option>${tn.map(x => `<option value="${esc(x.tenant_id)}">${esc(x.name)}</option>`).join("")}</select></label><button id="np_add">${t("create_account")}</button></div><div id="npout"></div></div>` : ""}`;
      if (op) $("#np_add").onclick = async () => { try { const r = await api("/api/v1/principals", { json: { principal_id: $("#np_id").value, role: $("#np_role").value, tenant_id: $("#np_t").value || null } }); $("#npout").innerHTML = `<div class="msg">${t("token_once")}: <code>${esc(r.token)}</code></div>`; } catch (e) { $("#npout").innerHTML = msg(e.message, 1); } };
    } },

    parameters: { roles: ["operator", "finance", "auditor"], async render(m) {
      const p = await api("/api/v1/parameters");
      const cat = Object.fromEntries(p.catalog.map(c => [c.key, c]));
      const fin = ["operator", "finance"].includes(state.me.role);
      m.innerHTML = `<h1>${t("nav_parameters")}</h1><p class="muted">Values are versioned with a valid-from date and never overwritten. The engine uses the most specific scope (rack, site, global) valid at each hour.</p>
        <div class="card"><h3>${t("current_values")}</h3>${table(p.current, [{ key: "key" }, { key: "label", f: r => cat[r.key] ? (state.lang === "de" ? cat[r.key].label_de : cat[r.key].label_en) : "" }, { key: "scope", label: t("scope") }, { key: "value", label: t("value"), n: 1, d: 4 }, { key: "unit" }, { key: "valid_from", label: t("valid_from"), f: r => r.valid_from.slice(0, 16) }, { key: "note" }])}</div>
        ${fin ? `<div class="card"><h3>${t("add_version")}</h3><div class="row"><label>key<select id="pk">${p.catalog.map(c => `<option>${c.key}</option>`).join("")}</select></label><label>${t("scope")}<input id="psc" value="global"></label><label>${t("value")}<input id="pv" type="number" step="any"></label><label>${t("valid_from")}<input id="pvf" type="datetime-local"></label><label>note<input id="pn"></label><button id="padd">${t("save")}</button></div><div id="pout"></div></div>` : ""}
        <div class="card"><h3>${t("history")}</h3>${table(p.history, [{ key: "key" }, { key: "scope" }, { key: "valid_from", f: r => r.valid_from.slice(0, 16) }, { key: "value", n: 1, d: 4 }, { key: "created_by" }, { key: "created_at", f: r => r.created_at.slice(0, 16) }, { key: "note" }])}</div>`;
      if (fin) $("#padd").onclick = async () => { try { await api("/api/v1/parameters", { json: { key: $("#pk").value, scope: $("#psc").value, value: Number($("#pv").value), valid_from: $("#pvf").value ? new Date($("#pvf").value).toISOString() : undefined, note: $("#pn").value } }); PAGES.parameters.render(m); } catch (e) { $("#pout").innerHTML = msg(e.message, 1); } };
    } },

    workbook: { roles: ["operator", "finance", "auditor"], async render(m) {
      const racks = await api("/api/v1/registry/rack");
      const fin = ["operator", "finance"].includes(state.me.role);
      const y = new Date(Date.now() - 864e5).toISOString().slice(0, 10);
      m.innerHTML = `<h1>${t("nav_workbook")}</h1>
        ${fin ? `<div class="card"><h3>${t("import_wb")}</h3><p class="muted">Reads the blue input cells of Parameters, Rack_Energy and Token_Usage (workbook v1.0 to v1.5 layout) and computes the allocation for that day.</p>
          <div class="row"><label>${t("file")}<input type="file" id="wf" accept=".xlsx"></label><label>${t("day")}<input type="date" id="wd" value="2026-12-01"></label><label>${t("rack")}<input id="wr" value="WORKBOOK-R1"></label><label>Deployment A<input id="wa" value="wb-A"></label><label>Deployment B<input id="wb" value="wb-B"></label><button id="wimp">${t("import")}</button></div><div id="wout"></div></div>` : ""}
        <div class="card"><h3>${t("export_wb")}</h3><p class="muted">Writes the app's data into a copy of the workbook. Excel or LibreOffice recalculates every sheet, so the formulas audit the app cell by cell.</p>
          <div class="row"><label>${t("day")}<input type="date" id="ed" value="${y}"></label><label>${t("rack")}<select id="er">${racks.map(r => `<option>${esc(r.rack_id)}</option>`).join("")}</select></label><button id="eexp">${t("download")}</button></div><div id="eout"></div></div>
        <div class="card"><h3>${t("export_flat")}</h3>${periodBar()}<button id="fexp">${t("download")}</button><div id="fout"></div></div>`;
      bindPeriod(() => {});
      if (fin) $("#wimp").onclick = async () => { const f = $("#wf").files[0]; if (!f) return; const fd = new FormData(); fd.append("file", f); fd.append("day", $("#wd").value); fd.append("rack_id", $("#wr").value); fd.append("dep_a", $("#wa").value); fd.append("dep_b", $("#wb").value);
        try { const r = await api("/api/v1/workbook/import", { body: fd }); $("#wout").innerHTML = msg(JSON.stringify(r)); } catch (e) { $("#wout").innerHTML = msg(e.message, 1); } };
      $("#eexp").onclick = async () => { try { await download(`/api/v1/workbook/export?day=${$("#ed").value}&rack_id=${encodeURIComponent($("#er").value)}`, `Cost_per_Token_${$("#er").value}_${$("#ed").value}.xlsx`); } catch (e) { $("#eout").innerHTML = msg(e.message, 1); } };
      $("#fexp").onclick = async () => { try { await download("/api/v1/export/flat?" + periodQuery(), "Cost_per_Token_export.xlsx"); } catch (e) { $("#fout").innerHTML = msg(e.message, 1); } };
    } },

    audit: { roles: ["operator", "finance", "auditor"], async render(m) {
      const [log, jobs, sources] = await Promise.all([api("/api/v1/audit?limit=200"), api("/api/v1/jobs?limit=50"), api("/api/v1/usage/sources")]);
      const operator = state.me.role === "operator";
      m.innerHTML = `<h1>${t("nav_audit")}</h1><div class="card"><h3>${t("usage_sources")}</h3><p class="muted">${t("usage_sources_hint")}</p>
        ${table(sources, [{ key: "tenant_id", label: t("tenant") }, { key: "source", label: t("source") }, { key: "accounts", label: t("source_accounts"), f: r => r.accounts.join(", ") || "–" }, { key: "status", f: r => r.confirmed_at ? "✓ " + r.confirmed_at.slice(0, 10) + " · " + r.confirmed_by : "⏸ " + t("source_waiting") }, { key: "reason", label: t("source_reason"), f: r => r.reason || "" }])}
        ${operator && sources.length ? `<div class="row"><select id="us-source">${sources.map((r, i) => `<option value="${i}">${esc(r.tenant_id)} · ${esc(r.source)}${r.confirmed_at ? "" : " ⏸"}</option>`).join("")}</select>
          <select id="us-action">${["confirm", "allow", "revoke"].map(a => `<option value="${a}">${t("source_" + a)}</option>`).join("")}</select>
          <input id="us-account" placeholder="${t("source_account")}" hidden><input id="us-reason" placeholder="${t("source_reason")}"><button id="us-save">${t("save")}</button></div><div id="us-out"></div>` : ""}</div>
        <div class="card"><h3>${t("audit_log")}</h3><div class="row"><button id="verify">${t("verify_chain")}</button></div><div id="vout"></div>
        ${table(log, [{ key: "audit_id", n: 1, d: 0 }, { key: "ts", f: r => r.ts.slice(0, 19) }, { key: "actor" }, { key: "action" }, { key: "entity" }, { key: "change", f: r => `<code>${esc(JSON.stringify(r.new_row || r.old_row)).slice(0, 160)}</code>`, html: 1 }, { key: "hash", f: r => r.hash.slice(0, 12) + "…" }])}</div>
        <div class="card"><h3>${t("jobs")}</h3>${table(jobs, [{ key: "run_id", n: 1, d: 0 }, { key: "job" }, { key: "status" }, { key: "actor" }, { key: "started", f: r => r.started.slice(0, 19) }, { key: "result", f: r => `<code>${esc(JSON.stringify(r.result)).slice(0, 160)}</code>`, html: 1 }])}</div>`;
      if (operator && sources.length) {
        const waiting = sources.findIndex(r => !r.confirmed_at);
        if (waiting >= 0) $("#us-source").value = waiting;
        $("#us-action").onchange = () => { $("#us-account").hidden = $("#us-action").value === "confirm"; };
        $("#us-save").onclick = async () => {
          const r = sources[$("#us-source").value], action = $("#us-action").value;
          try {
            await api("/api/v1/usage/sources", { json: { tenant_id: r.tenant_id, source: r.source, action, reason: $("#us-reason").value, ...(action === "confirm" ? {} : { account: $("#us-account").value.trim() }) } });
            await this.render(m);
          } catch (e) { $("#us-out").innerHTML = msg(e.message, true); }
        };
      }
      $("#verify").onclick = async () => { const r = await api("/api/v1/audit/verify"); $("#vout").innerHTML = msg(`${r.entries} entries · ${r.valid ? "✓ valid" : "✗ broken at " + r.broken_at.join(", ")}`, !r.valid)
        + msg(`${t("evidence_check")}: ${r.invoice_evidence.frozen} / ${r.invoice_evidence.final} ✓` + (r.invoice_evidence.unavailable.length ? ` · ${t("evidence_unavailable")} ${r.invoice_evidence.unavailable.join(", ")}` : "")
          + Object.entries(r.invoice_evidence.damaged).map(([k, v]) => ` · ✗ ${k}: ${v}`).join(""), Object.keys(r.invoice_evidence.damaged).length > 0); };
    } },
  };

  // ------------------------------------------------------------------ shell
  function logout() { localStorage.removeItem("ctm_token"); state.token = ""; state.me = null; render(); }
  function login(m) {
    $("#nav").hidden = true; $("#logout").hidden = true; $("#who").textContent = "";
    m.innerHTML = `<div class="card login"><h1>${t("login_title")}</h1><div class="row"><label style="flex:1">${t("token")}<input id="tok" type="password" autocomplete="off"></label><button id="go">${t("sign_in")}</button></div><p class="muted">${t("login_hint")}</p><div id="lerr"></div></div>`;
    const go = async () => { state.token = $("#tok").value.trim(); try { state.me = await api("/api/v1/me"); localStorage.setItem("ctm_token", state.token); location.hash = state.me.is_global ? "#/dashboard" : "#/usage"; render(); } catch (e) { $("#lerr").innerHTML = msg(e.message, 1); } };
    $("#go").onclick = go; $("#tok").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); go(); } };
  }
  async function render() {
    applyI18n();
    const m = $("#main");
    if (!state.token) return login(m);
    if (!state.me) { try { state.me = await api("/api/v1/me"); } catch { return login(m); } }
    $("#who").textContent = `${state.me.name} · ${state.me.role}${state.me.tenant_id ? " · " + state.me.tenant_id : ""}`;
    $("#logout").hidden = false;
    const allowed = Object.keys(PAGES).filter(k => PAGES[k].roles.includes(state.me.role));
    let page = (location.hash.match(/#\/(\w+)/) || [])[1];
    if (!allowed.includes(page)) page = allowed[0];
    const nav = $("#nav"); nav.hidden = false;
    nav.innerHTML = allowed.map(k => `<a href="#/${k}" class="${k === page ? "active" : ""}">${t("nav_" + k)}</a>`).join("");
    if (!allowed.length) { m.innerHTML = msg("This account has no web access (ingest accounts use the API only)."); return; }
    m.innerHTML = t("loading");
    try { await PAGES[page].render(m); } catch (e) { if (e.message !== "401") m.innerHTML += msg(`${t("error")}: ${e.message}`, 1); }
  }
  document.querySelectorAll("button.lang").forEach(b => b.onclick = () => { state.lang = b.dataset.lang; localStorage.setItem("ctm_lang", state.lang); render(); });
  $("#logout").onclick = logout;
  window.addEventListener("hashchange", render);
  fetch("/healthz/ready").then(r => r.json()).then(d => { if (d.version) $("#version").textContent = `Version ${d.version}`; }).catch(() => {});
  render();
})();
