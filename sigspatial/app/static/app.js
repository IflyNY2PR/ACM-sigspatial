"use strict";

const $ = (selector) => document.querySelector(selector);
const messages = $("#messages");
const contextButton = $("#context-button");
const assessmentButton = $("#assessment-button");
const approvalForm = $("#approval-form");
const approvalFields = $("#approval-fields");
const runButton = $("#run-button");
const resetButton = $("#reset-button");
const chatForm = $("#chat-form");
const input = $("#message-input");
const sendButton = $("#send-button");
const setupBanner = $("#setup-banner");

let sessionId = localStorage.getItem("gridguard-session") || crypto.randomUUID();
let sessionState = null;
let busy = false;
let aiReady = false;
localStorage.setItem("gridguard-session", sessionId);

const toolLabels = {
  get_spatial_context: "Read the prepared area",
  get_multihazard_assessment: "Read the multi-hazard assessment",
  get_response_plan: "Read the response plan",
  get_incident_overview: "Read the fire event",
  get_fire_exposure_profile: "Read the fire evidence",
  inspect_evidence: "Read source evidence",
  get_agent_status: "Read workflow progress",
  verify_data_lineage: "Check source files",
  list_evidence_artifacts: "Index output files",
};

const objectiveLabels = {
  protect_people: "Protect people first",
  protect_cultural_assets: "Protect cultural assets",
  maintain_transport_access: "Keep access routes open",
};
const assetLabels = {
  "A-SOMERSET": "Somerset House",
  "A-STRAND": "Strand public access corridor",
  "A-EMBANKMENT": "Victoria Embankment access corridor",
};
const toleranceLabels = { cautious: "Cautious", balanced: "Balanced", rapid: "Rapid" };

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  let body;
  try {
    body = await response.json();
  } catch {
    body = { error: `The server returned HTTP ${response.status}.` };
  }
  if (!response.ok) {
    const error = new Error(body.error || `Request failed with HTTP ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  return body;
}

function number(value, digits = 0) {
  return Number(value).toLocaleString(undefined, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function compact(value) {
  return new Intl.NumberFormat(undefined, { notation: "compact", maximumFractionDigits: 1 }).format(value);
}

function showToast(message, isError = false) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.toggle("error", isError);
  toast.hidden = false;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => { toast.hidden = true; }, 4200);
}

function friendlyError(error) {
  if (error.status === 503) return "The AI summary is offline; the four-step analysis can still run.";
  if (error.status === 409) return error.message || "Finish the preceding step first.";
  if (error.status === 429) return "The question limit has been reached for this minute.";
  if (error instanceof TypeError) return "The GridGuard server is offline.";
  return error.message || "This step could not be completed.";
}

function setFlow(elementId, state, label) {
  const element = $(elementId);
  element.classList.remove("active", "waiting", "complete");
  element.classList.add(state);
  $(`${elementId}-state`).textContent = label;
}

function messageElement(role, text, trace = []) {
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "assistant" ? "G" : "Y";
  const body = document.createElement("div");
  body.className = "message-body";
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = role === "assistant" ? "GridGuard" : "You";
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  body.append(label, paragraph);
  if (trace.length) {
    const traceRoot = document.createElement("div");
    traceRoot.className = "tool-trace";
    const traceLabel = document.createElement("span");
    traceLabel.className = "tool-trace-label";
    traceLabel.textContent = "Data read by the agent";
    traceRoot.append(traceLabel);
    for (const call of trace) {
      const details = document.createElement("details");
      details.className = `tool-call ${call.status === "failed" ? "failed" : ""}`;
      const summary = document.createElement("summary");
      summary.textContent = `${toolLabels[call.tool] || call.tool} · ${call.status === "failed" ? "Could not read" : "Complete"}`;
      const pre = document.createElement("pre");
      pre.textContent = JSON.stringify(call.result, null, 2);
      details.append(summary, pre);
      traceRoot.append(details);
    }
    body.append(traceRoot);
  }
  article.append(avatar, body);
  return article;
}

function appendMessage(role, text, trace = []) {
  messages.append(messageElement(role, text, trace));
  messages.scrollTop = messages.scrollHeight;
}

function showTyping() {
  const article = messageElement("assistant", "Reading the current workflow…");
  article.id = "typing-message";
  article.classList.add("typing");
  messages.append(article);
  messages.scrollTop = messages.scrollHeight;
}

function hideTyping() {
  $("#typing-message")?.remove();
}

function setBusy(value) {
  busy = value;
  syncControls();
}

function syncControls() {
  const contextReady = Boolean(sessionState?.spatial_context);
  const assessmentReady = Boolean(sessionState?.assessment);
  const approved = Boolean(sessionState?.approval);
  const complete = Boolean(sessionState?.last_run?.response_level);
  contextButton.disabled = busy || contextReady;
  assessmentButton.disabled = busy || !contextReady || assessmentReady;
  approvalFields.disabled = busy || !assessmentReady || approved;
  runButton.disabled = busy || !approved || complete;
  resetButton.disabled = busy;
  sendButton.disabled = busy || !aiReady;
  input.disabled = busy || !aiReady;
  document.querySelectorAll("[data-prompt]").forEach((button) => {
    const stageReady = button.dataset.stage === "context" ? contextReady : button.dataset.stage === "assessment" ? assessmentReady : button.dataset.stage === "run" ? complete : true;
    button.disabled = busy || !aiReady || !stageReady;
  });
}

function renderContextData(context) {
  if (!context) {
    $("#context-result").hidden = true;
    $("#metric-buildings").textContent = "—";
    $("#metric-population").textContent = "—";
    $("#metric-fires").textContent = "—";
    return;
  }
  $("#context-result").hidden = false;
  $("#metric-buildings").textContent = number(context.built_environment.building_footprints);
  $("#metric-population").textContent = number(context.social_economic_transport.population_estimate);
  $("#metric-fires").textContent = number(context.historical_fire_context.fires_in_2km_context);
  $("#context-grid").textContent = number(context.target_area.grid_cell_count);
  $("#context-area").textContent = compact(context.built_environment.footprint_area_m2);
  $("#context-volume").textContent = compact(context.built_environment.estimated_volume_m3);
  $("#context-materials").textContent = number(Object.keys(context.built_environment.material_mix_by_area).length);
  $("#context-soils").textContent = context.soil_health.bearing_capacity_kpa.join("–");
  $("#context-value").textContent = `£${compact(context.social_economic_transport.median_property_value_gbp)}`;
  $("#context-access").textContent = number(context.social_economic_transport.mean_accessibility_index, 1);
  $("#context-roads").textContent = number(context.social_economic_transport.road_segments);
  const sourceList = $("#source-list");
  sourceList.textContent = "";
  context.sources.forEach((source) => {
    const item = document.createElement("span");
    item.className = `source ${source.kind === "exercise_input" ? "exercise" : source.kind === "local_input" ? "local" : "published"}`;
    item.textContent = source.name;
    sourceList.append(item);
  });
}

function renderAssessmentData(assessment) {
  if (!assessment) {
    $("#assessment-result").hidden = true;
    $("#metric-score").textContent = "—";
    $("#metric-band").textContent = "waiting for assessment";
    return;
  }
  $("#assessment-result").hidden = false;
  $("#assessment-score").textContent = number(assessment.overall_score, 1);
  $("#assessment-band").textContent = assessment.overall_band;
  $("#priority-cell").textContent = assessment.priority_cells[0].cell_id;
  $("#metric-score").textContent = number(assessment.overall_score, 1);
  $("#metric-band").textContent = assessment.overall_band;
  for (const hazard of ["fire", "flood", "earthquake", "storm"]) {
    const score = assessment.hazard_scores[hazard].mean_score;
    $(`#score-${hazard}`).textContent = number(score, 1);
    $(`#bar-${hazard}`).style.width = `${Math.max(2, score)}%`;
  }
  $("#factor-physical").textContent = number(assessment.physical_vulnerability.mean_score, 1);
  $("#factor-social").textContent = number(assessment.social_vulnerability.mean_score, 1);
  $("#factor-evacuation").textContent = number(assessment.evacuation_resistance.mean_score, 1);
  $("#factor-rescue").textContent = number(assessment.rescue_blind_spots.mean_score, 1);
}

