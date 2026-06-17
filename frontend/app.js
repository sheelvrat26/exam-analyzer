const state = {
  jobId: null,
  subject: null,
  stub: false,
  pdfNative: false,
  steps: { step1: "idle", step2: "idle", step3: "idle" },
};

const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

function setCardEnabled(id, enabled) {
  const card = document.getElementById(id);
  if (enabled) card.classList.remove("disabled");
  else card.classList.add("disabled");
  const btn = card.querySelector(".btn-primary");
  if (btn) btn.disabled = !enabled;
}

function appendLog(id, line) {
  const el = document.getElementById(id);
  el.textContent += line + "\n";
  el.scrollTop = el.scrollHeight;
}

function escapeHTML(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

async function postForm(url, formData) {
  const res = await fetch(url, { method: "POST", body: formData });
  if (!res.ok) {
    const t = await res.text();
    throw new Error(`${res.status}: ${t}`);
  }
  return res;
}

async function streamStep(endpoint, body, logId, stepKey) {
  appendLog(logId, `> POST ${endpoint}`);
  const res = await fetch(endpoint, { method: "POST", body });
  if (!res.ok) {
    appendLog(logId, `Error: HTTP ${res.status}`);
    return false;
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let success = false;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop();
    for (const ev of lines) {
      const m = ev.match(/^data: (.+)$/);
      if (!m) continue;
      try {
        const obj = JSON.parse(m[1]);
        if (obj.log) appendLog(logId, obj.log);
        if (obj.done !== undefined) success = obj.returncode === 0;
      } catch (e) { /* ignore */ }
    }
  }
  return success;
}

document.getElementById("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  state.subject = fd.get("subject");
  state.stub = document.getElementById("stub-toggle").checked;
  state.pdfNative = document.getElementById("pdf-native-toggle").checked;
  try {
    const res = await postForm("/api/upload", fd);
    const data = await res.json();
    state.jobId = data.job_id;
    document.getElementById("job-meta").textContent =
      `Job ${state.jobId} · ${state.subject}` + (state.stub ? " · stub mode" : "");
    setCardEnabled("card-step1", true);
  } catch (err) {
    alert("Upload failed: " + err.message);
  }
});

document.getElementById("run-step1").addEventListener("click", async () => {
  const fd = new FormData();
  fd.append("mode", state.pdfNative ? "pdf-native" : "vision");
  fd.append("stub", state.stub);
  const ok = await streamStep(`/api/${state.jobId}/step1`, fd, "log-step1", "step1");
  if (!ok) return;
  await renderStep1();
  setCardEnabled("card-step2", true);
});

document.getElementById("run-step2").addEventListener("click", async () => {
  const fd = new FormData();
  fd.append("stub", state.stub);
  const ok = await streamStep(`/api/${state.jobId}/step2`, fd, "log-step2", "step2");
  if (!ok) return;
  await renderStep2();
  setCardEnabled("card-step3", true);
});

document.getElementById("run-step3").addEventListener("click", async () => {
  const fd = new FormData();
  fd.append("stub", state.stub);
  const ok = await streamStep(`/api/${state.jobId}/step3`, fd, "log-step3", "step3");
  if (!ok) return;
  await renderStep3();
});

async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}

function dlButton(jobId, name, label) {
  return `<a class="btn-link" href="/api/${jobId}/download/${name}" download>${escapeHTML(label)}</a>`;
}

