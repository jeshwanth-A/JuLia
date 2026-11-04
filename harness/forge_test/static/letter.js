/* Apply ask letters in the page. Classic script — window only. */
(function (global) {
  "use strict";

  var OTHER = { run_tool: 1, ask_human: 1, more_world: 1, blocked: 1 };

  function applyAsk(letter) {
    var runtime = (letter && letter.runtime) || {};
    var asks = (letter && letter.asks) || [];
    var nodes = runtime.nodes || [];
    var chunks = [];
    if (letter && letter.public_text) chunks.push(String(letter.public_text));
    var other = [];
    var done = false;
    for (var i = 0; i < asks.length; i += 1) {
      var ask = asks[i] || {};
      if (ask.kind === "done") done = true;
      if (ask.kind === "public_text" || ask.kind === "done") {
        var text = [ask.text, ask.public_text, ask.body].find(function (v) { return typeof v === "string" && v; }) || "";
        if (text && chunks.indexOf(text) === -1) chunks.push(text);
      } else if (Object.prototype.hasOwnProperty.call(OTHER, ask.kind)) {
        other.push(ask);
      }
    }
    return {
      runtime_id: letter && letter.runtime_id,
      response_text: chunks.join("\n\n"),
      nodes: nodes,
      activations: runtime.activations || [],
      mode: runtime.mode || "god",
      status: runtime.status || "running",
      asks: asks,
      other_asks: other,
      done: done,
      error: letter && letter.error,
    };
  }

  global.ForgeLetter = { applyAsk: applyAsk };
})(window);