function renderDecision(approval) {
  const result = $("#decision-result");
  if (!approval) {
    approvalForm.hidden = false;
    result.hidden = true;
    return;
  }
  approvalForm.hidden = true;
  result.hidden = false;
  result.textContent = "";
  const title = document.createElement("strong");
  title.textContent = `${approval.approved_by}'s choices are set`;
  const list = document.createElement("div");
  list.className = "decision-chips";
  [
    objectiveLabels[approval.planning_objective],
    assetLabels[approval.priority_asset],
    toleranceLabels[approval.risk_tolerance],
  ].forEach((text) => {
    const chip = document.createElement("span");
    chip.textContent = text;
    list.append(chip);
  });
  result.append(title, list);
}

function addOutputLink(root, href, label) {
  const link = document.createElement("a");
  link.href = href;
  link.target = "_blank";
  link.rel = "noopener";
  link.textContent = `${label} ↗`;
  root.append(link);
}

function renderRun(run) {
  const result = $("#run-result");
  if (!run?.response_level) {
    result.hidden = true;
    $("#top-map-link").href = "/artifacts/dashboard.html";
    return;
  }
  result.hidden = false;
  $("#result-level").textContent = `Level ${run.response_level}`;
  $("#result-routes").textContent = number(run.route_count);
  $("#result-people").textContent = number(run.assigned_people);
  $("#result-resources").textContent = number(run.resource_type_count);
  $("#result-facilities").textContent = number(run.critical_facility_count);
  const base = `/runs/${encodeURIComponent(sessionId)}`;
  $("#top-map-link").href = `${base}/dashboard.html`;
  const links = $("#output-links");
  links.textContent = "";
  addOutputLink(links, `${base}/dashboard.html`, "Interactive map");
  addOutputLink(links, `${base}/action-guide.md`, "Action guide");
  addOutputLink(links, `${base}/response-plan.json`, "Response plan data");
  addOutputLink(links, `${base}/workflow-result.json`, "Full result data");
  addOutputLink(links, `${base}/analysis.gpkg`, "GIS layers");
}