async function renderStep1() {
  const data = await fetchJSON(`/api/${state.jobId}/result/master`);
  const qs = data.questions || [];
  const hsCount = qs.filter(q => q.is_high_stakes).length;

  $("#summary-step1").innerHTML = `
    <span class="stat-chip"><strong>${qs.length}</strong> questions classified</span>
    <span class="stat-chip"><strong>${hsCount}</strong> high-stakes</span>
  `;

  const skillCounts = {};
  qs.forEach(q => {
    skillCounts[q.skill_dimension] = (skillCounts[q.skill_dimension] || 0) + 1;
  });
  let chips = "";
  for (const [k, v] of Object.entries(skillCounts)) {
    chips += `<span class="stat-chip">${escapeHTML(k)}: <strong>${v}</strong></span>`;
  }
  $("#summary-step1").insertAdjacentHTML("beforeend", chips);

  let html = `<thead><tr>
      <th>Section</th><th>Q ID</th><th>Marks</th><th>Unit</th>
      <th>Cognitive</th><th>Skill Dim</th><th>Complexity</th><th>Error Type</th>
    </tr></thead><tbody>`;
  for (const q of qs) {
    html += `<tr>
      <td>${escapeHTML(q.section)}</td>
      <td>${escapeHTML(q.q_id)} ${q.is_high_stakes ? '<span class="tag hi">★</span>' : ''}</td>
      <td>${escapeHTML(q.max_marks)}</td>
      <td>${escapeHTML(q.unit_or_theme)}</td>
      <td>${escapeHTML(q.cognitive_level)}</td>
      <td>${escapeHTML(q.skill_dimension)}</td>
      <td>${escapeHTML(q.complexity_level)}</td>
      <td>${escapeHTML(q.predicted_error_type)}</td>
    </tr>`;
  }
  html += "</tbody>";
  $("#table-master").innerHTML = html;

  $("#dl-step1").innerHTML =
    dlButton(state.jobId, "master_classification.xlsx", "Download Excel") +
    dlButton(state.jobId, "paper_audit_report.md", "Download Audit (Markdown)");

  $("#result-step1").classList.remove("hidden");
}

async function renderStep2() {
  const data = await fetchJSON(`/api/${state.jobId}/result/students`);
  const students = data.students || [];
  const avg = data.class_avg_pct || 0;
  const top = students.reduce((a, b) => a.score_pct > b.score_pct ? a : b, students[0]);

  $("#summary-step2").innerHTML = `
    <span class="stat-chip"><strong>${students.length}</strong> students</span>
    <span class="stat-chip">Class avg: <strong>${avg.toFixed(1)}%</strong></span>
    <span class="stat-chip">Top: <strong>${escapeHTML(top.name)}</strong> · ${top.score_pct.toFixed(1)}%</span>
  `;

  let html = `<thead><tr>
      <th>Rank</th><th>Student</th><th>Score</th><th>%</th>
      <th>Top Gap</th><th>Quick Win</th>
    </tr></thead><tbody>`;
  for (const s of students.sort((a, b) => a.rank - b.rank)) {
    const g = (s.diagnostic.skill_gaps || [])[0] || {};
    const rem = s.diagnostic.remediation || {};
    html += `<tr class="clickable" data-name="${escapeHTML(s.name)}">
      <td>${s.rank}</td>
      <td><strong>${escapeHTML(s.name)}</strong></td>
      <td>${s.total_score.toFixed(1)} / ${s.attempted_possible}</td>
      <td>${s.score_pct.toFixed(1)}%</td>
      <td>${escapeHTML(g.gap_title || "")}</td>
      <td>${escapeHTML((rem.quick_win || "").slice(0, 80))}${(rem.quick_win || "").length > 80 ? "…" : ""}</td>
    </tr>`;
  }
  html += "</tbody>";
  $("#table-students").innerHTML = html;

  $$("#table-students tbody tr").forEach(tr => {
    tr.addEventListener("click", () => {
      const name = tr.dataset.name;
      const s = students.find(x => x.name === name);
      renderStudentDetail(s);
    });
  });

  $("#dl-step2").innerHTML = dlButton(state.jobId, "student_diagnostics.xlsx", "Download Excel");
  $("#result-step2").classList.remove("hidden");
}

