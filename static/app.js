(function () {
  "use strict";

  const TEST_LABEL = "TEST DATA: not a real ruling.";
  const RATE_LIMIT_MESSAGE =
    "The free model limit for today has been reached. Try again after 05:30 IST.";
  const SEPARATE_LINE =
    "These are three separate rulings. They are not combined; the judgment is yours.";
  const HOME_INTRO =
    "The Tribunal puts a hard decision before a panel of language-model agents: four advocates argue the case, two for and two against, and three judges then rule on it separately, each from a different moral framework. Their verdicts and reasons are shown side by side and are never combined, so the final judgment stays with you.";
  const JUDGE_FRAMEWORKS = {
    judge_a_duty: { framework: "Duty and Right", thinker: "Kant" },
    judge_b_harm: { framework: "Harm and Liberty", thinker: "Mill" },
    judge_c_power: { framework: "Power and Responsibility", thinker: "Arendt" },
  };
  const VERSION_CHOICES = [
    { version: 1, label: "One model for all seven" },
    { version: 2, label: "Seven different models" },
  ];
  const VERSION_2_SUBLINE =
    "Each advocate and judge is played by a different model.";

  const appRoot = document.getElementById("app");
  const testStrip = document.getElementById("test-strip");

  const protocolCache = new Map();
  let versionsPromise = null;
  let navToken = 0;
  let pollTimer = null;
  let openPanels = new Set();
  let activeProtocol = null;
  let activeVersions = null;

  class NetworkError extends Error {}

  class ApiError extends Error {
    constructor(status, body) {
      super("Request failed");
      this.status = status;
      this.body = body;
    }
  }

  function h(tag, className, text) {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text !== undefined && text !== null) {
      node.textContent = String(text);
    }
    return node;
  }

  function button(className, label) {
    const node = h("button", className, label);
    node.type = "button";
    return node;
  }

  function versionRadio(version, labelText, checked) {
    const wrapper = h("label", "version-radio");
    const input = h("input");
    input.type = "radio";
    input.name = "run-version";
    input.value = String(version);
    input.checked = checked;
    append(wrapper, input, h("span", null, labelText));
    return { wrapper, input };
  }

  function append(parent, ...children) {
    for (const child of children) {
      if (child === null || child === undefined) {
        continue;
      }
      parent.appendChild(child);
    }
    return parent;
  }

  function clear(node) {
    node.replaceChildren();
  }

  function setBusy(node, busy, label) {
    node.disabled = busy;
    node.textContent = label;
  }

  function isObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  async function fetchJson(url, options) {
    let response;
    try {
      response = await fetch(url, options);
    } catch (err) {
      throw new NetworkError("network");
    }
    let body = null;
    try {
      body = await response.json();
    } catch (err) {
      body = null;
    }
    if (!response.ok) {
      throw new ApiError(response.status, body);
    }
    return body;
  }

  function apiDetail(err) {
    if (err instanceof ApiError) {
      if (err.status === 404) {
        return "This item was not found.";
      }
      if (err.body && typeof err.body.detail === "string") {
        return err.body.detail;
      }
      if (err.status >= 500) {
        return "The server could not complete the request.";
      }
      return "The request could not be completed.";
    }
    return "Something went wrong.";
  }

  function failureBlock(title, detail, rateLimited) {
    const box = h("div", "failure");
    append(box, h("p", "failure-title", title));
    if (detail) {
      append(box, h("p", "failure-reason", detail));
    }
    if (rateLimited) {
      append(box, h("p", "failure-reason rate-limit-message", RATE_LIMIT_MESSAGE));
    }
    return box;
  }

  function retryButton(label, handler) {
    const node = button("button button-secondary", label);
    node.addEventListener("click", handler);
    return node;
  }

  function networkErrorBlock(retry) {
    const box = h("div", "failure network-error");
    append(
      box,
      h("p", "failure-title", "Could not reach the server."),
      h("p", "failure-reason", "Check your connection and try again.")
    );
    append(box, retryButton("Retry", retry));
    return box;
  }

  function errorBlock(err, retry) {
    if (err instanceof NetworkError) {
      return networkErrorBlock(retry);
    }
    const box = failureBlock("Request failed", apiDetail(err), false);
    append(box, retryButton("Retry", retry));
    return box;
  }

  function problemsBlock(problems) {
    const box = h("div", "failure problems");
    append(box, h("p", "failure-title", "Fix and resubmit:"));
    const list = h("ul", "problems-list");
    for (const problem of problems) {
      append(list, h("li", null, String(problem)));
    }
    append(box, list);
    return box;
  }

  function fieldBlock(label, text) {
    const block = h("div", "field");
    append(block, h("p", "field-label", label), h("p", "field-text", text));
    return block;
  }

  function listBlock(label, items) {
    if (!Array.isArray(items) || items.length === 0) {
      return null;
    }
    const block = h("div", "field");
    append(block, h("p", "field-label", label));
    const list = h("ol", "reasons-list");
    for (const item of items) {
      append(list, h("li", null, String(item)));
    }
    append(block, list);
    return block;
  }

  function appendObjection(container, item, objectionLabel) {
    if (!isObject(item)) {
      return;
    }
    if (typeof item.objection === "string" && item.objection.trim()) {
      append(container, fieldBlock(objectionLabel, item.objection));
    }
    if (typeof item.answer === "string" && item.answer.trim()) {
      append(container, fieldBlock("Answer", item.answer));
    }
  }

  function statusWord(status) {
    if (status === "running") {
      return "In progress";
    }
    if (status === "complete") {
      return "Complete";
    }
    if (status === "failed") {
      return "Failed";
    }
    return "Unknown";
  }

  function displayStatus(status) {
    if (status === "waiting") {
      return "waiting";
    }
    if (status === "running") {
      return "running";
    }
    if (status === "done") {
      return "done";
    }
    if (status === "failed") {
      return "failed";
    }
    return "not run";
  }

  function splitJudgeName(name) {
    const marker = " — ";
    if (name.includes(marker)) {
      const parts = name.split(marker);
      return { name: parts[0], framework: parts.slice(1).join(marker) };
    }
    return { name: name, framework: "" };
  }

  function elapsedSeconds(createdAt) {
    if (typeof createdAt !== "string") {
      return null;
    }
    const start = Date.parse(createdAt);
    if (Number.isNaN(start)) {
      return null;
    }
    return Math.max(0, Math.floor((Date.now() - start) / 1000));
  }

  function formatElapsed(seconds) {
    if (seconds < 60) {
      return `${seconds} s`;
    }
    const minutes = Math.floor(seconds / 60);
    const rest = seconds % 60;
    if (minutes < 60) {
      return `${minutes} min ${rest} s`;
    }
    const hours = Math.floor(minutes / 60);
    return `${hours} h ${minutes % 60} min`;
  }

  function formatDate(value) {
    if (typeof value !== "string") {
      return "Date not recorded";
    }
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) {
      return "Date not recorded";
    }
    return date.toLocaleString(undefined, {
      year: "numeric",
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function formatNumber(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      return String(value);
    }
    return "Not recorded";
  }

  function formatTokens(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      return value.toLocaleString("en-US");
    }
    return "Not recorded";
  }

  function formatCost(value) {
    if (typeof value === "number" && Number.isFinite(value)) {
      if (value === 0) {
        return "$0.00 (free models)";
      }
      return `$${value.toFixed(4)}`;
    }
    return "Not recorded";
  }

  function formatTime(value) {
    if (typeof value !== "number" || !Number.isFinite(value)) {
      return "Not recorded";
    }
    if (value < 1000) {
      return `${value} ms`;
    }
    const seconds = value / 1000;
    if (seconds < 60) {
      return `${seconds.toFixed(1)} s`;
    }
    const minutes = Math.floor(seconds / 60);
    return `${minutes} min ${Math.round(seconds % 60)} s`;
  }

  function modelText(agent) {
    if (typeof agent.model_used === "string" && agent.model_used.trim()) {
      return agent.model_used;
    }
    if (agent.status === "not_run") {
      return "Not run";
    }
    if (agent.status === "failed") {
      return "No model recorded";
    }
    if (agent.status === "running" || agent.status === "waiting") {
      return "Not yet called";
    }
    return "Not recorded";
  }

  function versionWord(version) {
    return version === 2 ? "Version 2" : "Version 1";
  }

  function versionLine(version) {
    return version === 2
      ? "Version 2 · seven different models"
      : "Version 1 · one model for all seven";
  }

  function choiceLabel(version) {
    const choice = VERSION_CHOICES.find((item) => item.version === version);
    return choice ? choice.label : VERSION_CHOICES[0].label;
  }

  function versionInfo(versions, version) {
    if (!isObject(versions)) {
      return null;
    }
    const info = versions[String(version)];
    return isObject(info) ? info : null;
  }

  function configuredModel(versions, version, agentId) {
    const info = versionInfo(versions, version);
    const models = info && isObject(info.models) ? info.models : {};
    const model = models[agentId];
    return typeof model === "string" && model.trim() ? model : null;
  }

  function singleModel(versions, version) {
    const info = versionInfo(versions, version);
    const models = info && isObject(info.models) ? info.models : {};
    for (const model of Object.values(models)) {
      if (typeof model === "string" && model.trim()) {
        return model;
      }
    }
    return null;
  }

  function participantModelText(agent, version, versions, inProgress) {
    if (typeof agent.model_used === "string" && agent.model_used.trim()) {
      return `played by ${agent.model_used}`;
    }
    if (
      inProgress &&
      (agent.status === "waiting" || agent.status === "running")
    ) {
      const model = configuredModel(versions, version, agent.agent_id);
      if (model) {
        return `will be played by ${model}`;
      }
    }
    return null;
  }

  function failureDetail(agent, version) {
    const reason =
      agent.failure_reason || "The failure reason was not recorded.";
    if (version === 2) {
      if (typeof agent.model_used === "string" && agent.model_used.trim()) {
        return `Model ${agent.model_used}: ${reason}`;
      }
      return reason;
    }
    return reason;
  }

  function getVersions() {
    if (!versionsPromise) {
      const promise = fetchJson("/api/versions");
      versionsPromise = promise;
      promise.catch(() => {
        if (versionsPromise === promise) {
          versionsPromise = null;
        }
      });
    }
    return versionsPromise;
  }

  function updateStripHeight() {
    if (!testStrip.hidden) {
      document.documentElement.style.setProperty(
        "--strip-height",
        `${testStrip.offsetHeight}px`
      );
    }
  }

  function setTestMode(visible) {
    if (visible) {
      testStrip.textContent = TEST_LABEL;
      testStrip.hidden = false;
      document.body.classList.add("has-test-strip");
      updateStripHeight();
      if (typeof window.requestAnimationFrame === "function") {
        window.requestAnimationFrame(updateStripHeight);
      }
    } else {
      testStrip.hidden = true;
      document.body.classList.remove("has-test-strip");
      document.documentElement.style.removeProperty("--strip-height");
    }
  }

  function getProtocol(runId) {
    if (!protocolCache.has(runId)) {
      const promise = fetchJson(`/api/runs/${runId}/protocol`);
      protocolCache.set(runId, promise);
      promise.catch(() => {
        if (protocolCache.get(runId) === promise) {
          protocolCache.delete(runId);
        }
      });
    }
    return protocolCache.get(runId);
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  function parseRoute() {
    const hash = window.location.hash || "#/";
    if (hash === "" || hash === "#" || hash === "#/") {
      return { name: "home" };
    }
    if (hash === "#/runs") {
      return { name: "runs" };
    }
    const match = hash.match(/^#\/run\/(\d+)$/);
    if (match) {
      return { name: "run", runId: Number(match[1]) };
    }
    return { name: "unknown" };
  }

  function navigate() {
    stopPolling();
    navToken += 1;
    const token = navToken;
    setTestMode(false);
    openPanels = new Set();
    activeProtocol = null;
    activeVersions = null;
    const route = parseRoute();
    window.scrollTo(0, 0);
    if (route.name === "home") {
      document.title = "The Tribunal";
      renderHome(token);
      return;
    }
    if (route.name === "runs") {
      document.title = "Past runs — The Tribunal";
      loadRuns(token);
      return;
    }
    if (route.name === "run") {
      loadRun(route.runId, token);
      return;
    }
    renderNotFound();
  }

  function renderNotFound() {
    stopPolling();
    clear(appRoot);
    const section = h("section", "not-found");
    append(
      section,
      h("h1", "page-title", "Page not found"),
      h("p", null, "That page does not exist.")
    );
    const paragraph = h("p");
    const link = h("a", null, "Return home");
    link.href = "#/";
    append(paragraph, link);
    append(section, paragraph);
    appRoot.appendChild(section);
    document.title = "Page not found — The Tribunal";
  }

  async function handleConflict(container, token) {
    clear(container);
    const box = h("div", "failure conflict");
    append(
      box,
      h("p", "failure-title", "A run is already in progress."),
      h(
        "p",
        "failure-reason",
        "Wait for it to finish before starting another run."
      )
    );
    append(container, box);
    try {
      const runs = await fetchJson("/api/runs");
      if (token !== navToken) {
        return;
      }
      const running = Array.isArray(runs)
        ? runs.find((row) => row && row.status === "running")
        : null;
      if (running) {
        const paragraph = h("p", "conflict-link");
        const link = h("a", null, "Open the run in progress");
        link.href = `#/run/${running.id}`;
        append(paragraph, link);
        append(container, paragraph);
      }
    } catch (err) {
      return;
    }
  }

  function renderHome(token) {
    stopPolling();
    clear(appRoot);

    const section = h("section", "home");
    append(
      section,
      h("h1", "page-title", "The Tribunal"),
      h("p", "home-intro", HOME_INTRO)
    );

    const choicesSlot = h("div", "version-choices");
    append(section, choicesSlot);

    const actions = h("div", "home-actions");
    const ownToggle = button(
      "button button-secondary",
      "Submit your own charge sheet"
    );
    append(actions, ownToggle);
    append(section, actions);

    const notice = h("div", "home-notice");
    append(section, notice);

    const ownSection = h("section", "own-sheet");
    ownSection.hidden = true;
    const form = h("form", "own-form");
    const label = h("label", "field-label", "Charge sheet JSON");
    label.htmlFor = "charge-sheet-json";
    const textarea = h("textarea", "json-input");
    textarea.id = "charge-sheet-json";
    textarea.rows = 18;
    textarea.spellcheck = false;
    textarea.setAttribute("aria-describedby", "charge-sheet-problems");

    const versionFieldset = h("fieldset", "version-radio-field");
    append(versionFieldset, h("legend", "field-label", "Version"));
    const radio1 = versionRadio(1, versionLine(1), true);
    const radio2 = versionRadio(2, versionLine(2), false);
    radio2.input.disabled = true;
    append(versionFieldset, radio1.wrapper, radio2.wrapper);
    const ownVersionReason = h("p", "version-reason");
    ownVersionReason.hidden = true;

    const templateButton = button(
      "button button-secondary",
      "Load the Jon Snow sheet as a template"
    );
    const submit = button("button button-primary", "Validate and run");
    submit.type = "submit";
    const formActions = h("div", "own-form-actions");
    append(formActions, templateButton, submit);
    const problems = h("div", "problems-slot");
    problems.id = "charge-sheet-problems";
    append(form, label, textarea, versionFieldset, ownVersionReason, formActions, problems);
    append(ownSection, h("h2", "section-title", "Your charge sheet"), form);
    append(section, ownSection);

    const past = h("p", "past-link");
    const pastLink = h("a", null, "Past runs");
    pastLink.href = "#/runs";
    append(past, pastLink);
    append(section, past);

    appRoot.appendChild(section);

    let defaultBusy = false;
    let ownBusy = false;
    let templateBusy = false;

    const startDefault = async (version, buttonNode) => {
      if (defaultBusy) {
        return;
      }
      defaultBusy = true;
      clear(notice);
      const label = choiceLabel(version);
      setBusy(buttonNode, true, "Starting…");
      try {
        const result = await fetchJson("/api/runs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ use_default: true, version }),
        });
        if (token !== navToken) {
          return;
        }
        window.location.hash = `#/run/${result.run_id}`;
      } catch (err) {
        if (token !== navToken) {
          return;
        }
        defaultBusy = false;
        setBusy(buttonNode, false, label);
        if (err instanceof NetworkError) {
          clear(notice);
          append(
            notice,
            networkErrorBlock(() => startDefault(version, buttonNode))
          );
        } else if (err instanceof ApiError && err.status === 409) {
          handleConflict(notice, token);
        } else if (err instanceof ApiError && err.status === 422) {
          clear(notice);
          const list =
            err.body && Array.isArray(err.body.problems)
              ? err.body.problems
              : ["The charge sheet could not be validated."];
          append(notice, problemsBlock(list));
        } else {
          clear(notice);
          append(
            notice,
            errorBlock(err, () => startDefault(version, buttonNode))
          );
        }
      }
    };

    const selectedVersion = () => {
      const checked = form.querySelector('input[name="run-version"]:checked');
      return checked && checked.value === "2" ? 2 : 1;
    };

    const submitOwn = async () => {
      if (ownBusy) {
        return;
      }
      clear(problems);
      clear(notice);
      let parsed;
      try {
        parsed = JSON.parse(textarea.value);
      } catch (err) {
        append(
          problems,
          problemsBlock([`The text is not valid JSON: ${err.message}`])
        );
        return;
      }
      const version = selectedVersion();
      ownBusy = true;
      setBusy(submit, true, "Starting…");
      try {
        const result = await fetchJson("/api/runs", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ charge_sheet: parsed, version }),
        });
        if (token !== navToken) {
          return;
        }
        window.location.hash = `#/run/${result.run_id}`;
      } catch (err) {
        if (token !== navToken) {
          return;
        }
        ownBusy = false;
        setBusy(submit, false, "Validate and run");
        if (err instanceof NetworkError) {
          clear(notice);
          append(notice, networkErrorBlock(submitOwn));
        } else if (err instanceof ApiError && err.status === 422) {
          const list =
            err.body && Array.isArray(err.body.problems)
              ? err.body.problems
              : ["The charge sheet could not be validated."];
          clear(problems);
          append(problems, problemsBlock(list));
        } else if (err instanceof ApiError && err.status === 409) {
          handleConflict(notice, token);
        } else {
          clear(notice);
          append(notice, errorBlock(err, submitOwn));
        }
      }
    };

    const loadTemplate = async () => {
      if (templateBusy) {
        return;
      }
      templateBusy = true;
      clear(notice);
      setBusy(templateButton, true, "Loading template…");
      try {
        const sheet = await fetchJson("/api/case/default");
        if (token !== navToken) {
          return;
        }
        templateBusy = false;
        setBusy(
          templateButton,
          false,
          "Load the Jon Snow sheet as a template"
        );
        textarea.value = JSON.stringify(sheet, null, 2);
        clear(problems);
        textarea.focus();
      } catch (err) {
        if (token !== navToken) {
          return;
        }
        templateBusy = false;
        setBusy(
          templateButton,
          false,
          "Load the Jon Snow sheet as a template"
        );
        clear(notice);
        append(
          notice,
          err instanceof NetworkError
            ? networkErrorBlock(loadTemplate)
            : errorBlock(err, loadTemplate)
        );
      }
    };

    const renderVersionChoices = (versions) => {
      clear(choicesSlot);
      for (const choice of VERSION_CHOICES) {
        const info = versionInfo(versions, choice.version);
        const available = info
          ? info.available !== false
          : choice.version === 1;
        const card = h("div", "version-choice");
        const choiceButton = button(
          "button button-primary version-button",
          choice.label
        );
        let subline;
        if (choice.version === 2) {
          subline = VERSION_2_SUBLINE;
        } else {
          const model = singleModel(versions, 1);
          subline = model
            ? `All seven played by ${model}`
            : "One model plays all seven.";
        }
        append(card, choiceButton, h("p", "version-subline", subline));
        if (available) {
          choiceButton.addEventListener("click", () =>
            startDefault(choice.version, choiceButton)
          );
        } else {
          choiceButton.disabled = true;
          append(
            card,
            h(
              "p",
              "version-reason",
              (info && info.reason) || "This version is not available."
            )
          );
        }
        append(choicesSlot, card);
      }
    };

    const applyOwnAvailability = (versions) => {
      const info = versionInfo(versions, 2);
      if (info && info.available === false) {
        radio2.input.disabled = true;
        radio2.input.checked = false;
        radio1.input.checked = true;
        ownVersionReason.textContent =
          info.reason || "Version 2 is not available.";
        ownVersionReason.hidden = false;
      } else if (info) {
        radio2.input.disabled = false;
        ownVersionReason.hidden = true;
      }
    };

    const loadVersions = async () => {
      clear(choicesSlot);
      append(choicesSlot, h("p", "loading", "Loading choices…"));
      try {
        const versions = await getVersions();
        if (token !== navToken) {
          return;
        }
        renderVersionChoices(versions);
        applyOwnAvailability(versions);
      } catch (err) {
        if (token !== navToken) {
          return;
        }
        clear(choicesSlot);
        clear(notice);
        append(
          choicesSlot,
          err instanceof NetworkError
            ? networkErrorBlock(loadVersions)
            : errorBlock(err, loadVersions)
        );
      }
    };

    loadVersions();
    templateButton.addEventListener("click", loadTemplate);
    ownToggle.addEventListener("click", () => {
      ownSection.hidden = false;
      textarea.focus();
    });
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitOwn();
    });
  }

  function buildJudgeColumn(
    agent,
    runStatus,
    anyAdvocateFailed,
    version,
    versions,
    inProgress
  ) {
    const column = h("article", "judge-column");
    const fullName = agent.name || agent.agent_id;
    const split = splitJudgeName(fullName);
    const frameworkInfo = JUDGE_FRAMEWORKS[agent.agent_id];
    const frameworkText = frameworkInfo
      ? `${frameworkInfo.framework} · drawing on ${frameworkInfo.thinker}`
      : split.framework;
    const header = h("header", "judge-header");
    append(header, h("h3", "agent-name", split.name));
    const modelLabel = participantModelText(
      agent,
      version,
      versions,
      inProgress
    );
    if (modelLabel) {
      append(header, h("p", "model-label", modelLabel));
    }
    if (frameworkText) {
      append(header, h("p", "framework", frameworkText));
    }
    if (agent.fallback_used) {
      append(header, h("p", "fallback-mark", "Fallback model used."));
    }
    append(column, header);

    if (agent.status === "done") {
      const output = agent.output;
      if (
        !isObject(output) ||
        typeof output.verdict !== "string" ||
        !output.verdict.trim()
      ) {
        append(
          column,
          failureBlock(
            `${fullName} did not return a validated ruling.`,
            null,
            false
          )
        );
        return column;
      }
      append(column, h("p", "verdict", output.verdict));
      if (typeof output.main_principle === "string") {
        append(column, fieldBlock("Main principle", output.main_principle));
      }
      const reasons = listBlock("Reasons", output.reasons);
      if (reasons) {
        append(column, reasons);
      }
      appendObjection(column, output.strongest_objection, "Strongest objection");
      if (typeof output.doubt === "string") {
        append(column, fieldBlock("Doubt", output.doubt));
      }
      return column;
    }

    if (agent.status === "failed") {
      append(
        column,
        failureBlock(
          `${fullName} failed`,
          failureDetail(agent, version),
          Boolean(agent.rate_limited)
        )
      );
      return column;
    }

    if (agent.status === "not_run") {
      const text = anyAdvocateFailed
        ? "Not run because an advocate failed."
        : "Not run.";
      append(column, h("p", "agent-state", text));
      return column;
    }

    if (agent.status === "running") {
      append(column, h("p", "agent-state", "Running."));
      return column;
    }

    append(column, h("p", "agent-state", "Waiting."));
    return column;
  }

  function buildAdvocateCard(
    agent,
    profile,
    runStatus,
    version,
    versions,
    inProgress
  ) {
    const article = h("article", "advocate-card");
    const displayName =
      profile && typeof profile.name === "string" && profile.name.trim()
        ? profile.name
        : agent.name || agent.agent_id;
    const label = profile && typeof profile.label === "string" ? profile.label : "";

    const header = h("header", "advocate-header");
    append(header, h("h4", "agent-name", displayName));
    const modelLabel = participantModelText(
      agent,
      version,
      versions,
      inProgress
    );
    if (modelLabel) {
      append(header, h("p", "model-label", modelLabel));
    }
    if (label) {
      append(header, h("p", "advocate-label", label));
    }
    if (agent.fallback_used) {
      append(header, h("p", "fallback-mark", "Fallback model used."));
    }
    append(article, header);

    if (agent.status === "done") {
      const output = agent.output;
      if (
        !isObject(output) ||
        typeof output.position !== "string" ||
        !output.position.trim()
      ) {
        append(
          article,
          failureBlock(
            `${displayName} did not return a validated argument.`,
            null,
            false
          )
        );
        return article;
      }
      append(article, h("p", "advocate-position", output.position));

      const details = h("details", "disclosure");
      const key = `advocate:${agent.agent_id}`;
      details.open = openPanels.has(key);
      details.addEventListener("toggle", () => {
        if (details.open) {
          openPanels.add(key);
        } else {
          openPanels.delete(key);
        }
      });
      append(details, h("summary", null, "Points, strongest objection, doubt and closing"));
      const body = h("div", "details-body advocate-details");
      const points = listBlock("Points", output.points);
      if (points) {
        append(body, points);
      }
      appendObjection(body, output.strongest_point_against, "Strongest point against");
      if (typeof output.doubt === "string" && output.doubt.trim()) {
        append(body, fieldBlock("Doubt", output.doubt));
      }
      if (typeof output.closing === "string" && output.closing.trim()) {
        append(body, fieldBlock("Closing", output.closing));
      }
      append(details, body);
      append(article, details);
      return article;
    }

    if (agent.status === "failed") {
      append(
        article,
        failureBlock(
          `${displayName} failed`,
          failureDetail(agent, version),
          Boolean(agent.rate_limited)
        )
      );
      return article;
    }

    if (agent.status === "not_run") {
      const text =
        runStatus === "failed" ? "Not run because the run stopped." : "Not run.";
      append(article, h("p", "agent-state", text));
      return article;
    }

    if (agent.status === "running") {
      append(article, h("p", "agent-state", "Running."));
      return article;
    }

    append(article, h("p", "agent-state", "Waiting."));
    return article;
  }

  function buildSideColumn(
    side,
    heading,
    agents,
    profiles,
    runStatus,
    version,
    versions,
    inProgress
  ) {
    const column = h("section", `advocate-side side-${side}`);
    append(column, h("h3", "side-heading", heading));
    for (const agent of agents) {
      append(
        column,
        buildAdvocateCard(
          agent,
          profiles.get(agent.agent_id),
          runStatus,
          version,
          versions,
          inProgress
        )
      );
    }
    return column;
  }

  function addBudgetRow(list, label, value) {
    append(
      list,
      h("dt", "budget-label", label),
      h("dd", "budget-value", value)
    );
  }

  function buildRunDetails(view) {
    const details = h("details", "run-details disclosure");
    const key = "run-details";
    details.open = openPanels.has(key);
    details.addEventListener("toggle", () => {
      if (details.open) {
        openPanels.add(key);
      } else {
        openPanels.delete(key);
      }
    });
    append(details, h("summary", null, "Run details"));

    const body = h("div", "details-body");
    const agents = Array.isArray(view.agents) ? view.agents : [];
    const modelsList = h("ul", "models-list");
    for (const agent of agents) {
      const row = h("li", "model-row");
      append(
        row,
        h("span", "model-agent", agent.name || agent.agent_id),
        h("span", "model-name", modelText(agent))
      );
      if (agent.fallback_used) {
        append(row, h("span", "fallback-mark", "fallback used"));
      }
      append(modelsList, row);
    }
    append(body, h("h3", "details-heading", "Models used"), modelsList);

    const budget = isObject(view.budget) ? view.budget : {};
    const budgetList = h("dl", "budget-list");
    addBudgetRow(budgetList, "Calls", formatNumber(budget.call_count));
    addBudgetRow(budgetList, "Tokens", formatTokens(budget.total_tokens));
    addBudgetRow(budgetList, "Cost", formatCost(budget.total_cost_usd));
    addBudgetRow(budgetList, "Time", formatTime(budget.total_time_ms));
    append(body, h("h3", "details-heading", "Budget"), budgetList);

    const raw = h("p", "raw-protocol");
    const link = h("a", null, "Open the raw protocol JSON");
    link.href = `/api/runs/${view.id}/protocol`;
    link.target = "_blank";
    link.rel = "noopener";
    append(raw, link);
    append(body, raw);

    append(details, body);
    return details;
  }

  function renderRun(protocol, view, token, versions) {
    setTestMode(Boolean(view.test_mode || protocol.test_mode));
    clear(appRoot);

    const version = view.version === 2 ? 2 : 1;
    const inProgress = view.status === "running";
    const charge = isObject(protocol.charge_sheet) ? protocol.charge_sheet : {};
    const title =
      typeof charge.title === "string" && charge.title.trim()
        ? charge.title
        : typeof protocol.case_id === "string"
        ? protocol.case_id
        : "Run";
    const question = typeof charge.question === "string" ? charge.question : "";
    const agents = Array.isArray(view.agents) ? view.agents : [];
    const anyAdvocateFailed = agents.some(
      (agent) => agent.role === "advocate" && agent.status === "failed"
    );

    const section = h("article", "run-page");
    const header = h("header", "run-header");
    append(header, h("h1", "case-title", title));
    if (question) {
      append(header, h("p", "question", question));
    }
    append(header, h("p", "run-version", versionLine(version)));

    const statusRow = h("div", "run-status-row");
    const statusLine = h("p", "run-status");
    append(
      statusLine,
      h("span", "field-label", "Status: "),
      h("span", `status-word status-${view.status}`, statusWord(view.status))
    );
    if (view.status === "running") {
      const elapsed = elapsedSeconds(protocol.created_at);
      if (elapsed !== null) {
        append(statusLine, h("span", "elapsed", ` · Elapsed: ${formatElapsed(elapsed)}`));
      }
    }
    append(statusRow, statusLine);
    if (
      view.status === "failed" &&
      typeof view.error_summary === "string" &&
      view.error_summary.trim()
    ) {
      append(statusRow, failureBlock("Run failed", view.error_summary, false));
    }
    append(header, statusRow);
    append(section, header);

    if (view.status === "running") {
      const progress = h("section", "agent-progress");
      progress.setAttribute("aria-label", "Agents");
      append(progress, h("h2", "small-heading", "Agents"));
      const list = h("ul", "agent-list");
      for (const agent of agents) {
        const item = h("li", "agent-item");
        const who = h("span", "agent-item-who");
        append(
          who,
          h("span", "agent-item-name", agent.name || agent.agent_id)
        );
        const modelLabel = participantModelText(
          agent,
          version,
          versions,
          inProgress
        );
        if (modelLabel) {
          append(who, h("span", "agent-item-model", modelLabel));
        }
        append(
          item,
          who,
          h(
            "span",
            `agent-item-status state-${agent.status}`,
            displayStatus(agent.status)
          )
        );
        append(list, item);
      }
      append(progress, list);
      append(section, progress);
    }

    append(section, h("p", "rulings-line", SEPARATE_LINE));

    const judgesSection = h("section", "judges-section");
    append(judgesSection, h("h2", "section-title", "The judges"));
    const judgesGrid = h("div", "judges-grid");
    for (const agent of agents.filter((item) => item.role === "judge")) {
      append(
        judgesGrid,
        buildJudgeColumn(
          agent,
          view.status,
          anyAdvocateFailed,
          version,
          versions,
          inProgress
        )
      );
    }
    append(judgesSection, judgesGrid);
    append(section, judgesSection);

    const profiles = new Map();
    if (Array.isArray(charge.advocates)) {
      for (const profile of charge.advocates) {
        if (isObject(profile) && typeof profile.id === "string") {
          profiles.set(profile.id, profile);
        }
      }
    }
    const advocates = agents.filter((item) => item.role === "advocate");
    const sideOf = (agent) => {
      const profile = profiles.get(agent.agent_id);
      return (profile && profile.side) || agent.side;
    };
    const defence = advocates.filter((agent) => sideOf(agent) === "defence");
    const prosecution = advocates.filter(
      (agent) => sideOf(agent) === "prosecution"
    );

    const advocatesSection = h("section", "advocates-section");
    append(advocatesSection, h("h2", "section-title", "The advocates"));
    const advocatesGrid = h("div", "advocates-grid");
    append(
      advocatesGrid,
      buildSideColumn(
        "defence",
        "Defence",
        defence,
        profiles,
        view.status,
        version,
        versions,
        inProgress
      ),
      buildSideColumn(
        "prosecution",
        "Prosecution",
        prosecution,
        profiles,
        view.status,
        version,
        versions,
        inProgress
      )
    );
    append(advocatesSection, advocatesGrid);
    append(section, advocatesSection);

    append(section, buildRunDetails(view));
    appRoot.appendChild(section);

    if (token !== navToken) {
      return;
    }
  }

  function schedulePoll(runId, token) {
    stopPolling();
    pollTimer = setTimeout(async () => {
      pollTimer = null;
      if (token !== navToken) {
        return;
      }
      try {
        const view = await fetchJson(`/api/runs/${runId}`);
        if (token !== navToken) {
          return;
        }
        if (!activeProtocol) {
          return;
        }
        renderRun(activeProtocol, view, token, activeVersions);
        if (view.status === "running") {
          schedulePoll(runId, token);
        }
      } catch (err) {
        if (token !== navToken) {
          return;
        }
        const retry = () => loadRun(runId, token);
        const block =
          err instanceof NetworkError
            ? networkErrorBlock(retry)
            : errorBlock(err, retry);
        block.classList.add("poll-error");
        if (appRoot.firstChild) {
          appRoot.insertBefore(block, appRoot.firstChild);
        } else {
          append(appRoot, block);
        }
      }
    }, 3000);
  }

  async function loadRun(runId, token) {
    stopPolling();
    clear(appRoot);
    append(appRoot, h("p", "loading", "Loading the run…"));
    try {
      const [protocol, view, versions] = await Promise.all([
        getProtocol(runId),
        fetchJson(`/api/runs/${runId}`),
        getVersions().catch(() => null),
      ]);
      if (token !== navToken) {
        return;
      }
      activeProtocol = protocol;
      activeVersions = versions;
      renderRun(protocol, view, token, versions);
      if (view.status === "running") {
        schedulePoll(runId, token);
      }
    } catch (err) {
      if (token !== navToken) {
        return;
      }
      clear(appRoot);
      if (err instanceof ApiError && err.status === 404) {
        const box = failureBlock(
          "Run not found.",
          `Run ${runId} does not exist.`,
          false
        );
        const paragraph = h("p", "conflict-link");
        const link = h("a", null, "Back to past runs");
        link.href = "#/runs";
        append(paragraph, link);
        append(box, paragraph);
        append(appRoot, box);
        return;
      }
      const retry = () => loadRun(runId, token);
      append(
        appRoot,
        err instanceof NetworkError
          ? networkErrorBlock(retry)
          : errorBlock(err, retry)
      );
    }
  }

  function buildRunRow(row) {
    const item = h("li", "run-row");
    const link = h("a", "run-link");
    link.href = `#/run/${row.id}`;
    append(
      link,
      h("span", "run-date", formatDate(row.created_at)),
      h(
        "span",
        "run-case",
        typeof row.case_id === "string" ? row.case_id : "Case not recorded"
      ),
      h("span", "run-version", versionWord(row.version)),
      h(
        "span",
        `run-status-word status-${row.status}`,
        statusWord(row.status)
      )
    );
    append(
      link,
      row.test_mode
        ? h("span", "test-marker", "TEST DATA")
        : h("span", "test-marker-empty")
    );
    append(item, link);
    return item;
  }

  async function loadRuns(token) {
    stopPolling();
    clear(appRoot);
    const section = h("section", "runs-view");
    append(section, h("h1", "page-title", "Past runs"));
    const content = h("div", "runs-content");
    append(content, h("p", "loading", "Loading runs…"));
    append(section, content);
    append(appRoot, section);
    try {
      const rows = await fetchJson("/api/runs");
      if (token !== navToken) {
        return;
      }
      clear(content);
      if (!Array.isArray(rows) || rows.length === 0) {
        append(content, h("p", "empty-state", "No runs yet"));
        return;
      }
      const list = h("ol", "runs-list");
      for (const row of rows) {
        append(list, buildRunRow(row));
      }
      append(content, list);
    } catch (err) {
      if (token !== navToken) {
        return;
      }
      clear(content);
      const retry = () => loadRuns(token);
      append(
        content,
        err instanceof NetworkError
          ? networkErrorBlock(retry)
          : errorBlock(err, retry)
      );
    }
  }

  window.addEventListener("hashchange", navigate);
  window.addEventListener("resize", updateStripHeight);
  navigate();
})();