function renderSession(session) {
  sessionState = session;
  sessionId = session.session_id;
  localStorage.setItem("gridguard-session", sessionId);
  $("#session-label").textContent = `session ${sessionId.slice(0, 8)}`;
  const contextReady = Boolean(session.spatial_context);
  const assessmentReady = Boolean(session.assessment);
  const approved = Boolean(session.approval);
  const complete = Boolean(session.last_run?.response_level);

  setFlow("#flow-spatial", contextReady ? "complete" : "active", contextReady ? "Done" : "Start");
  setFlow("#flow-vulnerability", assessmentReady ? "complete" : (contextReady ? "active" : "waiting"), assessmentReady ? "Done" : (contextReady ? "Ready" : "Waiting"));
  setFlow("#flow-decision", approved ? "complete" : (assessmentReady ? "active" : "waiting"), approved ? "Done" : (assessmentReady ? "Ready" : "Waiting"));
  setFlow("#flow-outputs", complete ? "complete" : (approved ? "active" : "waiting"), complete ? "Done" : (approved ? "Ready" : "Waiting"));

  $("#stage-one").classList.toggle("current", !contextReady);
  $("#stage-one").classList.toggle("done", contextReady);
  $("#stage-one-status").textContent = contextReady ? "Complete" : "Ready";
  $("#stage-two").classList.toggle("locked", !contextReady);
  $("#stage-two").classList.toggle("current", contextReady && !assessmentReady);
  $("#stage-two").classList.toggle("done", assessmentReady);
  $("#stage-two-status").textContent = assessmentReady ? "Complete" : (contextReady ? "Ready" : "Waiting");
  $("#stage-three").classList.toggle("locked", !assessmentReady);
  $("#stage-three").classList.toggle("current", assessmentReady && !approved);
  $("#stage-three").classList.toggle("done", approved);
  $("#stage-four").classList.toggle("locked", !approved);
  $("#stage-four").classList.toggle("current", approved && !complete);
  $("#stage-four").classList.toggle("done", complete);
  $("#run-status").textContent = complete ? "Complete" : (approved ? "Ready" : "Waiting");

  renderContextData(session.spatial_context);
  renderAssessmentData(session.assessment);
  renderDecision(session.approval);
  renderRun(session.last_run);
  contextButton.textContent = contextReady ? "1 · Area data ready" : "1 · Prepare area data";
  assessmentButton.textContent = assessmentReady ? "2 · Assessment ready" : "2 · Run the assessment";
  if (complete) runButton.textContent = "4 · Outputs ready";
  syncControls();
}

