(() => {
  "use strict";

  const strings = window.TUTOR_STRINGS;
  const root = document.getElementById("app");
  const state = {
    code: "",
    mode: "adaptive",
    diagnosticItems: [],
    diagnosticResult: null,
    exercise: null,
    feedback: null,
    topics: [],
    mastery: {},
    loading: false,
    error: ""
  };

  document.title = strings.title;

  function element(tag, className = "", text = "") {
    const node = document.createElement(tag);
    if (className) {
      node.className = className;
    }
    if (text) {
      node.textContent = text;
    }
    return node;
  }

  function button(text, action, className = "") {
    const node = element("button", className, text);
    node.type = "button";
    node.addEventListener("click", action);
    return node;
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      }
    });
    const data = response.status === 204 ? null : await response.json();
    if (!response.ok) {
      throw new Error(strings.requestError);
    }
    return data;
  }

  function modeLabel(mode) {
    return mode === "fixed" ? strings.fixedMode : strings.adaptiveMode;
  }

  function renderFrame(title, includeNavigation = true) {
    root.replaceChildren();
    const shell = element("div", "shell");
    shell.append(element("div", "demo-banner", strings.demoBanner));

    const header = element("header", "site-header");
    header.append(element("h1", "", title));
    if (state.code) {
      const modeControl = element("div", "mode-control");
      const label = element("label", "", strings.modeLabel);
      const select = element("select");
      select.setAttribute("aria-label", strings.modeLabel);
      for (const [value, labelText] of [
        ["adaptive", strings.adaptiveMode],
        ["fixed", strings.fixedMode]
      ]) {
        const option = element("option", "", labelText);
        option.value = value;
        select.append(option);
      }
      select.value = state.mode;
      label.append(select);
      const modeStatus = element("span", "mode-status");
      modeStatus.setAttribute("role", "status");
      select.addEventListener("change", () => {
        changeMode(select.value, select, modeStatus);
      });
      modeControl.append(label, modeStatus);
      header.append(modeControl);
    }
    shell.append(header);

    if (state.error) {
      shell.append(element("p", "error", state.error));
      state.error = "";
    }
    if (state.code && includeNavigation) {
      const toolbar = element("div", "toolbar");
      const nav = element("nav");
      nav.setAttribute("aria-label", strings.title);
      nav.append(
        button(strings.practiceNav, loadPractice, "secondary"),
        button(strings.masteryNav, loadMastery, "secondary")
      );
      toolbar.append(nav);
      shell.append(toolbar);
    }

    const content = element("section", "screen-content");
    content.setAttribute("aria-live", "polite");
    shell.append(content);
    root.append(shell);
    return content;
  }

  function appendExerciseContent(container, exercise) {
    if (exercise.instruction) {
      container.append(
        element("h3", "", strings.instructionLabel),
        element("p", "exercise-text", exercise.instruction)
      );
    }
    if (exercise.sentence) {
      container.append(
        element("h3", "", strings.sentenceLabel),
        element("p", "exercise-text", exercise.sentence)
      );
    }
    if (exercise.question) {
      container.append(
        element("h3", "", strings.questionLabel),
        element("p", "exercise-text", exercise.question)
      );
    }
  }

  function appendChoices(container, exercise, answerInput) {
    if (!Array.isArray(exercise.choices) || !answerInput) {
      return;
    }
    const label = element("h3", "", strings.choicesLabel);
    const choices = element("div", "choice-list");
    for (const choice of exercise.choices) {
      choices.append(
        button(
          choice,
          () => {
            answerInput.value = choice;
            answerInput.focus();
          },
          "choice"
        )
      );
    }
    container.append(label, choices);
  }

  function createAnswerInput(exerciseId, diagnostic = false) {
    const wrapper = element("div", "field");
    const input = element("input");
    input.type = "text";
    input.autocomplete = "off";
    input.maxLength = 10000;
    input.placeholder = strings.answerPlaceholder;
    input.setAttribute("aria-label", strings.answerLabel);
    input.dataset.answerId = exerciseId;
    const label = element("label", "", strings.answerLabel);
    label.htmlFor = `answer-${exerciseId}`;
    input.id = `answer-${exerciseId}`;
    wrapper.append(label, input);
    if (!diagnostic) {
      wrapper.append(element("p", "hint", strings.fullSentenceHint));
    }
    return { wrapper, input };
  }

  function renderLogin() {
    const content = renderFrame(strings.loginTitle, false);
    const form = element("form", "card stack");
    const codeField = element("div", "field");
    const codeLabel = element("label", "", strings.studentCodeLabel);
    const codeInput = element("input");
    codeInput.id = "student-code";
    codeInput.type = "text";
    codeInput.autocomplete = "off";
    codeInput.maxLength = 64;
    codeInput.required = true;
    codeInput.placeholder = strings.studentCodePlaceholder;
    codeLabel.htmlFor = codeInput.id;
    codeField.append(codeLabel, codeInput, element("p", "hint", strings.studentCodeHint));

    const modeField = element("div", "field");
    const modeLabelNode = element("label", "", strings.modeLabel);
    const modeSelect = element("select");
    modeSelect.id = "login-mode";
    modeLabelNode.htmlFor = modeSelect.id;
    for (const [value, labelText] of [
      ["adaptive", strings.adaptiveMode],
      ["fixed", strings.fixedMode]
    ]) {
      const option = element("option", "", labelText);
      option.value = value;
      modeSelect.append(option);
    }
    modeSelect.value = state.mode;
    modeField.append(modeLabelNode, modeSelect);

    const submit = element("button", "", strings.continueButton);
    submit.type = "submit";
    form.append(codeField, modeField, submit);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const code = codeInput.value.trim();
      if (!code) {
        state.error = strings.codeRequired;
        renderLogin();
        return;
      }
      state.code = code;
      state.mode = modeSelect.value;
      state.error = "";
      state.loading = true;
      renderLoading(strings.diagnosticTitle);
      try {
        await api(`/students/${encodeURIComponent(state.code)}/mode`, {
          method: "PUT",
          body: JSON.stringify({ mode: state.mode })
        });
        state.diagnosticItems = await api("/diagnostic/items?per_topic=1&seed=0");
        state.loading = false;
        renderDiagnostic();
      } catch {
        state.loading = false;
        state.error = strings.requestError;
        state.code = "";
        renderLogin();
      }
    });
    content.append(form);
  }

  function renderLoading(title) {
    const content = renderFrame(title);
    content.append(element("p", "card", strings.loading));
  }

  function renderDiagnostic() {
    const content = renderFrame(strings.diagnosticTitle);
    content.append(element("p", "muted", strings.diagnosticDescription));
    const form = element("form", "stack");
    for (const exercise of state.diagnosticItems) {
      const card = element("article", "card");
      appendExerciseContent(card, exercise);
      const answerField = createAnswerInput(exercise.id, true);
      appendChoices(card, exercise, answerField.input);
      card.append(answerField.wrapper);
      form.append(card);
    }
    const actions = element("div", "actions screen-footer");
    const submit = element("button", "", strings.diagnosticSubmit);
    submit.type = "submit";
    actions.append(
      submit,
      button(strings.skipDiagnostic, loadPractice, "secondary")
    );
    form.append(actions);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const answers = {};
      for (const input of form.querySelectorAll("[data-answer-id]")) {
        if (input.value.trim()) {
          answers[input.dataset.answerId] = input.value;
        }
      }
      if (Object.keys(answers).length === 0) {
        state.error = strings.answerAtLeastOne;
        renderDiagnostic();
        return;
      }
      state.loading = true;
      renderLoading(strings.diagnosticTitle);
      try {
        state.diagnosticResult = await api(
          `/students/${encodeURIComponent(state.code)}/diagnostic`,
          {
            method: "POST",
            body: JSON.stringify({ answers })
          }
        );
        state.loading = false;
        renderDiagnosticComplete();
      } catch {
        state.loading = false;
        state.error = strings.requestError;
        renderDiagnostic();
      }
    });
    content.append(form);
  }

  function displayStatus(status) {
    if (status === "correct") {
      return strings.statusCorrect;
    }
    if (status === "incorrect") {
      return strings.statusIncorrect;
    }
    return strings.statusUnclassified;
  }

  function renderDiagnosticComplete() {
    const content = renderFrame(strings.diagnosticTitle);
    content.append(element("p", "notice", strings.diagnosticDone));
    const result = state.diagnosticResult;
    if (result && Array.isArray(result.results)) {
      const list = element("ul", "card");
      for (const item of result.results) {
        list.append(element("li", "", displayStatus(item.status)));
      }
      content.append(list);
    }
    content.append(
      button(strings.diagnosticContinue, loadPractice),
      button(strings.showMastery, loadMastery, "secondary")
    );
  }

  async function loadPractice() {
    if (!state.code) {
      renderLogin();
      return;
    }
    state.exercise = null;
    state.loading = true;
    renderPractice();
    try {
      const response = await api(
        `/students/${encodeURIComponent(state.code)}/next`
      );
      state.exercise = response.exercise;
      state.mode = response.mode;
      state.loading = false;
      renderPractice();
    } catch {
      state.loading = false;
      state.error = strings.requestError;
      renderPractice();
    }
  }

  function renderPractice() {
    const content = renderFrame(strings.practiceTitle);
    if (state.loading) {
      content.append(element("p", "card", strings.loading));
      return;
    }
    if (!state.exercise) {
      content.append(element("p", "card", strings.allComplete));
      content.append(button(strings.showMastery, loadMastery, "secondary"));
      return;
    }
    const exercise = state.exercise;
    const form = element("form", "card stack");
    appendExerciseContent(form, exercise);
    const answerField = createAnswerInput(exercise.id);
    appendChoices(form, exercise, answerField.input);
    form.append(answerField.wrapper);
    const submit = element("button", "", strings.submitAnswer);
    submit.type = "submit";
    form.append(submit);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      state.loading = true;
      renderLoading(strings.practiceTitle);
      try {
        state.feedback = await api(
          `/students/${encodeURIComponent(state.code)}/answers`,
          {
            method: "POST",
            body: JSON.stringify({
              exercise_id: exercise.id,
              answer: answerField.input.value
            })
          }
        );
        state.loading = false;
        renderFeedback();
      } catch {
        state.loading = false;
        state.error = strings.requestError;
        renderPractice();
      }
    });
    content.append(form);
  }

  function renderFeedback() {
    const content = renderFrame(strings.practiceTitle);
    const result = state.feedback;
    const diagnosis = result.diagnosis;
    const card = element("article", "card stack");
    card.append(
      element("h2", "", strings.statusLabel),
      element("p", "notice", displayStatus(diagnosis.status))
    );
    const category = diagnosis.category
      ? strings.categories[diagnosis.category] || strings.unknownCategory
      : diagnosis.status === "correct"
        ? strings.noCategory
        : strings.unknownCategory;
    card.append(
      element("h3", "", strings.categoryLabel),
      element("p", "", category)
    );
    if (diagnosis.explanation) {
      card.append(
        element("h3", "", strings.explanationLabel),
        element("p", "exercise-text", diagnosis.explanation)
      );
    }
    const metrics = element("div", "metrics");
    metrics.append(
      masteryMetric(strings.masteryBeforeLabel, result.mastery_before),
      masteryMetric(strings.masteryAfterLabel, result.mastery_after)
    );
    card.append(metrics);
    content.append(card);
    const actions = element("div", "actions");
    actions.append(
      button(strings.nextExercise, loadPractice),
      button(strings.showMastery, loadMastery, "secondary")
    );
    content.append(actions);
  }

  function masteryMetric(label, value) {
    const metric = element("div", "metric");
    metric.append(
      element("strong", "", label),
      element("span", "", `${Math.round(Number(value) * 100)}%`)
    );
    return metric;
  }

  async function loadMastery() {
    if (!state.code) {
      renderLogin();
      return;
    }
    state.loading = true;
    renderMastery();
    try {
      const [masteryResponse, topics] = await Promise.all([
        api(`/students/${encodeURIComponent(state.code)}/mastery`),
        api("/topics")
      ]);
      state.mastery = masteryResponse.mastery;
      state.mode = masteryResponse.mode;
      state.topics = topics;
      state.loading = false;
      renderMastery();
    } catch {
      state.loading = false;
      state.error = strings.requestError;
      renderMastery();
    }
  }

  function renderMastery() {
    const content = renderFrame(strings.masteryTitle);
    if (state.loading) {
      content.append(element("p", "card", strings.loading));
      return;
    }
    const legend = element("p", "unlock-legend");
    legend.append(element("span", "unlock-swatch"), element("span", "", strings.unlockLabel));
    content.append(legend);

    const list = element("div", "card mastery-list");
    for (const topic of state.topics) {
      const value = Number(state.mastery[String(topic.id)] || 0);
      const row = element("div", "mastery-row");
      const name = element(
        "span",
        "mastery-name",
        `${strings.topicPrefix} ${topic.id}: ${topic.name_ky}`
      );
      const track = element("div", "mastery-track");
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-label", `${strings.masteryValue}: ${topic.name_ky}`);
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", "1");
      track.setAttribute("aria-valuenow", String(value));
      const fill = element("div", "mastery-fill");
      fill.style.width = `${Math.max(0, Math.min(1, value)) * 100}%`;
      const marker = element("span", "unlock-line");
      marker.setAttribute("aria-hidden", "true");
      track.append(fill, marker);
      const percentage = element(
        "span",
        "mastery-value",
        `${Math.round(value * 100)}%`
      );
      row.append(name, track, percentage);
      list.append(row);
    }
    content.append(list);
  }

  async function changeMode(mode, select, status) {
    if (!state.code || mode === state.mode) {
      return;
    }
    try {
      const result = await api(
        `/students/${encodeURIComponent(state.code)}/mode`,
        {
          method: "PUT",
          body: JSON.stringify({ mode })
        }
      );
      state.mode = result.mode;
      status.className = "notice mode-status";
      status.textContent = strings.modeSaved;
    } catch {
      select.value = state.mode;
      status.className = "error mode-status";
      status.textContent = strings.modeError;
    }
  }

  renderLogin();
})();
