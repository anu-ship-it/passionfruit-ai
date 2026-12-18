"use strict";

const DATA_FILES = {
  asks: "/data/t3_asks.csv",
  commitments: "/data/t3_commitments.csv",
  reports: "/data/t4_reports.csv",
  issues: "/data/t4_issues.csv",
  snapshot: "/data/dashboard_snapshot.json",
};

const state = {
  page: "overview",
  asks: { search: "", type: "All types", urgency: "Any priority", sow: "Any scope", selected: "" },
  bugs: { search: "", type: "All types", regression: "Any regression", fix: "Any fix", selected: "" },
  calls: { search: "", owner: "All owners", selected: "" },
  toastTimer: null,
};

const root = document.getElementById("app");
const number = (value) => Number(value || 0);
const truthy = (value) => ["true", "1", "yes", "t"].includes(String(value).trim().toLowerCase());
const present = (value) => value !== undefined && value !== null && String(value).trim() !== "";
const safe = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const currency = (value, fractionDigits = 0) => new Intl.NumberFormat("en-US", {
  style: "currency", currency: "USD",
  minimumFractionDigits: fractionDigits, maximumFractionDigits: fractionDigits,
}).format(number(value));
const shortDate = (value) => {
  if (!present(value)) return "Not specified";
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.valueOf()) ? value : new Intl.DateTimeFormat("en-US", {
    month: "short", day: "numeric", year: "numeric",
  }).format(date);
};
const titleCase = (value) => String(value || "").replaceAll("_", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        field += character;
      }
    } else if (character === '"') {
      quoted = true;
    } else if (character === ",") {
      row.push(field);
      field = "";
    } else if (character === "\n" || character === "\r") {
      if (character === "\r" && text[index + 1] === "\n") index += 1;
      row.push(field);
      if (row.some((cell) => cell !== "")) rows.push(row);
      row = [];
      field = "";
    } else {
      field += character;
    }
  }
  if (field !== "" || row.length) {
    row.push(field);
    if (row.some((cell) => cell !== "")) rows.push(row);
  }
  if (!rows.length) return [];
  const headers = rows.shift().map((header) => header.replace(/^\uFEFF/, "").trim());
  return rows.map((cells) => Object.fromEntries(headers.map((header, index) => [header, cells[index] ?? ""])));
}

async function loadData() {
  const fetchText = async (path) => {
    const response = await fetch(path, { cache: "no-cache" });
    if (!response.ok) throw new Error(`Could not load ${path} (${response.status})`);
    return response.text();
  };
  const [asks, commitments, reports, issues, snapshot] = await Promise.all([
    fetchText(DATA_FILES.asks), fetchText(DATA_FILES.commitments), fetchText(DATA_FILES.reports),
    fetchText(DATA_FILES.issues), fetchText(DATA_FILES.snapshot),
  ]);
  return {
    asks: parseCsv(asks),
    commitments: parseCsv(commitments),
    reports: parseCsv(reports),
    issues: parseCsv(issues),
    snapshot: JSON.parse(snapshot),
  };
}

function metric(label, value, note = "") {
  return `<article class="metric-card"><div class="metric-label">${safe(label)}</div><div class="metric-value">${safe(value)}</div><div class="metric-note">${safe(note)}</div></article>`;
}

function hero(eyebrow, heading, description, badge) {
  return `<section class="hero"><div class="hero-copy"><div class="eyebrow">${safe(eyebrow)}</div><h1>${safe(heading)}</h1><p>${safe(description)}</p></div><div class="hero-badge">${safe(badge)}</div></section>`;
}

function panelHeading(heading, description, tag = "") {
  return `<div class="panel-heading"><div><h2>${safe(heading)}</h2><p>${safe(description)}</p></div>${tag ? `<span class="panel-tag">${safe(tag)}</span>` : ""}</div>`;
}

function badge(value, kind = "") {
  return `<span class="badge ${kind}">${safe(value)}</span>`;
}