function renderHealth(health) {
  const pill = $("#provider-status");
  const shortName = health.provider_short_name || health.provider_label || health.provider;
  const modelName = String(health.model || "AI model").split("/").pop();
  aiReady = Boolean(health.api_key_configured);
  pill.classList.remove("pending", "ready", "error");
  $("#setup-key-env").textContent = health.api_key_env || "PROVIDER_API_KEY";
  $("#inference-provider").textContent = shortName;
  if (aiReady) {
    pill.classList.add("ready");
    pill.querySelector("span:last-child").textContent = `${shortName} ready · ${modelName}`;
    setupBanner.hidden = true;
  } else {
    pill.classList.add("error");
    pill.querySelector("span:last-child").textContent = "AI summary offline";
    setupBanner.hidden = false;
  }
  syncControls();
}

async function askAgent(message, showUser = true) {
  if (showUser) appendMessage("user", message);
  showTyping();
  try {
    const response = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, message }),
    });
    hideTyping();
    appendMessage("assistant", response.answer, response.tool_trace || []);
    renderSession(response.session);
  } catch (error) {
    hideTyping();
    const text = friendlyError(error);
    if (showUser || error.status !== 503) appendMessage("assistant", text);
    if (error.status === 503) setupBanner.hidden = false;
  }
}

contextButton.addEventListener("click", async () => {
  if (busy) return;
  setBusy(true);
  contextButton.textContent = "Preparing the area…";
  try {
    const response = await api("/api/workflow/context", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    });
    renderSession(response.session);
    appendMessage("assistant", `Area ready: ${response.context.target_area.grid_cell_count} blocks, ${number(response.context.built_environment.building_footprints)} buildings and ${number(response.context.social_economic_transport.population_estimate)} people.`);
    showToast("Area data is ready.");
    if (aiReady) {
      await askAgent("Call get_spatial_context. Explain how the data retrieval and cleaning step prepared soil, buildings, people, economy and transport for this 1 km area.", false);
    }
  } catch (error) {
    showToast(friendlyError(error), true);
  } finally {
    contextButton.textContent = sessionState?.spatial_context ? "1 · Area data ready" : "1 · Prepare area data";
    setBusy(false);
  }
});

