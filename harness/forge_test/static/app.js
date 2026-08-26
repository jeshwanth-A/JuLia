/* forge_test page. Classic script — window global, no require/module. */
(function (global) {
  "use strict";

  var PREFERRED = "cp/gemini-3.7-flash-high";

  var state = {
    view: "node",
    showNodes: true,
    preferredModel: PREFERRED,
    optionsOpen: false,
    modelMenuOpen: false,
    modelIndex: 0,
    models: [],
    selectedModel: PREFERRED,
    selectedNodeId: "",
    layout: { nodes: [], edges: [], width: 0, height: 0 },
    selected: { agent_id: "forge", engine_id: "opencode" },
    lastAsk: null,
    applied: null,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function escapeText(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function formatValue(value) {
    if (value == null) return "";
    if (typeof value === "string") return value;
    try {
      return JSON.stringify(value, null, 2);
    } catch (err) {
      return String(value);
    }
  }

  function setView(next) {
    state.view = next === "response" ? "response" : "node";
    applyWorkbench();
    if (state.showNodes) resizeAndDraw();
  }

  function applyWorkbench() {
    var app = $("app");
    var showNodes = state.showNodes;
    if (app) app.classList.toggle("nodes-hidden", !showNodes);
    $("node-view").hidden = !showNodes;
    $("response-view").hidden = false;
    $("show-nodes").checked = showNodes;
  }

  function setOptionsOpen(open) {
    state.optionsOpen = Boolean(open);
    var btn = $("options-btn");
    if (btn) btn.setAttribute("aria-expanded", "true");
  }

  function currentThinking() {
    return $("thinking-select").value || "high";
  }

  function setThinking(value) {
    var token = value || "high";
    $("thinking-select").value = token;
    $("options-thinking-select").value = token;
  }

  function toggleFromUi() {
    setView(global.ForgeViews.toggleView(state.view === "response" ? "response" : "node"));
  }

  function fillSelect(select, items, selectedId, fallbackId, fallbackTitle) {
    var seen = {};
    select.innerHTML = "";
    function add(id, title) {
      if (!id || seen[id]) return;
      seen[id] = true;
      var opt = document.createElement("option");
      opt.value = id;
      opt.textContent = title || id;
      if (id === selectedId) opt.selected = true;
      select.appendChild(opt);
    }
    add(fallbackId, fallbackTitle);
    (items || []).forEach(function (item) {
      add(item.id, item.title || item.id);
    });
    if (selectedId && !seen[selectedId]) add(selectedId, selectedId);
    select.value = selectedId || fallbackId;
  }

  function renderStatus(snap) {
    var el = $("stack-status");
    var agent = (snap.statuses && snap.statuses.agent) || {};
    var engine = (snap.statuses && snap.statuses.engine) || {};
    el.innerHTML =
      '<span class="' +
      (agent.ok ? "ok" : "down") +
      '">agent ' +
      (agent.ok ? "up" : "down") +
      "</span> · " +
      '<span class="' +
      (engine.ok ? "ok" : "down") +
      '">engine ' +
      (engine.ok ? "up" : "down") +
      "</span>";
  }

  function renderTranscript(messages) {
    var box = $("transcript");
    box.innerHTML = "";
    (messages || []).forEach(function (msg) {
      var div = document.createElement("div");
      div.className = "bubble bubble-" + (msg.role === "user" ? "user" : "assistant");
      div.textContent = msg.text || "";
      box.appendChild(div);
    });
    box.scrollTop = box.scrollHeight;
  }

  function renderAsks(asks) {
    var box = $("ask-list");
    var others = (asks || []).filter(function (ask) {
      return ask && ask.kind && ask.kind !== "public_text" && ask.kind !== "done";
    });
    if (!others.length) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    box.hidden = false;
    box.innerHTML = others
      .map(function (ask) {
        return '<span class="ask-chip">' + escapeText(ask.kind + (ask.name ? " · " + ask.name : "")) + "</span>";
      })
      .join("");
  }

  function nodeMail(nodeId) {
    var rows = (state.applied && state.applied.activations) || [];
    var out = [];
    rows.forEach(function (item, index) {
      var src = item.from || "";
      var dest = item.to || "";
      if (src !== nodeId && dest !== nodeId) return;
      out.push({
        index: index + 1,
        dir: src === nodeId ? "out" : "in",
        op: item.op || "",
        from: src,
        to: dest,
        text: item.text || "",
      });
    });
    return out;
  }

  function showNodeDetail(node) {
    var overlay = $("node-overlay");
    var panel = $("node-detail");
    var body = $("node-detail-body");
    var mail = $("node-mail");
    if (!node) {
      state.selectedNodeId = "";
      if (overlay) overlay.hidden = true;
      if (panel) panel.hidden = true;
      return;
    }
    state.selectedNodeId = node.id || "";
    if (overlay) overlay.hidden = false;
    if (panel) panel.hidden = false;
    var fields = node.fields || node;
    var ident = fields.id || node.id || "";
    if ($("overlay-code")) $("overlay-code").textContent = ident;
    if ($("overlay-role")) $("overlay-role").textContent = fields.role || node.role || "";
    var keys = ["status", "heading", "summary", "model_token", "boss_id"];
    var html = "";
    html += "<dt>id</dt><dd>" + escapeText(ident) + "</dd>";
    keys.forEach(function (key) {
      var value = fields[key] != null ? fields[key] : node[key];
      if (value == null || value === "") return;
      html += "<dt>" + escapeText(key) + "</dt><dd>" + escapeText(formatValue(value)) + "</dd>";
    });
    if (body) body.innerHTML = html;
    if (!mail) return;
    var items = nodeMail(ident);
    if (!items.length) {
      mail.innerHTML = '<li class="activation-empty">No letters to or from this node yet.</li>';
      return;
    }
    mail.innerHTML = items
      .map(function (item) {
        var peer = item.dir === "out" ? item.to || "—" : item.from || "—";
        var label = item.dir === "out" ? "out" : "in";
        return (
          '<li class="mail-item is-' +
          item.dir +
          '"><span class="mail-dir">' +
          label +
          '</span><div><div class="mail-meta">' +
          item.index +
          " · " +
          escapeText(item.op || "note") +
          " · " +
          escapeText(peer) +
          '</div><div class="mail-body">' +
          escapeText(item.text) +
          "</div></div></li>"
        );
      })
      .join("");
  }

  function paneSize() {
    var pane = $("graph-pane");
    return {
      width: Math.max(pane.clientWidth, 160),
      height: Math.max(pane.clientHeight, 160),
    };
  }

  function syncCanvasSize() {
    var canvas = $("graph-canvas");
    var pane = $("graph-pane");
    var size = paneSize();
    if (canvas.width !== size.width) canvas.width = size.width;
    if (canvas.height !== size.height) canvas.height = size.height;
    canvas.style.width = pane.clientWidth + "px";
    canvas.style.height = pane.clientHeight + "px";
    return size;
  }

  function paintTree() {
    var size = syncCanvasSize();
    if (state.applied && state.applied.nodes && state.applied.nodes.length) {
      state.layout = global.ForgeGraph.layoutGraph(state.applied.nodes, size.width, size.height);
    } else if (state.layout && state.layout.nodes && state.layout.nodes.length) {
      state.layout = global.ForgeGraph.layoutGraph(
        state.layout.nodes.map(function (n) {
          return n.fields || n;
        }),
        size.width,
        size.height
      );
    } else {
      state.layout = { nodes: [], edges: [], width: size.width, height: size.height };
    }
    global.ForgeGraph.drawGraph($("graph-canvas"), state.layout);
    global.ForgeGraph.renderBoard($("graph-pane"), state.layout, state.selectedNodeId, function (node) {
      showNodeDetail(node);
      paintTree();
    });
  }

  function resizeAndDraw() {
    paintTree();
  }

  function renderActivations(rows) {
    var list = $("activation-list");
    var items = rows || [];
    if (!items.length) {
      list.innerHTML = '<li class="activation-empty">Every create, letter, up, and stop, in order.</li>';
      return;
    }
    list.innerHTML = items
      .map(function (item, index) {
        var src = item.from || "?";
        var op = item.op || "";
        var dest = item.to ? " → " + item.to : "";
        var text = item.text ? String(item.text).slice(0, 220) : "";
        return (
          '<li class="activation-item activation-' +
          escapeText(op) +
          '"><span class="activation-op">' +
          (index + 1) +
          " " +
          escapeText(op) +
          "</span> " +
          escapeText(src + dest) +
          (text ? '<span class="activation-text">' + escapeText(text) + "</span>" : "") +
          "</li>"
        );
      })
      .join("");
    list.scrollTop = list.scrollHeight;
  }

  function applyAskPayload(ask, session) {
    state.lastAsk = ask;
    var applied = global.ForgeLetter.applyAsk(ask);
    if (
      session &&
      session.applied &&
      session.applied.nodes &&
      session.applied.nodes.length &&
      !(applied.nodes && applied.nodes.length)
    ) {
      applied = session.applied;
    }
    state.applied = applied;
    renderAsks(state.applied.asks);
    renderActivations(state.applied.activations);
    $("runtime-meta").textContent =
      (state.applied.mode || "god") +
      " · " +
      ((state.applied.nodes && state.applied.nodes.length) || 0) +
      " nodes · " +
      (state.applied.runtime_id || "no runtime");
    if (session && session.messages) renderTranscript(session.messages);
    setBusy(false);
    if (state.showNodes) paintTree();
    return state.applied;
  }

  function applyFixture(ask) {
    if (!ask.runtime) {
      ask = {
        schema: "host_letter_v1",
        direction: "ask",
        runtime_id: "rt_fixture",
        runtime: { status: "running", mode: "god", nodes: ask.nodes || [] },
        asks: [{ kind: "public_text", text: ask.public_text || "fixture" }],
        public_text: ask.public_text || "fixture",
      };
    }
    renderTranscript([
      { role: "user", text: "fixture" },
      { role: "assistant", text: ask.public_text || "fixture" },
    ]);
    var applied = applyAskPayload(ask, null);
    setView("node");
    paintTree();
    return applied;
  }

  function modelLabel(item) {
    if (!item) return "";
    if (item.name && item.name !== item.id) return item.name;
    return String(item.id || "").split("/").pop();
  }

  function filteredModels(query) {
    var q = String(query || "").trim().toLowerCase();
    if (!q) return state.models.slice(0, 40);
    return state.models.filter(function (item) {
      var hay = ((item.id || "") + " " + (item.name || "") + " " + (item.provider || "")).toLowerCase();
      return hay.indexOf(q) !== -1;
    }).slice(0, 40);
  }

  function syncModelSelect(id) {
    var select = $("model-select");
    var exists = Array.prototype.some.call(select.options, function (opt) {
      return opt.value === id;
    });
    if (!exists && id) {
      var opt = document.createElement("option");
      opt.value = id;
      opt.textContent = id;
      select.appendChild(opt);
    }
    select.value = id;
    state.selectedModel = id;
  }

  function chooseModel(id, name) {
    syncModelSelect(id);
    $("model-search").value = name || id;
    setModelMenu(false);
  }

  function setModelMenu(open) {
    state.modelMenuOpen = Boolean(open);
    $("model-search").setAttribute("aria-expanded", state.modelMenuOpen ? "true" : "false");
    renderModelMenu();
  }

  function renderModelMenu() {
    var menu = $("model-menu");
    if (!state.modelMenuOpen) {
      menu.hidden = true;
      menu.innerHTML = "";
      return;
    }
    var rows = filteredModels($("model-search").value);
    if (!rows.length) {
      menu.hidden = false;
      menu.innerHTML = '<div class="activation-empty">No models match.</div>';
      return;
    }
    if (state.modelIndex >= rows.length) state.modelIndex = 0;
    menu.hidden = false;
    menu.innerHTML = rows
      .map(function (item, index) {
        return (
          '<button type="button" class="model-option' +
          (index === state.modelIndex ? " is-active" : "") +
          '" data-id="' +
          escapeText(item.id) +
          '" role="option"><span class="model-option-name">' +
          escapeText(modelLabel(item)) +
          '</span><span class="model-option-id">' +
          escapeText(item.id) +
          (item.provider ? " · " + escapeText(item.provider) : "") +
          "</span></button>"
        );
      })
      .join("");
    Array.prototype.forEach.call(menu.querySelectorAll(".model-option"), function (btn) {
      btn.addEventListener("click", function () {
        chooseModel(btn.getAttribute("data-id"), btn.querySelector(".model-option-name").textContent);
      });
    });
  }

  function rebuildModelSelect(models) {
    var select = $("model-select");
    select.innerHTML = "";
    models.forEach(function (item) {
      var opt = document.createElement("option");
      opt.value = item.id;
      opt.textContent = item.name && item.name !== item.id ? item.name + " · " + item.id : item.id;
      select.appendChild(opt);
    });
    if (state.selectedModel) syncModelSelect(state.selectedModel);
  }

  async function loadModels() {
    var search = $("model-search");
    try {
      var res = await fetch("/v1/models");
      var data = await res.json();
      var models = Array.isArray(data.models) ? data.models : [];
      state.models = models
        .map(function (item) {
          if (typeof item === "string") return { id: item, name: item, provider: "" };
          var id = item.id || item.modelID;
          if (!id) return null;
          return { id: id, name: item.name || id, provider: item.provider || "" };
        })
        .filter(Boolean);
      if (!state.models.some(function (item) { return item.id === PREFERRED; })) {
        state.models.unshift({
          id: PREFERRED,
          name: "Gemini 3.7 Flash High",
          provider: "cp",
        });
      }
      rebuildModelSelect(state.models);
      var preferred = state.models.filter(function (item) { return item.id === PREFERRED; })[0];
      chooseModel(PREFERRED, preferred ? modelLabel(preferred) : PREFERRED);
      search.placeholder = "Search " + state.models.length + " models…";
    } catch (err) {
      state.models = [{ id: PREFERRED, name: "Gemini 3.7 Flash High", provider: "cp" }];
      rebuildModelSelect(state.models);
      chooseModel(PREFERRED, "Gemini 3.7 Flash High");
    }
  }

  async function loadStack() {
    var res = await fetch("/api/stack");
    var snap = await res.json();
    var selected = (snap.selected && snap.selected.agent_id && snap.selected) || snap.defaults || state.selected;
    state.selected = selected;
    fillSelect($("agent-select"), snap.agents, selected.agent_id, "forge", "Forge");
    fillSelect($("engine-select"), snap.engines, selected.engine_id, "opencode", "OpenCode");
    renderStatus(snap);
    return snap;
  }

  function setBusy(on, label) {
    var el = $("work-status");
    if (!el) return;
    if (on) {
      el.hidden = false;
      el.textContent = label || "Activating…";
    } else {
      el.hidden = true;
    }
  }

  function seedWaitingTree(mode, text) {
    var token = mode || "god";
    var top = token === "god" ? "G0" : token === "parent" ? "P0" : "C0";
    state.applied = {
      runtime_id: (state.applied && state.applied.runtime_id) || "",
      nodes: [
        { id: "U0", role: "harness", status: "idle", heading: "You" },
        {
          id: top,
          role: token,
          status: "activating",
          heading: token,
          boss_id: "U0",
          summary: "activating",
        },
      ],
      activations: [{ from: "U0", op: "letter", to: top, text: text || "" }],
      mode: token,
      asks: [],
    };
    renderActivations(state.applied.activations);
    $("runtime-meta").textContent = "activating " + top + "…";
    setBusy(true, "Activating " + top + "… this can take a minute");
    paintTree();
  }

  async function loadSession() {
    try {
      var res = await fetch("/api/session");
      var snap = await res.json();
      if (snap && snap.applied && snap.applied.nodes && snap.applied.nodes.length) {
        state.applied = snap.applied;
        renderAsks(snap.applied.asks || snap.asks || []);
        renderActivations(snap.applied.activations || snap.activations || []);
        $("runtime-meta").textContent =
          (snap.mode || "god") +
          " · " +
          snap.applied.nodes.length +
          " nodes · " +
          (snap.runtime_id || "");
        if (snap.messages) renderTranscript(snap.messages);
        paintTree();
      } else if (snap && snap.messages && snap.messages.length) {
        renderTranscript(snap.messages);
      }
    } catch (err) {
      return;
    }
  }

  async function sendText(text) {
    var mode = $("mode-select").value || "god";
    seedWaitingTree(mode, text);
    var size = paneSize();
    var res = await fetch("/api/send", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        text: text,
        agent_id: $("agent-select").value,
        model_token: $("model-select").value || state.selectedModel || PREFERRED,
        mode: mode,
        thinking: currentThinking(),
        width: size.width,
        height: size.height,
      }),
    });
    var data = await res.json();
    if (!res.ok || data.ok === false) {
      setBusy(false);
      renderTranscript(
        (data.session && data.session.messages) || [
          { role: "user", text: text },
          { role: "assistant", text: data.error || "send failed" },
        ]
      );
      throw new Error(data.error || "send failed");
    }
    if (data.applied && data.applied.nodes && data.applied.nodes.length) {
      state.applied = data.applied;
      renderAsks(data.applied.asks);
      renderActivations(data.applied.activations);
      $("runtime-meta").textContent =
        (data.applied.mode || mode) +
        " · " +
        data.applied.nodes.length +
        " nodes · " +
        (data.runtime_id || "");
      if (data.session && data.session.messages) renderTranscript(data.session.messages);
      setBusy(false);
      paintTree();
    } else {
      applyAskPayload(data.ask, data.session);
    }
    return data;
  }

  async function applyStart() {
    var res = await fetch("/api/stack", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        agent_id: $("agent-select").value || "forge",
        engine_id: $("engine-select").value || "opencode",
      }),
    });
    var snap = await res.json();
    renderStatus(snap);
    await loadModels();
    return snap;
  }

  function onCanvasClick(event) {
    var canvas = $("graph-canvas");
    var rect = canvas.getBoundingClientRect();
    var scaleX = canvas.width / Math.max(rect.width, 1);
    var scaleY = canvas.height / Math.max(rect.height, 1);
    var x = (event.clientX - rect.left) * scaleX;
    var y = (event.clientY - rect.top) * scaleY;
    var node = global.ForgeGraph.hitTest(state.layout, x, y);
    showNodeDetail(node);
    paintTree();
  }

  function loadPaneWidths() {
    try {
      var raw = global.localStorage && global.localStorage.getItem("forge_test_panes");
      return raw ? JSON.parse(raw) : null;
    } catch (err) {
      return null;
    }
  }

  function savePaneWidths(widths) {
    try {
      if (global.localStorage) global.localStorage.setItem("forge_test_panes", JSON.stringify(widths));
    } catch (err) {
      return;
    }
  }

  function applyPaneWidths(widths) {
    var app = $("app");
    if (!app || !widths) return;
    if (widths.chat) app.style.setProperty("--chat-w", widths.chat + "px");
    if (widths.tree) app.style.setProperty("--tree-w", widths.tree + "px");
    if (widths.side) app.style.setProperty("--side-w", widths.side + "px");
  }

  function wireGutters() {
    var app = $("app");
    var left = $("gutter-left");
    var right = $("gutter-right");
    if (!app || !left || !right) return;
    applyPaneWidths(loadPaneWidths());
    var drag = null;

    function start(which, event) {
      var chat = $("response-view");
      var tree = $("node-view");
      var side = $("node-side");
      drag = {
        which: which,
        x: event.clientX,
        chat: chat.getBoundingClientRect().width,
        tree: tree.getBoundingClientRect().width,
        side: side.getBoundingClientRect().width,
      };
      app.classList.add("is-dragging");
      event.preventDefault();
    }

    function move(event) {
      if (!drag) return;
      var dx = event.clientX - drag.x;
      var next = { chat: drag.chat, tree: drag.tree, side: drag.side };
      if (drag.which === "left") {
        next.chat = Math.max(220, drag.chat + dx);
        next.tree = Math.max(260, drag.tree - dx);
      } else {
        next.tree = Math.max(260, drag.tree + dx);
        next.side = Math.max(200, drag.side - dx);
      }
      applyPaneWidths(next);
    }

    function end() {
      if (!drag) return;
      var chat = $("response-view");
      var tree = $("node-view");
      var side = $("node-side");
      savePaneWidths({
        chat: Math.round(chat.getBoundingClientRect().width),
        tree: Math.round(tree.getBoundingClientRect().width),
        side: Math.round(side.getBoundingClientRect().width),
      });
      drag = null;
      app.classList.remove("is-dragging");
      paintTree();
    }

    left.addEventListener("pointerdown", function (event) {
      start("left", event);
    });
    right.addEventListener("pointerdown", function (event) {
      start("right", event);
    });
    global.addEventListener("pointermove", move);
    global.addEventListener("pointerup", end);
  }

  function wire() {
    $("send-btn").addEventListener("click", function () {
      var input = $("query-input");
      var text = input.value.trim();
      if (!text) return;
      input.value = "";
      $("send-btn").disabled = true;
      $("send-btn").textContent = "…";
      sendText(text)
        .catch(function (err) {
          setBusy(false);
          renderTranscript([
            { role: "user", text: text },
            { role: "assistant", text: String((err && err.message) || err || "send failed") },
          ]);
        })
        .finally(function () {
          $("send-btn").disabled = false;
          $("send-btn").textContent = "Send";
          input.focus();
        });
    });
    $("query-input").addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        $("send-btn").click();
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key !== "Tab") return;
      if (event.target && event.target.id === "query-input") return;
      if (event.target && (event.target.tagName === "SELECT" || event.target.tagName === "BUTTON" || event.target.tagName === "INPUT")) {
        return;
      }
      event.preventDefault();
      toggleFromUi();
    });
    $("options-btn").addEventListener("click", function () {
      setOptionsOpen(!state.optionsOpen);
    });
    $("thinking-select").addEventListener("change", function () {
      setThinking($("thinking-select").value);
    });
    $("options-thinking-select").addEventListener("change", function () {
      setThinking($("options-thinking-select").value);
    });
    $("show-nodes").addEventListener("change", function () {
      state.showNodes = $("show-nodes").checked;
      applyWorkbench();
      if (state.showNodes) paintTree();
    });
    $("apply-start").addEventListener("click", function () {
      applyStart();
    });
    $("new-chat").addEventListener("click", function () {
      fetch("/api/session/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).then(
        function () {
          renderTranscript([]);
          renderAsks([]);
          renderActivations([]);
          showNodeDetail(null);
          state.applied = null;
          state.layout = { nodes: [], edges: [] };
          $("runtime-meta").textContent = "U0 is you. The first LLM sits under it.";
          applyWorkbench();
          if (state.showNodes) paintTree();
        }
      );
    });
    $("graph-canvas").addEventListener("click", onCanvasClick);
    $("graph-pane").addEventListener("click", function (event) {
      if (event.target === $("graph-pane") || event.target.id === "graph-empty") showNodeDetail(null);
    });
    if ($("overlay-close")) {
      $("overlay-close").addEventListener("click", function () {
        showNodeDetail(null);
        paintTree();
      });
    }
    if ($("node-overlay")) {
      $("node-overlay").addEventListener("click", function (event) {
        if (event.target === $("node-overlay")) {
          showNodeDetail(null);
          paintTree();
        }
      });
    }
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        showNodeDetail(null);
        paintTree();
        setModelMenu(false);
      }
    });
    wireGutters();
    $("model-search").addEventListener("focus", function () {
      if (!$("model-search").value || $("model-search").value === modelLabel({ id: state.selectedModel, name: $("model-search").value })) {
        $("model-search").select();
      }
      setModelMenu(true);
    });
    $("model-search").addEventListener("click", function () {
      setModelMenu(true);
    });
    if ($("model-open")) {
      $("model-open").addEventListener("click", function (event) {
        event.preventDefault();
        $("model-search").focus();
        setModelMenu(true);
      });
    }
    $("model-search").addEventListener("input", function () {
      state.modelIndex = 0;
      setModelMenu(true);
    });
    $("model-search").addEventListener("keydown", function (event) {
      var rows = filteredModels($("model-search").value);
      if (event.key === "ArrowDown") {
        event.preventDefault();
        state.modelIndex = Math.min(state.modelIndex + 1, Math.max(rows.length - 1, 0));
        renderModelMenu();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        state.modelIndex = Math.max(state.modelIndex - 1, 0);
        renderModelMenu();
      } else if (event.key === "Enter" && state.modelMenuOpen && rows[state.modelIndex]) {
        event.preventDefault();
        chooseModel(rows[state.modelIndex].id, modelLabel(rows[state.modelIndex]));
      } else if (event.key === "Escape") {
        setModelMenu(false);
      }
    });
    document.addEventListener("pointerdown", function (event) {
      var target = event.target;
      if (!(target instanceof Element)) return;
      if (state.optionsOpen && !target.closest("#query-options-panel") && !target.closest("#options-btn")) {
        setOptionsOpen(false);
      }
      if (state.modelMenuOpen && !target.closest("#model-picker")) {
        setModelMenu(false);
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") setModelMenu(false);
    });
    global.addEventListener("resize", function () {
      if (state.showNodes) paintTree();
    });
  }

  global.ForgeTest = {
    toggleView: function () {
      toggleFromUi();
      return state.view;
    },
    getView: function () {
      return state.view;
    },
    setView: setView,
    applyAsk: applyAskPayload,
    applyFixture: applyFixture,
    getLayout: function () {
      return state.layout;
    },
    getState: function () {
      return state;
    },
    sendText: sendText,
    resizeAndDraw: resizeAndDraw,
  };

  document.addEventListener("DOMContentLoaded", function () {
    try {
    showNodeDetail(null);
    setThinking("high");
    applyWorkbench();
    wire();
    } catch (err) {
      var meta = $("runtime-meta");
      if (meta) meta.textContent = "boot error: " + err;
      return;
    }
    loadStack().then(function () {
      return loadModels();
    }).then(function () {
      if (global.location && global.location.hash === "#demo") {
        applyFixture({
          schema: "host_letter_v1",
          direction: "ask",
          runtime_id: "rt_demo",
          runtime: {
            status: "done",
            mode: "god",
            nodes: [
              { id: "U0", role: "harness", status: "idle", heading: "You" },
              { id: "G0", role: "god", status: "done", heading: "God", boss_id: "U0", summary: "split the work" },
              { id: "g0p0", role: "parent", status: "done", heading: "Frontend", boss_id: "G0", summary: "owns the page" },
              { id: "g0p1", role: "parent", status: "waiting", heading: "Backend", boss_id: "G0", summary: "owns the API" },
              { id: "g0p0c0", role: "child", status: "done", heading: "HTML", boss_id: "g0p0", summary: "markup" },
              { id: "g0p0c1", role: "child", status: "done", heading: "CSS", boss_id: "g0p0", summary: "theme" },
              { id: "g0p1c0", role: "child", status: "running", heading: "API", boss_id: "g0p1", summary: "routes" },
            ],
            activations: [
              { from: "U0", op: "letter", to: "G0", text: "build a site" },
              { from: "G0", op: "create", to: "g0p0", text: "Frontend" },
              { from: "G0", op: "create", to: "g0p1", text: "Backend" },
            ],
          },
          asks: [{ kind: "public_text", text: "Tree is live." }, { kind: "done" }],
          public_text: "Tree is live.",
        });
        return;
      }
      return loadSession();
    }).then(function () {
      paintTree();
    }).catch(function (err) {
      var meta = $("runtime-meta");
      if (meta) meta.textContent = "load error: " + err;
    });
  });
})(window);