function emptyRow(columns, message = "No matching records.") {
  return `<tr><td class="empty" colspan="${columns}">${safe(message)}</td></tr>`;
}

function pageOverview(data) {
  const { asks, commitments, reports, issues, snapshot } = data;
  const uniqueReports = new Set(reports.map((report) => report.report_id)).size;
  const topIssue = [...issues].sort((a, b) => number(b.mrr_affected) - number(a.mrr_affected) || number(b.report_count) - number(a.report_count))[0];
  const issueTypes = issues.reduce((counts, issue) => {
    counts[issue.issue_type] = (counts[issue.issue_type] || 0) + 1;
    return counts;
  }, {});
  const maxType = Math.max(1, ...Object.values(issueTypes));
  const typeBars = Object.entries(issueTypes).sort((a, b) => b[1] - a[1]).map(([type, count]) =>
    `<div class="bar-row"><span>${safe(titleCase(type))}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(3, count / maxType * 100)}%"></div></div><strong>${count}</strong></div>`
  ).join("");
  const ranked = [...issues].sort((a, b) => number(b.mrr_affected) - number(a.mrr_affected) || number(b.report_count) - number(a.report_count)).slice(0, 5);
  const rankRows = ranked.map((issue, index) => `
    <div class="rank-item">
      <span class="rank-number">${String(index + 1).padStart(2, "0")}</span>
      <div><div class="rank-title">${safe(issue.issue_title)}</div><div class="rank-subtitle">${safe(issue.report_count)} reports · ${safe(titleCase(issue.issue_type))}</div></div>
      <span class="rank-value">${currency(issue.mrr_affected)}</span>
    </div>`).join("");
  const regressions = issues.filter((issue) => truthy(issue.possible_regression)).length;
  const reviewCount = snapshot.current_review_count;
  return `
    ${hero("Operations intelligence", "A clearer view of client work.", "Turn messy intake into accountable asks and noisy bug reports into a ranked engineering queue.", "DEC 01 — 17 · 2026")}
    <section class="metric-grid">
      ${metric("Client asks", asks.length.toLocaleString(), `Extracted from ${new Set(asks.map((ask) => ask.msg_id)).size} messages`)}
      ${metric("Needs review", number(reviewCount).toLocaleString(), "Aggregate review queue from the published snapshot")}
      ${metric("Bug reports", uniqueReports.toLocaleString(), `${issues.length} grouped issues · ${regressions} possible regressions`)}
      ${metric("Call commitments", commitments.length.toLocaleString(), `${commitments.filter((item) => item.owner_side === "agency").length} agency-owned actions`)}
    </section>
    <section class="two-column">
      <article class="panel">
        ${panelHeading("Issue mix", "How the ranked product signals break down by category.", "TASK 4")}
        <div class="bar-list">${typeBars || '<div class="empty">No issue data available.</div>'}</div>
        ${topIssue ? `<div class="notice info">Highest current MRR exposure: <strong>${safe(topIssue.issue_title)}</strong> at ${currency(topIssue.mrr_affected)} across ${safe(topIssue.clients_affected)} matched clients. Issue MRR values overlap and should not be summed.</div>` : ""}
      </article>
      <article class="panel">
        ${panelHeading("Highest-impact issues", "Ranked by client MRR exposure, then report count.", "TOP 5")}
        <div class="rank-list">${rankRows || '<div class="empty">No issue data available.</div>'}</div>
      </article>
    </section>
    <p class="page-note">This is a read-only snapshot of the generated challenge outputs. The published site does not connect to the database or expose original client messages, call transcripts, or raw Slack reports.</p>`;
}

function optionList(values, selected) {
  return values.map((value) => `<option value="${safe(value)}" ${value === selected ? "selected" : ""}>${safe(value)}</option>`).join("");
}

