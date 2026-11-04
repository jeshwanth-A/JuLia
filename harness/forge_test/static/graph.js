/* Tidy tree + DOM board. Classic script — window only. */
(function (global) {
  "use strict";

  var PARENT_KEYS = ["boss_id", "parent", "parent_id", "parentId"];
  var DETAIL_KEYS = ["id", "role", "status", "heading", "summary", "charter", "artifacts"];
  var CARD_W = 196;
  var CARD_H = 108;
  var GAP_X = 22;
  var GAP_Y = 52;
  var PAD = 24;

  function parentIdOf(node) {
    if (!node) return null;
    for (var i = 0; i < PARENT_KEYS.length; i += 1) {
      var value = node[PARENT_KEYS[i]];
      if (value) return String(value);
    }
    return null;
  }

  function asNodes(nodes) {
    var out = [];
    var list = nodes || [];
    for (var i = 0; i < list.length; i += 1) {
      var item = list[i];
      if (!item || !item.id) continue;
      out.push(item);
    }
    return out;
  }

  function depthsOf(nodes) {
    var byId = {};
    var i;
    for (i = 0; i < nodes.length; i += 1) byId[nodes[i].id] = nodes[i];
    var memo = {};
    function walk(id, seen) {
      if (memo[id] != null) return memo[id];
      if (seen[id]) return 0;
      var node = byId[id];
      if (!node) return 0;
      var parent = parentIdOf(node);
      if (!parent || !byId[parent]) {
        memo[id] = 0;
        return 0;
      }
      var next = {};
      for (var key in seen) if (Object.prototype.hasOwnProperty.call(seen, key)) next[key] = true;
      next[id] = true;
      var depth = walk(parent, next) + 1;
      memo[id] = depth;
      return depth;
    }
    for (i = 0; i < nodes.length; i += 1) walk(nodes[i].id, {});
    return memo;
  }

  function kidsOf(items) {
    var ids = {};
    var children = {};
    var i;
    for (i = 0; i < items.length; i += 1) {
      ids[items[i].id] = true;
      children[items[i].id] = [];
    }
    for (i = 0; i < items.length; i += 1) {
      var parent = parentIdOf(items[i]);
      if (parent && ids[parent] && parent !== items[i].id) children[parent].push(items[i].id);
    }
    return children;
  }

  function subtreeWidth(id, children, memo) {
    if (memo[id] != null) return memo[id];
    var kids = children[id] || [];
    if (!kids.length) {
      memo[id] = CARD_W;
      return CARD_W;
    }
    memo[id] = CARD_W;
    var total = 0;
    var k;
    for (k = 0; k < kids.length; k += 1) {
      total += subtreeWidth(kids[k], children, memo);
      if (k) total += GAP_X;
    }
    memo[id] = Math.max(CARD_W, total);
    return memo[id];
  }

  function placeNode(id, left, top, byId, children, widths, placed, seen) {
    var node = byId[id];
    var span = widths[id];
    var leftover = {};
    Object.keys(node).forEach(function (key) {
      if (DETAIL_KEYS.indexOf(key) === -1 && PARENT_KEYS.indexOf(key) === -1) leftover[key] = node[key];
    });
    var title = String(node.heading || "");
    if (title === id) title = "";
    seen[id] = true;
    placed.push({
      id: id,
      x: left + Math.max(0, Math.floor((span - CARD_W) / 2)),
      y: top,
      w: CARD_W,
      h: CARD_H,
      role: node.role,
      status: node.status,
      heading: id,
      title: title,
      summary: node.summary || "",
      charter: node.charter || "",
      artifacts: node.artifacts,
      parent_id: parentIdOf(node),
      fields: node,
      leftover: leftover,
    });
    var cursor = left;
    var kids = children[id] || [];
    var i;
    for (i = 0; i < kids.length; i += 1) {
      if (seen[kids[i]]) continue;
      var kidW = widths[kids[i]];
      placeNode(kids[i], cursor, top + CARD_H + GAP_Y, byId, children, widths, placed, seen);
      cursor += kidW + GAP_X;
    }
  }

  function layoutGraph(nodes, width, height, padding) {
    var items = asNodes(nodes);
    width = Math.max(Number(width) || 960, 160);
    height = Math.max(Number(height) || 640, 160);
    padding = padding == null ? PAD : Math.max(Number(padding), 8);
    var edges = [];
    var ids = {};
    var i;
    for (i = 0; i < items.length; i += 1) ids[items[i].id] = true;
    for (i = 0; i < items.length; i += 1) {
      var parent = parentIdOf(items[i]);
      if (parent && ids[parent]) edges.push({ from: parent, to: items[i].id });
    }
    if (!items.length) {
      return { nodes: [], edges: edges, width: width, height: height };
    }
    var byId = {};
    for (i = 0; i < items.length; i += 1) byId[items[i].id] = items[i];
    var children = kidsOf(items);
    var roots = [];
    for (i = 0; i < items.length; i += 1) {
      var boss = parentIdOf(items[i]);
      if (!boss || !ids[boss]) roots.push(items[i].id);
    }
    var reached = {};
    function markReached(id) {
      if (reached[id]) return;
      reached[id] = true;
      var kids = children[id] || [];
      for (var k = 0; k < kids.length; k += 1) markReached(kids[k]);
    }
    for (i = 0; i < roots.length; i += 1) markReached(roots[i]);
    for (i = 0; i < items.length; i += 1) {
      if (!reached[items[i].id]) {
        roots.push(items[i].id);
        markReached(items[i].id);
      }
    }
    var widths = {};
    for (i = 0; i < items.length; i += 1) subtreeWidth(items[i].id, children, widths);
    var contentW = padding * 2;
    if (roots.length) {
      for (i = 0; i < roots.length; i += 1) {
        contentW += widths[roots[i]];
        if (i) contentW += GAP_X;
      }
    }
    var depthOf = depthsOf(items);
    var maxDepth = 0;
    Object.keys(depthOf).forEach(function (key) {
      if (depthOf[key] > maxDepth) maxDepth = depthOf[key];
    });
    var rowCount = maxDepth + 1;
    var contentH = padding * 2 + rowCount * CARD_H + Math.max(rowCount - 1, 0) * GAP_Y;
    var boardW = Math.max(width, contentW);
    var boardH = Math.max(height, contentH);
    var originX = padding + Math.max(0, Math.floor((boardW - contentW) / 2));
    var originY = padding + Math.max(0, Math.floor((boardH - contentH) / 2));
    var placed = [];
    var cursor = originX;
    var seen = {};
    for (i = 0; i < roots.length; i += 1) {
      if (seen[roots[i]]) continue;
      placeNode(roots[i], cursor, originY, byId, children, widths, placed, seen);
      cursor += widths[roots[i]] + GAP_X;
    }
    return { nodes: placed, edges: edges, width: boardW, height: boardH };
  }

  function hitTest(layout, x, y) {
    var list = (layout && layout.nodes) || [];
    for (var i = 0; i < list.length; i += 1) {
      var n = list[i];
      if (x >= n.x && x <= n.x + n.w && y >= n.y && y <= n.y + n.h) return n;
    }
    return null;
  }

  function roleColor(role) {
    if (role === "harness") return "#e8b86d";
    if (role === "god") return "#c084fc";
    if (role === "parent") return "#38bdf8";
    return "#34d399";
  }

  function escapeText(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function edgePath(a, b) {
    var x1 = a.x + a.w / 2;
    var y1 = a.y + a.h;
    var x2 = b.x + b.w / 2;
    var y2 = b.y;
    var mid = y1 + (y2 - y1) / 2;
    return "M" + x1 + " " + y1 + " L" + x1 + " " + mid + " L" + x2 + " " + mid + " L" + x2 + " " + y2;
  }

  function renderBoard(pane, layout, selectedId, onSelect) {
    if (!pane) return;
    var board = pane.querySelector("#graph-board");
    var empty = pane.querySelector("#graph-empty");
    if (!board) return;
    var nodes = (layout && layout.nodes) || [];
    var edges = (layout && layout.edges) || [];
    var width = Math.max((layout && layout.width) || pane.clientWidth || 160, pane.clientWidth || 160);
    var height = Math.max((layout && layout.height) || pane.clientHeight || 160, pane.clientHeight || 160);
    board.style.width = width + "px";
    board.style.height = height + "px";
    if (empty) empty.hidden = nodes.length > 0;
    board.hidden = nodes.length === 0;
    if (!nodes.length) {
      board.innerHTML = "";
      return;
    }
    var byId = {};
    var i;
    for (i = 0; i < nodes.length; i += 1) byId[nodes[i].id] = nodes[i];
    var svg =
      '<svg class="graph-edges" width="' +
      width +
      '" height="' +
      height +
      '" viewBox="0 0 ' +
      width +
      " " +
      height +
      '" aria-hidden="true">';
    for (i = 0; i < edges.length; i += 1) {
      var a = byId[edges[i].from];
      var b = byId[edges[i].to];
      if (!a || !b) continue;
      svg +=
        '<path d="' +
        edgePath(a, b) +
        '" fill="none" stroke="rgba(232,184,109,0.45)" stroke-width="2" />';
    }
    svg += "</svg>";
    var cards = "";
    for (i = 0; i < nodes.length; i += 1) {
      var n = nodes[i];
      var fields = n.fields || n;
      var title = n.title || (fields.heading && fields.heading !== n.id ? fields.heading : "");
      var selected = selectedId && n.id === selectedId ? " is-selected" : "";
      cards +=
        '<button type="button" class="node-card role-' +
        escapeText(n.role || "child") +
        " status-" +
        escapeText(n.status || "idle") +
        selected +
        '" data-id="' +
        escapeText(n.id) +
        '" style="left:' +
        n.x +
        "px;top:" +
        n.y +
        "px;width:" +
        n.w +
        "px;height:" +
        n.h +
        'px">' +
        '<span class="node-code">' +
        escapeText(n.id) +
        "</span>" +
        '<span class="node-role">' +
        escapeText(n.role || "") +
        "</span>" +
        '<span class="node-status">' +
        escapeText(n.status || "") +
        "</span>" +
        (title ? '<span class="node-title">' + escapeText(title) + "</span>" : "") +
        (n.summary
          ? '<span class="node-summary">' + escapeText(String(n.summary).slice(0, 96)) + "</span>"
          : "") +
        "</button>";
    }
    board.innerHTML = svg + '<div class="graph-cards">' + cards + "</div>";
    var buttons = board.querySelectorAll(".node-card");
    for (i = 0; i < buttons.length; i += 1) {
      buttons[i].addEventListener("click", function (event) {
        var id = event.currentTarget.getAttribute("data-id");
        var node = byId[id];
        if (onSelect) onSelect(node);
      });
    }
  }

  function drawGraph(canvas, layout) {
    if (!canvas) return;
    var ctx = canvas.getContext("2d");
    var w = canvas.width;
    var h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "rgba(12, 12, 16, 0.2)";
    ctx.fillRect(0, 0, w, h);
    var nodes = (layout && layout.nodes) || [];
    var edges = (layout && layout.edges) || [];
    var byId = {};
    var i;
    for (i = 0; i < nodes.length; i += 1) byId[nodes[i].id] = nodes[i];
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(232, 184, 109, 0.4)";
    for (i = 0; i < edges.length; i += 1) {
      var a = byId[edges[i].from];
      var b = byId[edges[i].to];
      if (!a || !b) continue;
      var mid = a.y + a.h + (b.y - (a.y + a.h)) / 2;
      ctx.beginPath();
      ctx.moveTo(a.x + a.w / 2, a.y + a.h);
      ctx.lineTo(a.x + a.w / 2, mid);
      ctx.lineTo(b.x + b.w / 2, mid);
      ctx.lineTo(b.x + b.w / 2, b.y);
      ctx.stroke();
    }
    for (i = 0; i < nodes.length; i += 1) {
      var n = nodes[i];
      var color = roleColor(n.role);
      ctx.fillStyle = "#16161c";
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      roundRect(ctx, n.x, n.y, n.w, n.h, 12);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.font = "700 20px IBM Plex Mono, ui-monospace, monospace";
      ctx.fillText(String(n.id || "").slice(0, 16), n.x + 16, n.y + 34);
      ctx.fillStyle = "#c4c4ce";
      ctx.font = "12px IBM Plex Sans, sans-serif";
      ctx.fillText([n.role, n.status].filter(Boolean).join(" · ").slice(0, 36), n.x + 16, n.y + 56);
    }
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  global.ForgeGraph = {
    layoutGraph: layoutGraph,
    hitTest: hitTest,
    drawGraph: drawGraph,
    renderBoard: renderBoard,
    parentIdOf: parentIdOf,
    CARD_W: CARD_W,
    CARD_H: CARD_H,
  };
})(window);
