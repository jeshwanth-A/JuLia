"""Static presence of the page: classic scripts, query bar, both views."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


def test_page_shell_has_query_bar_and_both_views():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'class="query-shell"' in html
    assert 'class="query-bar"' in html
    assert 'id="query-input"' in html
    assert 'id="send-btn"' in html
    assert 'id="response-view"' in html
    assert 'id="node-view"' in html
    assert 'id="graph-canvas"' in html
    assert 'id="agent-select"' in html
    assert 'id="engine-select"' in html
    assert 'id="model-select"' in html
    assert 'id="model-search"' in html
    assert 'id="model-menu"' in html
    assert 'id="thinking-select"' in html
    assert 'id="mode-select"' in html
    assert 'id="options-btn"' in html
    assert 'id="query-options-panel"' in html
    assert 'id="show-nodes"' in html
    assert 'id="graph-canvas"' in html
    assert 'id="activation-log"' in html
    assert 'id="activation-list"' in html
    assert 'src="/views.js' in html
    assert 'src="/graph.js' in html
    assert 'src="/letter.js' in html
    assert 'src="/app.js' in html
    assert "app.css" in html
    assert "type=\"module\"" not in html


def test_page_scripts_are_window_classic_not_node():
    for name in ("views.js", "graph.js", "letter.js", "app.js"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert "require(" not in text
        assert "module.exports" not in text
        assert "export " not in text
        assert "import " not in text
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "global.ForgeTest" in app or "window.ForgeTest" in app
    assert "keydown" in app
    assert "Tab" in app