function pageAsks(data) {
  const types = ["All types", ...new Set(data.asks.map((ask) => ask.ask_type).filter(Boolean).sort())];
  const filtered = data.asks.filter((ask) => {
    const query = state.asks.search.trim().toLowerCase();
    const matchesText = !query || [ask.msg_id, ask.ask_type, ask.reason, ask.duplicate_of_task].join(" ").toLowerCase().includes(query);
    const matchesType = state.asks.type === "All types" || ask.ask_type === state.asks.type;
    const matchesPriority = state.asks.urgency === "Any priority"
      || (state.asks.urgency === "Urgent" ? truthy(ask.urgent) : !truthy(ask.urgent));
    const matchesScope = state.asks.sow === "Any scope" || ask.in_sow === state.asks.sow;
    return matchesText && matchesType && matchesPriority && matchesScope;
  });
  const selected = filtered.find((ask) => `${ask.msg_id}:${ask.ask_no}` === state.asks.selected);
  const rows = filtered.map((ask) => {
    const key = `${ask.msg_id}:${ask.ask_no}`;
    return `<tr data-select-ask="${safe(key)}" class="${key === state.asks.selected ? "selected" : ""}" tabindex="0" aria-label="Open ask ${safe(key)}">
      <td class="cell-strong">${safe(ask.msg_id)} · ${safe(ask.ask_no)}</td>
      <td>${safe(titleCase(ask.ask_type))}</td>
      <td>${badge(ask.in_sow === "in" ? "In SOW" : ask.in_sow === "out" ? "Out of SOW" : "N/A", ask.in_sow === "in" ? "green" : ask.in_sow === "out" ? "orange" : "")}</td>
      <td>${safe(shortDate(ask.due_date))}</td>
      <td>${truthy(ask.urgent) ? badge("Urgent", "red") : badge("Standard")}</td>
      <td>${safe(ask.duplicate_of_task || "—")}</td>
    </tr>`;
  }).join("");
  const detail = selected ? `<section class="detail">
    <div class="detail-header"><div><div class="eyebrow">ASK DOSSIER · ${safe(selected.msg_id)} / ${safe(selected.ask_no)}</div><h3>${safe(titleCase(selected.ask_type))}</h3></div>${truthy(selected.urgent) ? badge("Urgent", "red") : badge("Normal priority")}</div>
    <p>${safe(selected.reason || "No rationale was included in this output row.")}</p>
    <div class="detail-grid">
      <div class="detail-stat"><span>Scope</span><strong>${safe(titleCase(selected.in_sow))}</strong></div>
      <div class="detail-stat"><span>Due date</span><strong>${safe(shortDate(selected.due_date))}</strong></div>
      <div class="detail-stat"><span>Existing task</span><strong>${safe(selected.duplicate_of_task || "No match detected")}</strong></div>
      <div class="detail-stat"><span>Source evidence</span><strong>Not published</strong></div>
    </div>
    <p class="page-note">The public output includes the generated rationale, not the original client message or internal review flags.</p>
  </section>` : `<div class="empty">Select a row to open its ask details.</div>`;
  return `
    ${hero("Task 3 · Client intake", "Client asks", "Filter the extracted requests, check scope and urgency, and open a concise dossier for each ask.", `${data.asks.length} EXTRACTED ASKS`)}
    <section class="metric-grid">
      ${metric("Matching asks", filtered.length.toLocaleString(), `of ${data.asks.length.toLocaleString()} total`)}
      ${metric("Urgent in view", filtered.filter((ask) => truthy(ask.urgent)).length.toLocaleString(), "Urgency is a routing signal, not a probability")}
      ${metric("Out of SOW", filtered.filter((ask) => ask.in_sow === "out").length.toLocaleString(), "Requires scope review")}
      ${metric("Duplicate candidates", filtered.filter((ask) => present(ask.duplicate_of_task)).length.toLocaleString(), "Matched to an existing task")}
    </section>
    <section class="panel">
      ${panelHeading("Ask queue", "Search IDs or rationale; use the filters to narrow the list.", "FILTERABLE")}
      <form class="toolbar" id="asks-filter">
        <label class="field search-field">Search<input name="search" value="${safe(state.asks.search)}" placeholder="Search message ID or rationale" /></label>
        <label class="field">Ask type<select name="type">${optionList(types, state.asks.type)}</select></label>
        <label class="field">Priority<select name="urgency">${optionList(["Any priority", "Urgent", "Not urgent"], state.asks.urgency)}</select></label>
        <label class="field">SOW scope<select name="sow">${optionList(["Any scope", "in", "out", "n/a"], state.asks.sow)}</select></label>
        <button class="button primary" type="submit">Apply</button>
        <button class="button" type="button" data-action="download-asks">Download CSV</button>
      </form>
      <div class="table-wrap"><table><thead><tr><th>Message / ask</th><th>Ask type</th><th>SOW</th><th>Due date</th><th>Priority</th><th>Existing task</th></tr></thead><tbody>${rows || emptyRow(6)}</tbody></table></div>
      <div class="page-note">${filtered.length} rows shown. Original messages and per-row review flags are intentionally omitted from the public build.</div>
      ${detail}
    </section>`;
}