function renderStudentDetail(s) {
  const d = s.diagnostic;
  const gaps = (d.skill_gaps || []).map((g, i) => `
    <p><strong>Gap ${i + 1}: ${escapeHTML(g.gap_title)}</strong>
       <span class="tag">${escapeHTML(g.skill_dimension)}</span></p>
    <p><em>Evidence:</em> ${escapeHTML(g.evidence)}</p>
    <p><em>Analysis:</em> ${escapeHTML(g.analysis)}</p>
  `).join("");

  const qs = s.questions || [];
  const counts = qs.reduce((acc, q) => {
    acc[q.status] = (acc[q.status] || 0) + 1; return acc;
  }, {});
  const statusChips = ["correct", "partial", "wrong", "ignored"]
    .filter(k => counts[k])
    .map(k => `<span class="stat-chip status-${k}">${k}: <strong>${counts[k]}</strong></span>`)
    .join("");

  let qrows = "";
  for (const q of qs) {
    const marks = q.attempted
      ? `${Number(q.score).toFixed(1)} / ${q.max_marks}`
      : `— / ${q.max_marks}`;
    const flag = q.is_high_stakes ? '<span class="tag hi">★</span>' : '';
    const wrong = q.what_went_wrong ? `<div class="qa-line wrong">${escapeHTML(q.what_went_wrong)}</div>` : "";
    const well = q.what_went_well ? `<div class="qa-line well">${escapeHTML(q.what_went_well)}</div>` : "";
    const fix = q.fix ? `<div class="qa-line fix"><strong>Fix:</strong> ${escapeHTML(q.fix)}</div>` : "";
    qrows += `<tr>
      <td><strong>${escapeHTML(q.q_id)}</strong> ${flag}<div class="muted-sm">${escapeHTML(q.section)} · ${escapeHTML(q.unit_or_theme || "")}</div></td>
      <td><span class="status-dot status-${q.status}"></span>${q.status}<div class="muted-sm">${marks}</div></td>
      <td><div class="muted-sm">${escapeHTML(q.skill_dimension)} · ${escapeHTML(q.cognitive_level)} · ${escapeHTML(q.complexity_level)}</div>${well}${wrong}${fix}</td>
    </tr>`;
  }

  $("#student-detail").innerHTML = `
    <h3>${escapeHTML(s.name)} — ${s.score_pct.toFixed(1)}% (rank ${s.rank})</h3>
    <p>${escapeHTML(d.summary || "")}</p>
    <h4>Skill Gaps</h4>
    ${gaps}
    <h4>Quick Win</h4>
    <p>${escapeHTML((d.remediation || {}).quick_win || "")}</p>
    <h4>Deep Growth</h4>
    <p>${escapeHTML((d.remediation || {}).deep_growth || "")}</p>
    <h4>Optionality Notes</h4>
    <p>${escapeHTML(d.optionality_notes || "")}</p>
    <h4>Question-by-Question</h4>
    <div class="qa-summary">${statusChips}</div>
    <div class="table-wrap qa-table"><table>
      <thead><tr><th>Question</th><th>Status</th><th>Analysis</th></tr></thead>
      <tbody>${qrows}</tbody>
    </table></div>
  `;
  $("#student-detail").classList.remove("hidden");
  $("#student-detail").scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function renderStep3() {
  const r = await fetchJSON(`/api/${state.jobId}/result/class`);

  $("#summary-step3").innerHTML = `
    <span class="stat-chip">Teacher report ready</span>
  `;

  let html = `<p>${escapeHTML(r.class_snapshot || "")}</p>`;
  html += `<div class="section-heading">Weak Topic Ranking</div>`;
  if ((r.weak_topic_ranking || []).length) {
    html += `<div class="table-wrap"><table>
      <thead><tr><th>#</th><th>Topic / Unit</th><th>Evidence</th><th>Suggested Reteach</th></tr></thead><tbody>`;
    for (const w of r.weak_topic_ranking) {
      html += `<tr>
        <td>${w.rank}</td>
        <td>${escapeHTML(w.topic_or_unit)}</td>
        <td>${escapeHTML(w.evidence)}</td>
        <td>${escapeHTML(w.suggested_reteach)}</td>
      </tr>`;
    }
    html += `</tbody></table></div>`;
  }
  $("#weak-topics").innerHTML = html;

  const plan = r.teacher_action_plan || {};
  let planHTML = `<div class="section-heading">Next 2 Weeks</div><ul>`;
  for (const a of (plan.next_2_weeks || [])) planHTML += `<li>${escapeHTML(a)}</li>`;
  planHTML += `</ul><div class="section-heading">Long Term</div><ul>`;
  for (const a of (plan.long_term || [])) planHTML += `<li>${escapeHTML(a)}</li>`;
  planHTML += `</ul>`;
  if (r.differentiation_notes) {
    planHTML += `<div class="section-heading">Differentiation</div><p>${escapeHTML(r.differentiation_notes)}</p>`;
  }
  if (r.optionality_insight) {
    planHTML += `<div class="section-heading">Optionality</div><p>${escapeHTML(r.optionality_insight)}</p>`;
  }
  $("#action-plan").innerHTML = planHTML;

  $("#dl-step3").innerHTML = dlButton(state.jobId, "teacher_focus.xlsx", "Download Excel");
  $("#result-step3").classList.remove("hidden");
}
