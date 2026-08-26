/**
 * Headless probe of the real harness page. Run via:
 *   BASE_URL=http://127.0.0.1:PORT node tests/probe_page.mjs
 */
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

async function loadPlaywright() {
  const explicit = process.env.PLAYWRIGHT_MODULE;
  if (explicit) {
    const spec = explicit.startsWith("/") ? pathToFileURL(explicit).href : explicit;
    return import(spec);
  }
  return import("playwright");
}

const { chromium } = await loadPlaywright();

const base = process.env.BASE_URL;
const shot = process.env.SCREENSHOT || "forge_test.png";
if (!base) {
  console.error("BASE_URL required");
  process.exit(2);
}

const fixture = {
  schema: "host_letter_v1",
  direction: "ask",
  runtime_id: "rt_fixture",
  runtime: {
    status: "running",
    mode: "god",
    nodes: [
      { id: "stub_god", role: "god", status: "running", heading: "God", summary: "owns the run", charter: "decide" },
      { id: "stub_child", role: "child", status: "done", heading: "Child", summary: "does the work", boss_id: "stub_god" },
    ],
  },
  asks: [{ kind: "public_text", text: "fixture graph" }, { kind: "done" }],
  public_text: "fixture graph",
};

async function probe(page, label) {
  const errors = [];
  page.on("pageerror", (err) => errors.push(String(err)));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  await page.goto(base + "/", { waitUntil: "domcontentloaded" });
  const flags = await page.evaluate(() => {
    return {
      hasWindow: typeof window !== "undefined",
      hasRequire: typeof require !== "undefined",
      hasModule: typeof module !== "undefined",
      hasForgeTest: !!(window.ForgeTest && window.ForgeViews && window.ForgeGraph),
      queryBar: !!document.querySelector(".query-bar"),
      queryInput: !!document.getElementById("query-input"),
      responseView: !!document.getElementById("response-view"),
      nodeView: !!document.getElementById("node-view"),
      canvas: !!document.getElementById("graph-canvas"),
      modelSearch: !!document.getElementById("model-search"),
    };
  });
  if (!flags.hasWindow) throw new Error(label + ": no window");
  if (flags.hasRequire) throw new Error(label + ": page saw Node require");
  if (flags.hasModule) throw new Error(label + ": page saw Node module");
  if (!flags.hasForgeTest) throw new Error(label + ": ForgeTest missing");
  if (!flags.queryBar || !flags.queryInput) throw new Error(label + ": query bar missing");
  if (!flags.responseView || !flags.nodeView || !flags.canvas) throw new Error(label + ": views missing");
  if (!flags.modelSearch) throw new Error(label + ": model search missing");

  await page.evaluate((ask) => window.ForgeTest.applyFixture(ask), fixture);
  await page.waitForTimeout(80);

  const afterFixture = await page.evaluate(() => {
    const pane = document.getElementById("graph-pane");
    const canvas = document.getElementById("graph-canvas");
    const view = window.ForgeTest.getView();
    const layout = window.ForgeTest.getLayout();
    let area = 0;
    (layout.nodes || []).forEach((n) => {
      area += n.w * n.h;
    });
    return {
      view,
      paneW: pane.clientWidth,
      paneH: pane.clientHeight,
      canvasW: canvas.width,
      canvasH: canvas.height,
      nodeCount: (layout.nodes || []).length,
      fill: area / Math.max(pane.clientWidth * pane.clientHeight, 1),
    };
  });
  if (afterFixture.view !== "node") throw new Error(label + ": fixture should show node view");
  if (afterFixture.canvasW !== afterFixture.paneW || afterFixture.canvasH !== afterFixture.paneH) {
    throw new Error(
      label +
        `: canvas ${afterFixture.canvasW}x${afterFixture.canvasH} != pane ${afterFixture.paneW}x${afterFixture.paneH}`
    );
  }
  if (afterFixture.paneW < 200 || afterFixture.paneH < 160) {
    throw new Error(label + ": pane too small " + afterFixture.paneW + "x" + afterFixture.paneH);
  }
  if (afterFixture.nodeCount < 2) throw new Error(label + ": expected 2 laid-out nodes");
  if (afterFixture.fill < 0.10) throw new Error(label + ": graph fill too small " + afterFixture.fill);

  const firstView = afterFixture.view;
  const afterTab = await page.evaluate(() => window.ForgeTest.toggleView());
  if (afterTab === firstView) throw new Error(label + ": toggleView did not flip");
  const afterTab2 = await page.evaluate(() => window.ForgeTest.toggleView());
  if (afterTab2 !== firstView) throw new Error(label + ": toggleView did not flip back");

  const node = await page.evaluate(() => {
    const layout = window.ForgeTest.getLayout();
    const n = layout.nodes[1] || layout.nodes[0];
    return n;
  });
  const box = await page.locator("#graph-canvas").boundingBox();
  await page.mouse.click(box.x + node.x + node.w / 2, box.y + node.y + node.h / 2);
  await page.waitForTimeout(40);
  const detail = await page.evaluate(() => {
    const panel = document.getElementById("node-detail");
    return { hidden: panel.hidden, text: panel.innerText };
  });
  if (detail.hidden) throw new Error(label + ": node click did not open details");
  if (!detail.text.includes(node.id)) throw new Error(label + ": details missing node id");

  if (errors.length) throw new Error(label + ": page errors " + errors.join(" | "));
  return afterFixture;
}

const browser = await chromium.launch({ headless: true });
try {
  const page1 = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const a = await probe(page1, "load-1");
  const page2 = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  await probe(page2, "load-2");
  fs.mkdirSync(path.dirname(shot), { recursive: true });
  await page1.screenshot({ path: shot, fullPage: true });
  console.log(JSON.stringify({ ok: true, fill: a.fill, screenshot: shot }));
} finally {
  await browser.close();
}