function pageBugs(data) {
  const filtered = data.issues.filter((issue) => {
    const query = state.bugs.search.trim().toLowerCase();
    const matchesText = !query || [issue.issue_id, issue.issue_title, issue.issue_type, issue.fix_id].join(" ").toLowerCase().includes(query);
    const matchesType = state.bugs.type === "All types" || issue.issue_type === state.bugs.type;
    const matchesRegression = state.bugs.regression === "Any regression"
      || (state.bugs.regression === "Possible regression" ? truthy(issue.possible_regression) : !truthy(issue.possible_regression));
    const hasFix = present(issue.fix_id);
    const matchesFix = state.bugs.fix === "Any fix" || (state.bugs.fix === "Matched" ? hasFix : !hasFix);
    return matchesText && matchesType && matchesRegression && matchesFix;
  }).sort((a, b) => number(b.mrr_affected) - number(a.mrr_affected) || number(b.report_count) - number(a.report_count));
  const selected = filtered.find((issue) => issue.issue_id === state.bugs.selected);
  const rows = filtered.map((issue) => `<tr data-select-issue="${safe(issue.issue_id)}" class="${issue.issue_id === state.bugs.selected ? "selected" : ""}" tabindex="0" aria-label="Open issue ${safe(issue.issue_id)}">
    <td class="cell-strong">${safe(issue.issue_id)}</td>
    <td class="cell-wrap"><strong>${safe(issue.issue_title)}</strong></td>
    <td>${badge(titleCase(issue.issue_type))}</td>
    <td>${safe(issue.report_count)}</td>
    <td>${safe(issue.clients_affected)}</td>
    <td class="cell-strong">${currency(issue.mrr_affected)}</td>
    <td>${truthy(issue.possible_regression) ? badge("Possible", "orange") : "—"}</td>
  </tr>`).join("");
  const linkedReports = selected ? data.reports.filter((report) => report.issue_id === selected.issue_id) : [];
  const reportIds = [...new Set(linkedReports.map((report) => report.report_id))];
  const detail = selected ? `<section class="detail">
    <div class="detail-header"><div><div class="eyebrow">ISSUE DOSSIER · ${safe(selected.issue_id)}</div><h3>${safe(selected.issue_title)}</h3></div>${truthy(selected.possible_regression) ? badge("Possible regression", "orange") : badge(titleCase(selected.issue_type))}</div>
    <p>Reports have been grouped into this issue based on their underlying problem. Review the impact figures and verify any suspected regression with engineering before treating it as confirmed.</p>
    <div class="detail-grid">
      <div class="detail-stat"><span>Reports</span><strong>${safe(selected.report_count)}</strong></div>
      <div class="detail-stat"><span>Matched clients</span><strong>${safe(selected.clients_affected)}</strong></div>
      <div class="detail-stat"><span>MRR exposure</span><strong>${currency(selected.mrr_affected)}</strong></div>
      <div class="detail-stat"><span>Shipped fix</span><strong>${safe(selected.fix_id || "No match")}</strong></div>
    </div>
    <div class="eyebrow">LINKED REPORT IDS</div><p>${reportIds.length ? reportIds.map(safe).join(" · ") : "No report IDs are linked in the public output."}</p>
    <p class="page-note">Raw Slack report text and client names are not included. Unattributed reports do not contribute guessed client MRR.</p>
  </section>` : `<div class="empty">Select an issue to see its impact and linked report IDs.</div>`;
  const reportCount = new Set(data.reports.map((report) => report.report_id)).size;
  const extraIssueAssignments = data.reports.length - reportCount;
  return `
    ${hero("Task 4 · Product signal", "Bug triage", "Turn noisy reports into an impact-ranked issue list, with shipped-fix matches and cautious regression signals.", `${data.issues.length} GROUPED ISSUES`)}
    <section class="metric-grid">
      ${metric("Unique reports", reportCount.toLocaleString(), "One report may map to multiple issues")}
      ${metric("Ranked issues", data.issues.length.toLocaleString(), "Ordered by MRR, then report count")}
      ${metric("Possible regressions", data.issues.filter((issue) => truthy(issue.possible_regression)).length.toLocaleString(), "Signals for human verification")}
      ${metric("Extra issue assignments", extraIssueAssignments.toLocaleString(), "Reports assigned to multiple issues")}
    </section>
    <section class="panel">
      ${panelHeading("Ranked issue queue", "Select an issue to inspect impact and its linked report IDs.", "MRR → REPORTS")}
      <form class="toolbar" id="bugs-filter">
        <label class="field search-field">Search<input name="search" value="${safe(state.bugs.search)}" placeholder="Issue title, ID, or fix" /></label>
        <label class="field">Issue type<select name="type">${optionList(["All types", ...new Set(data.issues.map((issue) => issue.issue_type).sort())], state.bugs.type)}</select></label>
        <label class="field">Fix status<select name="fix">${optionList(["Any fix", "Matched", "No fix"], state.bugs.fix)}</select></label>
        <label class="field">Regression<select name="regression">${optionList(["Any regression", "Possible regression", "No regression"], state.bugs.regression)}</select></label>
        <button class="button primary" type="submit">Apply</button>
        <button class="button" type="button" data-action="download-issues">Download CSV</button>
      </form>
      <div class="table-wrap"><table><thead><tr><th>Issue</th><th>Title</th><th>Type</th><th>Reports</th><th>Clients</th><th>MRR impact</th><th>Regression</th></tr></thead><tbody>${rows || emptyRow(7)}</tbody></table></div>
      <div class="page-note">MRR is computed per issue from matched distinct clients. Do not sum issue exposures because the same client can appear in more than one issue.</div>
      ${detail}
    </section>`;
}

