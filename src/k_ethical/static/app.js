"use strict";
// Text from files and judgments is only ever set with textContent, so it can never run as code.

const $ = (selector, root = document) => root.querySelector(selector);

function el(tag, options = {}, ...children) {
  const node = document.createElement(tag);
  if (options.text != null) node.textContent = options.text;
  if (options.class) node.className = options.class;
  node.append(...children.filter(Boolean));
  return node;
}

async function call(path, body) {
  const options = body === undefined ? {} : { method: "POST", headers: { "X-K-Ethical": "1" } };
  if (body instanceof FormData) options.body = body;
  else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("The app is not running. Start it again with: k-ethical serve");
  }
  const reply = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof reply.detail === "string" ? reply.detail : "That did not work. Please try again.");
  }
  return reply;
}

async function busy(form, target, message, work) {
  const buttons = form.querySelectorAll("button");
  buttons.forEach((b) => (b.disabled = true));
  target.replaceChildren(el("p", { class: "note", text: message }));
  try {
    await work();
  } catch (error) {
    target.replaceChildren(el("p", { class: "bad", text: error.message }));
  } finally {
    buttons.forEach((b) => (b.disabled = false));
  }
}

for (const tab of document.querySelectorAll("nav button")) {
  tab.addEventListener("click", () => {
    for (const other of document.querySelectorAll("nav button")) {
      const chosen = other === tab;
      other.toggleAttribute("aria-current", chosen);
      if (chosen) other.setAttribute("aria-current", "page");
      $("#" + other.dataset.view).hidden = !chosen;
    }
  });
}

let aiOn = false;

async function refresh() {
  const status = await call("/api/status");
  aiOn = status.ai;
  const select = $("#matter");
  const before = select.value;
  select.replaceChildren(new Option("all matters", ""));
  for (const matter of status.matters) {
    select.add(new Option(`${matter.name} (${matter.documents})`, matter.id));
  }
  if ([...select.options].some((o) => o.value === before)) select.value = before;
  if (status.folder) $("#folder").value = status.folder;
  else $("#folder-box").open = true;
  $("#synced").hidden = !status.synced;
  $("#synced").textContent = status.synced
    ? `${status.synced} seems to copy this folder to the cloud, so these files leave the office. Move the folder, or switch syncing off for it.`
    : "";
  showProblems(status.problems);
  const { cases, texts } = status.coverage;
  const n = (value) => value.toLocaleString("en-IN");
  $("#case-coverage").textContent = `${n(texts)} Supreme Court judgments, 2024 onwards. High Courts are not included.`;
  $("#draft-coverage").textContent =
    `Case names and numbers are checked against ${n(cases)} reported Supreme Court cases since 1950. ` +
    `Quotes can be checked for the ${n(texts)} of them that we hold in full, 2024 onwards.`;
}

function showProblems(problems) {
  $("#folder-box summary").textContent = problems.length
    ? `Folder and unread files: ${problems.length} not fully read`
    : "Folder and unread files";
  $("#problems").replaceChildren(
    ...problems.map(([file, problem]) => el("li", { text: `${file}: ${problem}` })),
  );
}

$("#folder-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const status = $("#folder-status");
  busy(event.target, status, "Reading the files. The first time can take a few minutes.", async () => {
    const report = await call("/api/index", { folder: $("#folder").value });
    status.textContent = `${report.added} read, ${report.unchanged} unchanged, ${report.removed} removed.`;
    await refresh();
  });
});

function passage(p) {
  const title = el("h3");
  if (p.document) {
    const link = el("a", { text: p.title });
    link.href = "/api/file?document=" + encodeURIComponent(p.document) + (p.page ? `#page=${p.page}` : "");
    link.target = "_blank";
    link.rel = "noopener";
    title.append(link);
  } else {
    title.textContent = p.title;
  }
  return el("article", {}, title,
    el("p", { class: "where", text: [p.group, p.place].filter(Boolean).join(" \u00b7 ") }),
    el("blockquote", { text: p.text }));
}

for (const form of document.querySelectorAll("form.ask")) {
  const results = $(".results", form.parentElement);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const ai = event.submitter?.value !== "search";
    const area = form.dataset.area;
    const matter = area === "files" ? $("#matter").value : "";
    const message = ai && aiOn ? "Reading the closest passages. This can take a while." : "Searching.";
    busy(form, results, message, async () => {
      const reply = await call("/api/ask", {
        text: form.elements.text.value, area, ai, matters: matter ? [Number(matter)] : null,
      });
      const parts = [];
      if (reply.note) parts.push(el("p", { class: "note", text: reply.note }));
      if (reply.used_ai && reply.passages.length) {
        parts.push(el("p", { class: "note", text: "Passages the AI thinks answer this. The text is copied from the source, but the choice can be wrong."
          + (area === "files" && !matter ? " It is more often right if you choose one matter." : "") }));
      }
      parts.push(...reply.passages.map(passage));
      if (reply.others.length) {
        const more = el("details", {}, el("summary", { text: `Other close passages (${reply.others.length})` }),
          ...reply.others.map(passage));
        more.open = !reply.passages.length;
        parts.push(more);
      }
      results.replaceChildren(...parts);
    });
  });
}

const LOOK = { "Quote found": "good", "Mismatch": "bad", "Case found, quote not checked": "", "Not in our index": "unsure", "Could not check": "unsure" };

function finding(f) {
  const list = el("dl");
  for (const [label, value] of [
    ["Draft's quote", f.quote],
    ["Case in our data", f.case],
    [f.evidence?.quote === "missing" ? "Closest text" : "Text in the report", f.source_text],
    ["Place", f.place],
  ]) {
    if (value) list.append(el("dt", { text: label }), el("dd", { text: value }));
  }
  return el("article", {},
    el("p", { class: "result " + (LOOK[f.result] ?? ""), text: f.result }),
    el("h3", { text: f.cited }), list,
    f.notes.length ? el("ul", {}, ...f.notes.map((n) => el("li", { text: n }))) : null);
}

$("#draft-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const results = $("#draft .results");
  busy(event.target, results, "Checking the citations.", async () => {
    const data = new FormData();
    data.append("file", $("#draft-file").files[0]);
    const reply = await call("/api/check", data);
    const parts = reply.problems.map((p) => el("p", { class: "bad", text: `This draft was not fully read: ${p}.` }));
    const counts = new Map();
    for (const f of reply.findings) counts.set(f.result, (counts.get(f.result) ?? 0) + 1);
    parts.push(el("p", { class: "note", text: reply.findings.length
      ? [...counts].map(([name, count]) => `${name}: ${count}`).join(" \u00b7 ")
      : "No citations were recognised in this draft." }));
    parts.push(...reply.findings.map(finding));
    results.replaceChildren(...parts);
  });
});

refresh().catch((error) => { $("#folder-status").textContent = error.message; });
