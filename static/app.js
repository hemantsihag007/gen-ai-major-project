"use strict";
const $ = id => document.getElementById(id);
const form = $("analysis");
const file = $("resume-file");

function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(data.message || (typeof data.detail === "string" && data.detail) || "Request failed.");
    error.trace = data.trace;
    throw error;
  }
  return data;
}

function message(text, isError = false) {
  $("feedback").textContent = text;
  $("feedback").className = isError ? "error" : "";
}

function showFile() {
  $("file-row").hidden = !file.files.length;
  $("filename").textContent = file.files[0]?.name || "";
  $("resume").disabled = Boolean(file.files.length);
}
file.addEventListener("change", () => {
  if (file.files.length && $("resume").value.trim()) {
    file.value = "";
    message("Clear the pasted resume before choosing a file.", true);
  }
  showFile();
});
$("remove-file").onclick = () => { file.value = ""; showFile(); };
$("sample").onclick = () => {
  file.value = "";
  showFile();
  $("resume").value = "Alex Morgan\nBSc Computer Science, graduation year: 2026\nBuilt a volunteer scheduling app in Python and FastAPI.\nWrote SQL queries for reporting and collaborated using Git.";
  $("job").value = "Junior Backend Developer\nRequired skills: Python, SQL, Git, Docker and PostgreSQL.\nMaintain backend services and support database migrations.";
  message("Sample loaded. Select Analyze match to run it.");
};
$("mode").onchange = () => {
  $("mode-note").textContent = $("mode").value === "ai"
    ? "Resume and job text are sent to the configured model providers."
    : "Uses a built-in technical skill catalog.";
};
api("/api/config").then(data => {
  $("connection").textContent = data.ai_ready ? "AI routes configured" : "Demo ready";
  $("mode").querySelector('[value="ai"]').disabled = !data.ai_ready;
}).catch(() => { $("connection").textContent = "API unavailable"; });

function card(title) {
  const block = element("section", "", "card");
  block.append(element("h3", title));
  return block;
}

function list(block, values, format, ordered = false) {
  if (!values.length) {
    block.append(element("p", "None found."));
    return;
  }
  const items = element(ordered ? "ol" : "ul");
  for (const value of values) {
    const [label, evidence] = format(value);
    const li = element("li", label);
    if (evidence) li.append(element("span", evidence, "evidence"));
    items.append(li);
  }
  block.append(items);
}

function output(report, target, showSave = false) {
  const result = report.result;
  const heading = element("div", "", "result-head");
  const title = element("h2", "Match report");
  heading.append(title);
  if (showSave && report.state === "draft") {
    const save = element("button", "Confirm & save", "primary");
    save.onclick = async () => {
      save.disabled = true;
      try {
        const saved = await api(`/api/reports/${report.id}/save`, { method: "POST" });
        render(saved);
        message("Report saved. Find it under Saved reports.");
      } catch (error) {
        message(error.message, true);
        save.disabled = false;
      }
    };
    heading.append(save);
  } else {
    heading.append(element("span", report.state === "saved" ? "Saved" : "Needs review",
      report.state === "saved" ? "pill" : "pill review"));
  }
  const fit = card("Technical skill overlap");
  const score = element("div", "", "score-row");
  const meter = element("progress");
  meter.setAttribute("aria-label", "Technical skill overlap");
  meter.max = 100;
  meter.value = result.score;
  score.append(element("strong", result.score + "%", "score"), meter);
  fit.append(score, element("span", result.verification, result.review ? "pill review" : "pill"));
  fit.append(element("p", result.review
    ? "Provisional score on shared evidence. Review disagreements before using this result."
    : `${result.matched.length} of ${result.matched.length + result.gaps.length} job skills evidenced.`));
  list(fit, result.matched, item => [item.skill, `Resume: “${item.resume_quote}” · Job: “${item.job_quote}”`]);
  const gaps = card("Skills to develop");
  list(gaps, result.gaps, item => [item.skill, `Job: “${item.quote}”`]);
  const resume = card("Extracted resume skills");
  list(resume, result.resume_skills, item => [item.skill, item.quote]);
  const improve = card("Resume improvements");
  list(improve, result.improvements, item => [item], true);
  const practice = card("Interview practice");
  list(practice, result.questions, item => [item], true);
  const grid = element("div", "", "result-grid");
  grid.append(fit, gaps, resume, improve, practice);
  target.append(heading, grid);
  target.hidden = false;
}

function workflow(events, target) {
  target.replaceChildren();
  if (!events?.length) { target.hidden = true; return; }
  const details = element("details");
  details.append(element("summary", `Workflow log · ${events.length} events`));
  const list = element("ol");
  for (const { stage, status, ...metadata } of events) {
    const row = element("li", `${stage} · ${status}`);
    if (Object.keys(metadata).length) row.append(element("pre", JSON.stringify(metadata, null, 2)));
    list.append(row);
  }
  details.append(list);
  target.append(details);
  target.hidden = false;
}

function render(report) {
  $("output").replaceChildren();
  output(report, $("output"), true);
  workflow(report.trace, $("trace"));
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  $("analyze").disabled = true;
  $("output").hidden = true;
  $("trace").hidden = true;
  message("Analyzing your resume and target role…");
  try {
    const result = await api("/api/analyze", { method: "POST", body: new FormData(form) });
    render(result);
    message(result.state === "review" ? "Review the evidence differences in the workflow log."
      : result.state === "saved" ? "Opened the matching saved report." : "Analysis ready to review.");
  } catch (error) {
    message(error.message, true);
    workflow(error.trace, $("trace"));
  } finally {
    $("analyze").disabled = false;
  }
});

document.querySelectorAll("[data-page]").forEach(button => {
  button.addEventListener("click", async () => {
    const page = button.dataset.page;
    document.querySelectorAll("[data-page]").forEach(item => item.removeAttribute("aria-current"));
    button.setAttribute("aria-current", "page");
    $("studio").hidden = page !== "studio";
    $("history").hidden = page !== "history";
    if (page !== "history") return;
    const reports = $("reports");
    reports.replaceChildren(element("p", "Loading reports…"));
    try {
      const data = await api("/api/reports");
      reports.replaceChildren();
      if (!data.length) reports.append(element("p", "No saved analyses yet."));
      for (const report of data) {
        const panel = element("details", "", "saved-card");
        panel.append(element("summary", `${report.result.score}% match · ${report.created} UTC · ${report.result.verification}`));
        const body = element("div");
        output(report, body);
        const trace = element("div");
        workflow(report.trace, trace);
        panel.append(body, trace);
        reports.append(panel);
      }
    } catch (error) { reports.replaceChildren(element("p", error.message, "error")); }
  });
});