function pageCalls(data) {
  const filtered = data.commitments.filter((item) => {
    const query = state.calls.search.trim().toLowerCase();
    const matchesText = !query || [item.call_id, item.commitment, item.owner_side].join(" ").toLowerCase().includes(query);
    const matchesOwner = state.calls.owner === "All owners" || item.owner_side === state.calls.owner.toLowerCase();
    return matchesText && matchesOwner;
  });
  const selected = filtered.find((item) => `${item.call_id}:${item.commitment_no}` === state.calls.selected);
  const rows = filtered.map((item) => {
    const key = `${item.call_id}:${item.commitment_no}`;
    return `<tr data-select-call="${safe(key)}" class="${key === state.calls.selected ? "selected" : ""}" tabindex="0" aria-label="Open commitment ${safe(key)}">
      <td class="cell-strong">${safe(item.call_id)} · ${safe(item.commitment_no)}</td>
      <td class="cell-wrap">${safe(item.commitment)}</td>
      <td>${badge(titleCase(item.owner_side), item.owner_side === "agency" ? "green" : "")}</td>
      <td>${safe(shortDate(item.due_date))}</td>
    </tr>`;
  }).join("");
  const detail = selected ? `<section class="detail">
    <div class="detail-header"><div><div class="eyebrow">COMMITMENT DOSSIER · ${safe(selected.call_id)} / ${safe(selected.commitment_no)}</div><h3>${safe(titleCase(selected.owner_side))} follow-up</h3></div>${badge(shortDate(selected.due_date))}</div>
    <p>${safe(selected.commitment)}</p>
    <div class="detail-grid">
      <div class="detail-stat"><span>Owner side</span><strong>${safe(titleCase(selected.owner_side))}</strong></div>
      <div class="detail-stat"><span>Due date</span><strong>${safe(shortDate(selected.due_date))}</strong></div>
      <div class="detail-stat"><span>Call reference</span><strong>${safe(selected.call_id)}</strong></div>
      <div class="detail-stat"><span>Transcript</span><strong>Not published</strong></div>
    </div>
    <p class="page-note">The original call transcript is excluded from this public snapshot; verify wording against the source before client follow-up.</p>
  </section>` : `<div class="empty">Select a commitment to open its follow-up detail.</div>`;
  const agency = data.commitments.filter((item) => item.owner_side === "agency").length;
  const client = data.commitments.filter((item) => item.owner_side === "client").length;
  return `
    ${hero("Task 3 · Call follow-through", "Promises made on calls", "Keep each commitment visible with an owner, deadline and clear follow-up detail.", `${data.commitments.length} COMMITMENTS`)}
    <section class="metric-grid">
      ${metric("Total commitments", data.commitments.length.toLocaleString(), "Extracted from the call transcripts")}
      ${metric("Agency-owned", agency.toLocaleString(), "Actions promised by the agency")}
      ${metric("Client-owned", client.toLocaleString(), "Actions promised by the client")}
      ${metric("Due dates provided", data.commitments.filter((item) => present(item.due_date)).length.toLocaleString(), "Otherwise follow up to confirm timing")}
    </section>
    <section class="panel">
      ${panelHeading("Commitment tracker", "Search the promise and filter by accountable side.", "FOLLOW-UPS")}
      <form class="toolbar" id="calls-filter">
        <label class="field search-field">Search<input name="search" value="${safe(state.calls.search)}" placeholder="Commitment, owner, or call ID" /></label>
        <label class="field">Owner<select name="owner">${optionList(["All owners", "agency", "client"], state.calls.owner)}</select></label>
        <button class="button primary" type="submit">Apply</button>
        <button class="button" type="button" data-action="download-calls">Download CSV</button>
      </form>
      <div class="table-wrap"><table><thead><tr><th>Call / item</th><th>Commitment</th><th>Owner</th><th>Due date</th></tr></thead><tbody>${rows || emptyRow(4)}</tbody></table></div>
      ${detail}
    </section>`;
}