assessmentButton.addEventListener("click", async () => {
  if (busy) return;
  setBusy(true);
  assessmentButton.textContent = "Comparing the risks…";
  try {
    const response = await api("/api/workflow/assess", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    });
    renderSession(response.session);
    const top = response.assessment.priority_cells[0];
    appendMessage("assistant", `Assessment complete: the area score is ${response.assessment.overall_score} (${response.assessment.overall_band}). ${top.cell_id} needs attention first.`);
    showToast("Multi-hazard assessment complete.");
    if (aiReady) {
      await askAgent("Call get_spatial_context and get_multihazard_assessment. Explain the main finding, the four hazard scores, and the first priority block in a short briefing for a non-specialist.", false);
    }
  } catch (error) {
    showToast(friendlyError(error), true);
  } finally {
    assessmentButton.textContent = sessionState?.assessment ? "2 · Assessment ready" : "2 · Run the assessment";
    setBusy(false);
  }
});

approvalForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  setBusy(true);
  try {
    const response = await api("/api/approve", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        reviewer: $("#reviewer-input").value,
        note: $("#approval-note").value,
        acknowledged: $("#approval-ack").checked,
        objective: $("#objective-select").value,
        priority_asset: $("#priority-select").value,
        risk_tolerance: $("#risk-select").value,
      }),
    });
    renderSession(response.session);
    appendMessage("assistant", "Your planning choices are set. The response plan is ready to generate.");
    showToast("Planning choices confirmed.");
  } catch (error) {
    showToast(friendlyError(error), true);
  } finally {
    setBusy(false);
  }
});

runButton.addEventListener("click", async () => {
  if (busy || runButton.disabled) return;
  setBusy(true);
  runButton.textContent = "Creating routes and actions…";
  try {
    const response = await api("/api/workflow/run", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    });
    renderSession(response.session);
    appendMessage("assistant", `Response plan complete: Level ${response.run.response_level}, ${response.run.route_count} routes, ${number(response.run.assigned_people)} people assigned and ${response.run.artifact_count} output files.`);
    showToast("Response plan and result map are ready.");
    if (aiReady) {
      await askAgent("Call get_response_plan and list_evidence_artifacts. Give a short final briefing covering the response level, route assignments, resources, protected places and output links.", false);
    }
  } catch (error) {
    showToast(friendlyError(error), true);
  } finally {
    runButton.textContent = sessionState?.last_run?.response_level ? "4 · Outputs ready" : "4 · Generate outputs";
    setBusy(false);
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (!message || busy) return;
  input.value = "";
  input.style.height = "auto";
  setBusy(true);
  await askAgent(message, true);
  setBusy(false);
  input.focus();
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatForm.requestSubmit();
  }
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
});

document.querySelectorAll("[data-prompt]").forEach((button) => {
  button.addEventListener("click", async () => {
    if (busy) return;
    setBusy(true);
    await askAgent(button.dataset.prompt, true);
    setBusy(false);
  });
});

resetButton.addEventListener("click", async () => {
  if (busy || !window.confirm("Start the four steps again?")) return;
  setBusy(true);
  try {
    const response = await api("/api/reset", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId }),
    });
    messages.querySelectorAll(".message:not(:first-child)").forEach((node) => node.remove());
    approvalForm.reset();
    $("#reviewer-input").value = "Demo Reviewer";
    $("#approval-note").value = "Protect visitors first and keep access to Somerset House clear.";
    contextButton.textContent = "1 · Prepare area data";
    assessmentButton.textContent = "2 · Run the assessment";
    runButton.innerHTML = '<span class="run-button-icon" aria-hidden="true">▶</span>4 · Create response plan';
    renderSession(response.session);
    showToast("New workflow ready.");
  } catch (error) {
    showToast(friendlyError(error), true);
  } finally {
    setBusy(false);
  }
});

async function initialize() {
  try {
    const [health, session] = await Promise.all([
      api("/api/health", { headers: {} }),
      api(`/api/session?session_id=${encodeURIComponent(sessionId)}`, { headers: {} }),
    ]);
    renderHealth(health);
    renderSession(session);
  } catch (error) {
    showToast(friendlyError(error), true);
  }
}

initialize();
