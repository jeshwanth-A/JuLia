/* View toggle. Classic script — window only, no require/module. */
(function (global) {
  "use strict";

  function toggleView(current) {
    return current === "response" ? "node" : "response";
  }

  function defaultViewAfterTurn(asks) {
    var list = asks || [];
    for (var i = 0; i < list.length; i += 1) {
      if (list[i] && list[i].kind === "done") {
        return "response";
      }
    }
    return "response";
  }

  global.ForgeViews = {
    toggleView: toggleView,
    defaultViewAfterTurn: defaultViewAfterTurn,
    RESPONSE: "response",
    NODE: "node",
  };
})(window);