function qualityRow(label, value) {
  const percent = Math.max(0, Math.min(100, number(value) * 100));
  return `<div class="quality-row"><span>${safe(titleCase(label))}</span><div class="bar-track"><div class="bar-fill" style="width:${percent}%"></div></div><strong>${percent.toFixed(1)}%</strong></div>`;
}

function pageQuality(data) {
  const snapshot = data.snapshot;
  const t3 = snapshot.t3_accuracy || {};
  const t4 = snapshot.t4_accuracy || {};
  const calls = snapshot.calls || {};
  const usage = snapshot.usage || {};
  return `
    ${hero("Quality · cost · trust", "Measure what the system gets right.", "Visible practice-label evaluation and usage estimates, with sample sizes and caveats kept alongside the numbers.", "DEVELOPMENT EVIDENCE")}
    <section class="three-column">
      <article class="panel quality-card"><div class="metric-label">Task 3 · asks</div><div class="quality-value">${Object.values(t3).length ? (Object.values(t3).reduce((sum, item) => sum + number(item), 0) / Object.values(t3).length * 100).toFixed(1) : "—"}%</div><div class="metric-note">Unweighted mean across ${Object.keys(t3).length} fields · n=${safe(snapshot.t3_review?.aligned || 0)} labelled asks</div></article>
      <article class="panel quality-card"><div class="metric-label">Task 4 · issue grouping</div><div class="quality-value">${(number(t4.f1) * 100).toFixed(1)}%</div><div class="metric-note">Pairwise F1 · n=${safe(t4.reports || 0)} labelled reports</div></article>
      <article class="panel quality-card"><div class="metric-label">Calls · owner / date</div><div class="quality-value">${(number(calls.owner_side) * 100).toFixed(1)}% / ${(number(calls.due_date) * 100).toFixed(1)}%</div><div class="metric-note">n=${safe(calls.labelled || 0)} labelled commitments · wording needs human review</div></article>
    </section>
    <section class="two-column" style="margin-top:14px">
      <article class="panel">
        ${panelHeading("Task 3 · field accuracy", "Per-field accuracy on the visible labelled sample.", "N = 54")}
        ${Object.entries(t3).map(([field, value]) => qualityRow(field, value)).join("")}
        <div class="notice warning">These visible labels were used during development. Treat this as development evidence—not a blind test or hidden-set score. Review flags caught ${safe(snapshot.t3_review?.flagged_caught || 0)} of ${safe(snapshot.t3_review?.all_errors || 0)} labelled-sample errors.</div>
      </article>
      <article class="panel">
        ${panelHeading("Task 4 · grouping check", "Pairwise match quality and issue-type accuracy.", "N = 29")}
        ${qualityRow("Pairwise precision", t4.precision)}
        ${qualityRow("Pairwise recall", t4.recall)}
        ${qualityRow("Pairwise F1", t4.f1)}
        ${qualityRow("Issue type accuracy", t4.type_accuracy)}
        <div class="notice info">A perfect score on this small labelled sample is not a guarantee of accuracy on the full report stream.</div>
      </article>
    </section>
    <section class="two-column" style="margin-top:14px">
      <article class="panel">
        ${panelHeading("Recorded usage estimate", "Historical token log; this is not a verified clean full-run invoice.", "UNSCOPED")}
        <div class="detail-grid">
          <div class="detail-stat"><span>Logged calls</span><strong>${number(usage.calls).toLocaleString()}</strong></div>
          <div class="detail-stat"><span>Input tokens</span><strong>${number(usage.input).toLocaleString()}</strong></div>
          <div class="detail-stat"><span>Output tokens</span><strong>${number(usage.output).toLocaleString()}</strong></div>
          <div class="detail-stat"><span>Estimated cost</span><strong>${currency(usage.cost, 4)}</strong></div>
        </div>
        <div class="notice warning">The usage rows have no run ID (${safe(usage.unscoped_calls || usage.calls)} unscoped calls). This historical estimate cannot answer the brief’s “one full run” cost question. Gemini thinking-token usage was also not recorded for ${safe(usage.missing_thoughts || 0)} calls.</div>
      </article>
      <article class="panel">
        ${panelHeading("Trust & coverage", "Where the system abstains or can miss the full business impact.", "LIMITS")}
        <div class="rank-list">
          <div class="rank-item"><span class="rank-number">01</span><div><div class="rank-title">Review routing is not calibrated confidence</div><div class="rank-subtitle">A flag means inspect this item, not that it is likely wrong.</div></div></div>
          <div class="rank-item"><span class="rank-number">02</span><div><div class="rank-title">Client attribution is conservative</div><div class="rank-subtitle">Unmatched bug reports get no guessed MRR.</div></div></div>
          <div class="rank-item"><span class="rank-number">03</span><div><div class="rank-title">No live database connection</div><div class="rank-subtitle">Regenerate and redeploy to refresh this static snapshot.</div></div></div>
        </div>
      </article>
    </section>
    <p class="page-note">Evaluation facts were generated by the project’s local evaluation code. Counts and issue impact use the published CSV results, not model-generated totals.</p>`;
}

function currentTitle() {
  return ({ overview: "Overview", asks: "Client asks", bugs: "Bug triage", calls: "Call commitments", quality: "Quality & cost" })[state.page];
}

function render(data) {
  const pages = {
    overview: pageOverview,
    asks: pageAsks,
    bugs: pageBugs,
    calls: pageCalls,
    quality: pageQuality,
  };
  root.innerHTML = pages[state.page](data);
  document.getElementById("current-section").textContent = currentTitle();
  document.querySelectorAll(".nav-link").forEach((button) => {
    const active = button.dataset.page === state.page;
    button.classList.toggle("active", active);
    button.setAttribute("aria-current", active ? "page" : "false");
  });
  document.getElementById("ask-nav-count").textContent = data.asks.length.toLocaleString();
  document.getElementById("issue-nav-count").textContent = data.issues.length.toLocaleString();
}

function downloadRows(rows, columns, filename) {
  const escapeCell = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const csv = [columns.join(","), ...rows.map((row) => columns.map((column) => escapeCell(row[column])).join(","))].join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
  showToast(`Downloaded ${rows.length} rows`);
}

function showToast(message) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(state.toastTimer);
  state.toastTimer = setTimeout(() => toast.classList.remove("show"), 2200);
}

function bindEvents(data) {
  document.querySelector(".navigation").addEventListener("click", (event) => {
    const button = event.target.closest("[data-page]");
    if (!button) return;
    state.page = button.dataset.page;
    render(data);
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  root.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form).entries());
    if (form.id === "asks-filter") Object.assign(state.asks, values);
    if (form.id === "bugs-filter") Object.assign(state.bugs, values);
    if (form.id === "calls-filter") Object.assign(state.calls, values);
    render(data);
  });
  root.addEventListener("click", (event) => {
    const row = event.target.closest("[data-select-ask], [data-select-issue], [data-select-call]");
    if (row) {
      if (row.dataset.selectAsk) state.asks.selected = row.dataset.selectAsk;
      if (row.dataset.selectIssue) state.bugs.selected = row.dataset.selectIssue;
      if (row.dataset.selectCall) state.calls.selected = row.dataset.selectCall;
      render(data);
      return;
    }
    const action = event.target.closest("[data-action]")?.dataset.action;
    if (action === "download-asks") downloadRows(data.asks, ["msg_id", "ask_no", "ask_type", "in_sow", "due_date", "duplicate_of_task", "urgent", "reason"], "t3_asks.csv");
    if (action === "download-issues") downloadRows(data.issues, ["issue_id", "issue_title", "issue_type", "report_count", "clients_affected", "mrr_affected", "fix_id", "possible_regression"], "t4_issues.csv");
    if (action === "download-calls") downloadRows(data.commitments, ["call_id", "commitment_no", "owner_side", "commitment", "due_date"], "t3_commitments.csv");
  });
  root.addEventListener("keydown", (event) => {
    if ((event.key === "Enter" || event.key === " ") && event.target.matches("[data-select-ask], [data-select-issue], [data-select-call]")) {
      event.preventDefault();
      event.target.click();
    }
  });
}

loadData().then((data) => {
  if (!data.asks.length || !data.issues.length || !data.reports.length) {
    throw new Error("One or more required result files are empty.");
  }
  const generated = new Date(data.snapshot.generated_at);
  document.getElementById("snapshot-date").textContent = Number.isNaN(generated.valueOf())
    ? "Generated snapshot"
    : `Updated ${new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(generated)}`;
  bindEvents(data);
  render(data);
}).catch((error) => {
  console.error(error);
  root.innerHTML = `<div class="error-state"><strong>Dashboard data could not be loaded.</strong><p>${safe(error.message)}</p><p>Rebuild and redeploy the site after verifying the output CSV files.</p></div>`;
});
