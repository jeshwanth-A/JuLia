import fs from "node:fs";
import path from "node:path";
import {
  Presentation,
  PresentationFile,
  row,
  column,
  grid,
  layers,
  panel,
  text,
  image,
  shape,
  rule,
  fill,
  hug,
  fixed,
  wrap,
  grow,
  fr,
  auto,
} from "@oai/artifact-tool";

const W = 1920;
const H = 1080;
const root = path.resolve(".");
const outDir = path.join(root, "output");
const scratchDir = path.join(root, "scratch");
const renderDir = path.join(scratchDir, "renders");
const layoutDir = path.join(scratchDir, "layouts");
const assetDir = path.join(scratchDir, "assets");

fs.mkdirSync(outDir, { recursive: true });
fs.mkdirSync(renderDir, { recursive: true });
fs.mkdirSync(layoutDir, { recursive: true });

const dataUrl = (name) =>
  `data:image/png;base64,${fs.readFileSync(path.join(assetDir, name)).toString("base64")}`;
const layerStackImage = dataUrl("forge-layer-stack.png");
const workspaceImage = dataUrl("forge-workspace.png");

const C = {
  ink: "#141821",
  ink2: "#242B36",
  paper: "#F8F4EC",
  soft: "#E9F1F2",
  mist: "#D7E6E9",
  blue: "#2D9CDB",
  blue2: "#8FD1E8",
  coral: "#F06449",
  green: "#37A987",
  yellow: "#E8B84A",
  violet: "#7856FF",
  white: "#FFFFFF",
  muted: "#7D8795",
  line: "#B7C7CC",
};

const styles = {
  eyebrow: { fontSize: 21, bold: true, color: C.blue, letterSpacing: 0 },
  title: { fontSize: 64, bold: true, color: C.ink },
  darkTitle: { fontSize: 68, bold: true, color: C.white },
  subtitle: { fontSize: 29, color: "#3F4854" },
  darkSubtitle: { fontSize: 30, color: "#C9D3DB" },
  body: { fontSize: 28, color: C.ink2 },
  bodyMuted: { fontSize: 24, color: C.muted },
  small: { fontSize: 17, color: C.muted },
  source: { fontSize: 13, color: "#7B8790" },
  sourceDark: { fontSize: 13, color: "#9EAAB5" },
  metric: { fontSize: 74, bold: true, color: C.ink },
  label: { fontSize: 18, bold: true, color: C.ink },
};

const presentation = Presentation.create({
  slideSize: { width: W, height: H },
});

function addSlide(node) {
  const slide = presentation.slides.add();
  slide.compose(node, {
    frame: { left: 0, top: 0, width: W, height: H },
    baseUnit: 8,
  });
  return slide;
}

function bg(color, child) {
  return layers({ name: "slide-layers", width: fill, height: fill }, [
    shape({ name: "background", width: fill, height: fill, fill: color }),
    child,
  ]);
}

function tx(value, name, style, opts = {}) {
  return text(value, {
    name,
    width: opts.width ?? fill,
    height: opts.height ?? hug,
    style,
    columnSpan: opts.columnSpan,
    rowSpan: opts.rowSpan,
  });
}

function source(value, dark = false) {
  return tx(value, "source-rail", dark ? styles.sourceDark : styles.source, {
    width: fill,
  });
}

function stack(title, subtitle, dark = false) {
  return column({ name: "title-stack", width: fill, height: hug, gap: 16 }, [
    tx(title, "slide-title", dark ? styles.darkTitle : styles.title, { width: wrap(1280) }),
    tx(subtitle, "slide-subtitle", dark ? styles.darkSubtitle : styles.subtitle, {
      width: wrap(1180),
    }),
  ]);
}

function dot(color) {
  return shape({
    name: "dot",
    geometry: "ellipse",
    width: fixed(17),
    height: fixed(17),
    fill: color,
  });
}

function smallPill(label, color) {
  return panel(
    {
      name: `pill-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`,
      width: fixed(144),
      height: fixed(42),
      fill: color,
      padding: { x: 12, y: 9 },
      align: "center",
      justify: "center",
    },
    tx(label, "pill-label", { fontSize: 16, bold: true, color: C.white, align: "center" }, { width: fixed(120) }),
  );
}

function ideaLine(label, body, color, dark = false) {
  return row({ name: `idea-${label}`, width: fill, height: hug, gap: 18, align: "center" }, [
    dot(color),
    column({ width: fill, height: hug, gap: 1 }, [
      tx(label, "idea-label", { fontSize: 20, bold: true, color: dark ? C.white : C.ink }),
      tx(body, "idea-body", { fontSize: 21, color: dark ? "#C9D3DB" : "#46515F" }, { width: wrap(700) }),
    ]),
  ]);
}

function openMetric(value, label, color) {
  return column({ name: `metric-${label}`, width: fill, height: hug, gap: 6 }, [
    tx(value, "metric-value", { ...styles.metric, fontSize: 64, color }, { width: fill }),
    tx(label, "metric-label", { fontSize: 17, bold: true, color: C.ink2 }, { width: fill }),
  ]);
}

function miniRow(left, middle, right) {
  return grid(
    {
      name: "table-row",
      width: fill,
      height: hug,
      columns: [fr(0.9), fr(1.55), fr(0.8)],
      columnGap: 26,
      padding: { x: 0, y: 18 },
      alignItems: "start",
    },
    [
      tx(left, "table-left", { fontSize: 22, bold: true, color: C.ink }, { width: fill }),
      tx(middle, "table-middle", { fontSize: 22, color: "#4B5563" }, { width: fill }),
      tx(right, "table-right", { fontSize: 22, bold: true, color: C.blue }, { width: fill }),
    ],
  );
}

// 1. Cover
addSlide(
  bg(
    C.ink,
    grid(
      {
        name: "cover-root",
        width: fill,
        height: fill,
        columns: [fr(1.06), fr(0.94)],
        rows: [fr(1), auto],
        columnGap: 40,
        rowGap: 20,
        padding: { x: 86, y: 68 },
      },
      [
        column({ name: "cover-copy", width: fill, height: fill, gap: 30, justify: "center" }, [
          tx("FORGEFORA", "cover-eyebrow", { ...styles.eyebrow, color: C.blue2 }),
          tx("Forge", "cover-title", { fontSize: 142, bold: true, color: C.white }, { width: wrap(760) }),
          tx(
            "The governed creation workspace for agents, tools, memory, files, verification, and reusable capabilities.",
            "cover-promise",
            { fontSize: 36, color: "#D5DEE5" },
            { width: wrap(840) },
          ),
          row({ name: "cover-pills", width: fill, height: hug, gap: 14 }, [
            smallPill("Capture", C.blue),
            smallPill("Create", C.coral),
            smallPill("Cultivate", C.green),
          ]),
        ]),
        panel(
          { name: "cover-art-stage", width: fill, height: fill, align: "center", justify: "center" },
          image({
            name: "forge-layer-stack",
            dataUrl: layerStackImage,
            width: fixed(610),
            height: fixed(610),
            fit: "contain",
            alt: "Layered Forge platform mark",
          }),
        ),
        source("Pitch deck | forgefora.com | Based on local project truth in GLANCE.md and README.md", true),
      ],
    ),
  ),
);

// 2. Problem
addSlide(
  bg(
    C.paper,
    column({ name: "problem-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 34 }, [
      stack(
        "AI can generate work. It still rarely owns the work.",
        "Teams are being handed faster text boxes, not durable creation systems.",
      ),
      grid(
        {
          name: "problem-columns",
          width: fill,
          height: grow(1),
          columns: [fr(1), fixed(2), fr(1), fixed(2), fr(1)],
          columnGap: 40,
          alignItems: "center",
        },
        [
          column({ name: "problem-one", width: fill, height: hug, gap: 10 }, [
            tx("01", "problem-index", { fontSize: 34, bold: true, color: C.blue }),
            tx("Chat resets work.", "problem-head", { fontSize: 36, bold: true, color: C.ink }, { width: wrap(430) }),
            tx("Intent, files, approvals, and decisions vanish into a transcript.",
              "problem-body",
              { ...styles.bodyMuted, fontSize: 22 },
              { width: wrap(460) }),
          ]),
          shape({ name: "rule-1", width: fixed(2), height: fixed(530), fill: C.line }),
          column({ name: "problem-two", width: fill, height: hug, gap: 12 }, [
            tx("02", "problem-index", { fontSize: 34, bold: true, color: C.coral }),
            tx("Agents act without product authority.", "problem-head", { fontSize: 36, bold: true, color: C.ink }, { width: wrap(460) }),
            tx("Tools, side effects, cost, and permissions need policy, not vibes.",
              "problem-body",
              { ...styles.bodyMuted, fontSize: 22 },
              { width: wrap(460) }),
          ]),
          shape({ name: "rule-2", width: fixed(2), height: fixed(530), fill: C.line }),
          column({ name: "problem-three", width: fill, height: hug, gap: 12 }, [
            tx("03", "problem-index", { fontSize: 34, bold: true, color: C.green }),
            tx("Capabilities do not compound.", "problem-head", { fontSize: 36, bold: true, color: C.ink }, { width: wrap(460) }),
            tx("A clever one-off stays a one-off unless it becomes a governed reusable capability.",
              "problem-body",
              { ...styles.bodyMuted, fontSize: 22 },
              { width: wrap(460) }),
          ]),
        ],
      ),
      source("Source: GLANCE.md project overview and hopeofjulia.md product direction."),
    ]),
  ),
);

// 3. Product
addSlide(
  bg(
    C.white,
    column({ name: "product-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 34 }, [
      stack(
        "Forge is a governed AI workspace platform.",
        "A request becomes a controlled loop: orchestrate, execute, persist, verify, and continue.",
      ),
      row({ name: "loop-flow", width: fill, height: grow(1), gap: 22, align: "center" }, [
        panel({ name: "stage-intent", width: grow(1), height: fixed(220), padding: { x: 22, y: 24 }, fill: "#EFF7FA" },
          column({ width: fill, height: hug, gap: 12 }, [
            tx("Intent", "stage-title", { fontSize: 28, bold: true, color: C.ink }),
            tx("Project, files, selected mode, and user goal.", "stage-body", { fontSize: 21, color: "#52606D" }),
          ])),
        tx("->", "flow-arrow", { fontSize: 42, bold: true, color: C.blue }, { width: fixed(54) }),
        panel({ name: "stage-kernel", width: grow(1.2), height: fixed(220), padding: { x: 22, y: 24 }, fill: "#FFF1EC" },
          column({ width: fill, height: hug, gap: 12 }, [
            tx("Turn kernel", "stage-title", { fontSize: 28, bold: true, color: C.ink }),
            tx("Orchestrator, agent loop, provider routing, policy.", "stage-body", { fontSize: 21, color: "#52606D" }),
          ])),
        tx("->", "flow-arrow", { fontSize: 42, bold: true, color: C.coral }, { width: fixed(54) }),
        panel({ name: "stage-tools", width: grow(1.2), height: fixed(220), padding: { x: 22, y: 24 }, fill: "#F2F0FF" },
          column({ width: fill, height: hug, gap: 12 }, [
            tx("Agents + tools", "stage-title", { fontSize: 28, bold: true, color: C.ink }),
            tx("Forge-owned capabilities, confirmations, audit.", "stage-body", { fontSize: 21, color: "#52606D" }),
          ])),
        tx("->", "flow-arrow", { fontSize: 42, bold: true, color: C.violet }, { width: fixed(54) }),
        panel({ name: "stage-output", width: grow(1.2), height: fixed(220), padding: { x: 22, y: 24 }, fill: "#EFFAF5" },
          column({ width: fill, height: hug, gap: 12 }, [
            tx("Durable output", "stage-title", { fontSize: 28, bold: true, color: C.ink }),
            tx("Files, work items, memory, IRB continuations.", "stage-body", { fontSize: 21, color: "#52606D" }),
          ])),
      ]),
      source("Source: GLANCE.md request lifecycle, architecture, tool system, memory, and IRB sections."),
    ]),
  ),
);

// 4. North star
addSlide(
  bg(
    C.ink,
    grid(
      {
        name: "north-star-root",
        width: fill,
        height: fill,
        columns: [fr(0.92), fr(1.08)],
        columnGap: 70,
        padding: { x: 90, y: 74 },
      },
      [
        column({ name: "north-title", width: fill, height: fill, gap: 26, justify: "center" }, [
          tx("The product loop", "north-eyebrow", { ...styles.eyebrow, color: C.yellow }),
          tx("capture -> create -> cultivate", "north-title-line", { fontSize: 72, bold: true, color: C.white }, { width: wrap(760) }),
          tx(
            "Forge is not chasing blind autonomy. It turns repeated work into governed, inspectable capability.",
            "north-subtitle",
            styles.darkSubtitle,
            { width: wrap(760) },
          ),
        ]),
        column({ name: "north-proof", width: fill, height: fill, gap: 34, justify: "center" }, [
          ideaLine("Capture", "Preserve intent, project state, files, tool outputs, work items, and decisions.", C.blue2, true),
          ideaLine("Create", "Produce useful artifacts through agents, tools, files, and verification gates.", C.coral, true),
          ideaLine("Cultivate", "Promote successful workflows into reusable tools, packages, and remembered context.", C.green, true),
        ]),
        source("Source: hopeofjulia.md north-star product direction.", true),
      ],
    ),
  ),
);

// 5. Experience
addSlide(
  bg(
    C.paper,
    grid(
      {
        name: "experience-root",
        width: fill,
        height: fill,
        columns: [fr(0.78), fr(1.22)],
        rows: [auto, fr(1), auto],
        columnGap: 54,
        rowGap: 30,
        padding: { x: 90, y: 70 },
      },
      [
        column({ name: "experience-copy", width: fill, height: hug, gap: 16, columnSpan: 2 }, [
          tx("A workspace, not a prompt box", "slide-title", styles.title, { width: wrap(1160) }),
          tx("The user keeps working from the same project context while Forge exposes the right control surfaces.", "slide-subtitle", styles.subtitle, { width: wrap(1250) }),
        ]),
        column({ name: "experience-steps", width: fill, height: fill, gap: 34, justify: "center" }, [
          ideaLine("Bring intent", "Start from a project, not an empty global chat.", C.blue),
          ideaLine("Let the runtime work", "Models, providers, tools, files, and memory stay scoped.", C.coral),
          ideaLine("Continue with controls", "IRB actions let the user steer without re-explaining.", C.green),
        ]),
        panel(
          { name: "screenshot-frame", width: fill, height: fill, fill: C.white, padding: { x: 18, y: 18 }, line: { color: "#D4E2E6", weight: 2 } },
          image({
            name: "workspace-screenshot",
            dataUrl: workspaceImage,
            width: fill,
            height: fill,
            fit: "contain",
            alt: "Forge workspace screenshot",
          }),
        ),
        source("Source: local Forge workspace screenshot and GLANCE.md frontend architecture.", false),
      ],
    ),
  ),
);

// 6. Platform architecture
addSlide(
  bg(
    C.white,
    column({ name: "architecture-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 30 }, [
      stack("Forge owns the product layer. The engine stays the kernel.", "The OpenCode-derived engine powers low-level provider/session execution; Forge owns projects, memory, IRB, tools, packages, and policy."),
      grid(
        {
          name: "architecture-stack",
          width: fill,
          height: grow(1),
          columns: [fr(1)],
          rows: [fr(1), fr(1), fr(1)],
          rowGap: 22,
        },
        [
          panel({ name: "arch-workspace", width: fill, height: fill, fill: "#EDF8FC", padding: { x: 34, y: 24 } },
            row({ width: fill, height: fill, gap: 34, align: "center" }, [
              tx("Workspace UI", "arch-label", { fontSize: 34, bold: true, color: C.ink }, { width: fixed(360) }),
              tx("/workspace, Files, Programs, Tools, Memory Manager, Models rail, IRB controls", "arch-body", styles.body, { width: fill }),
            ])),
          panel({ name: "arch-authority", width: fill, height: fill, fill: "#FFF3ED", padding: { x: 34, y: 24 } },
            row({ width: fill, height: fill, gap: 34, align: "center" }, [
              tx("Forge authority", "arch-label", { fontSize: 34, bold: true, color: C.ink }, { width: fixed(360) }),
              tx("Turn kernel, response envelope, tool policy, scoped memory, persistence, packages, billing", "arch-body", styles.body, { width: fill }),
            ])),
          panel({ name: "arch-kernel", width: fill, height: fill, fill: "#F2F0FF", padding: { x: 34, y: 24 } },
            row({ width: fill, height: fill, gap: 34, align: "center" }, [
              tx("Execution kernel", "arch-label", { fontSize: 34, bold: true, color: C.ink }, { width: fixed(360) }),
              tx("Embedded engine for provider catalog, session streaming, and model/provider plumbing", "arch-body", styles.body, { width: fill }),
            ])),
        ],
      ),
      source("Source: GLANCE.md architecture, embedded engine, and tool-authority notes."),
    ]),
  ),
);

// 7. Moat
addSlide(
  bg(
    C.ink,
    column({ name: "moat-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 36 }, [
      stack("Controlled compounding.", "Every useful action can become safer, more reusable, and more inspectable over time.", true),
      grid(
        {
          name: "moat-grid",
          width: fill,
          height: grow(1),
          columns: [fr(1), fr(1)],
          rows: [fr(1), fr(1)],
          columnGap: 42,
          rowGap: 42,
        },
        [
          column({ name: "moat-memory", width: fill, height: fill, gap: 18, justify: "center" }, [
            tx("Scoped memory", "moat-head", { fontSize: 40, bold: true, color: C.blue2 }),
            tx("Session, project, and all-project context with traces and tombstones.", "moat-body", styles.darkSubtitle, { width: wrap(720) }),
          ]),
          column({ name: "moat-tools", width: fill, height: fill, gap: 18, justify: "center" }, [
            tx("Tool authority", "moat-head", { fontSize: 40, bold: true, color: C.coral }),
            tx("Locked base tools, gated risky tools, hidden kernel primitives, and audit.", "moat-body", styles.darkSubtitle, { width: wrap(720) }),
          ]),
          column({ name: "moat-market", width: fill, height: fill, gap: 18, justify: "center" }, [
            tx("Package economy", "moat-head", { fontSize: 40, bold: true, color: C.yellow }),
            tx("Installable capabilities with seller onboarding, moderation, reviews, and payouts.", "moat-body", styles.darkSubtitle, { width: wrap(720) }),
          ]),
          column({ name: "moat-verify", width: fill, height: fill, gap: 18, justify: "center" }, [
            tx("Verification loop", "moat-head", { fontSize: 40, bold: true, color: C.green }),
            tx("Artifacts, tests, action logs, and visible continuation controls beat one-shot answers.", "moat-body", styles.darkSubtitle, { width: wrap(720) }),
          ]),
        ],
      ),
      source("Source: GLANCE.md memory, tool system, marketplace, and verification sections.", true),
    ]),
  ),
);

// 8. Business model
addSlide(
  bg(
    C.paper,
    column({ name: "business-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 34 }, [
      stack("The business model matches the product model.", "Forge can monetize the workspace, the capability marketplace, and the seller economy without breaking governance."),
      grid(
        {
          name: "business-content",
          width: fill,
          height: grow(1),
          columns: [fr(0.75), fr(1.25)],
          columnGap: 64,
        },
        [
          column({ name: "business-metric", width: fill, height: fill, gap: 30, justify: "center" }, [
            openMetric("5%", "platform fee on Stripe Connect marketplace transactions", C.coral),
            rule({ name: "metric-rule", width: fixed(250), stroke: C.line, weight: 2 }),
            tx("Base identity stays free; beta 0.2 freezes the first paid-plan contract.", "business-note", { fontSize: 25, color: "#4A5564" }, { width: wrap(520) }),
          ]),
          column({ name: "business-table", width: fill, height: fill, gap: 0, justify: "center" }, [
            miniRow("Workspace SaaS", "Projects, memory, files, model/provider routing, verification controls.", "Recurring"),
            rule({ name: "row-rule", width: fill, stroke: "#C8D3D7", weight: 2 }),
            miniRow("Package marketplace", "Installable capabilities and package lifecycle under Forge policy.", "Usage + sales"),
            rule({ name: "row-rule", width: fill, stroke: "#C8D3D7", weight: 2 }),
            miniRow("Seller economy", "Seller onboarding, Stripe payouts, moderation, reviews, analytics.", "Take-rate"),
            rule({ name: "row-rule", width: fill, stroke: "#C8D3D7", weight: 2 }),
            miniRow("Enterprise controls", "Auth, audit, policy, budgets, quotas, observability, deployment path.", "Expansion"),
          ]),
        ],
      ),
      source("Source: GLANCE.md marketplace/economy and dev/deploy README monetization notes."),
    ]),
  ),
);

// 9. Readiness
addSlide(
  bg(
    C.white,
    column({ name: "readiness-root", width: fill, height: fill, padding: { x: 90, y: 70 }, gap: 34 }, [
      stack("Built for beta. Honest about WIP.", "The platform has a broad local implementation; the current investment need is launch hardening and usage proof."),
      grid(
        {
          name: "readiness-grid",
          width: fill,
          height: grow(1),
          columns: [fr(1), fr(1), fr(1), fr(1)],
          columnGap: 38,
          alignItems: "center",
        },
        [
          openMetric("0.1", "public beta ships as Forge on forgefora.com", C.blue),
          openMetric("74", "enabled built-in system-scope Forge tools inventoried locally", C.coral),
          openMetric("65", "normal Tools rail visible after authority filtering", C.green),
          openMetric("1-11", "Forge memory phases implemented locally", C.violet),
        ],
      ),
      panel({ name: "readiness-caveat", width: fill, height: hug, padding: { x: 26, y: 22 }, fill: "#FFF8E7", line: { color: "#E7C96A", weight: 2 } },
        tx("Caveat: this deck treats repo truth carefully. GLANCE.md marks the current tree as dirty local WIP, so readiness claims are implementation/status signals, not public customer traction.", "readiness-caveat-text", { fontSize: 22, color: "#5A4B20" })),
      source("Source: GLANCE.md snapshot, tool-authority status, memory status, and README beta deployment section."),
    ]),
  ),
);

// 10. Ask
addSlide(
  bg(
    C.ink,
    grid(
      {
        name: "ask-root",
        width: fill,
        height: fill,
        columns: [fr(1), fr(1)],
        rows: [fr(1), auto],
        columnGap: 76,
        rowGap: 20,
        padding: { x: 90, y: 74 },
      },
      [
        column({ name: "ask-title", width: fill, height: fill, gap: 28, justify: "center" }, [
          tx("The ask", "ask-eyebrow", { ...styles.eyebrow, color: C.yellow }),
          tx("Turn the working platform into proof.", "ask-title-text", { fontSize: 78, bold: true, color: C.white }, { width: wrap(760) }),
          tx("Forgefora needs beta users, capability creators, and launch capital aligned around governed creation.", "ask-subtitle", styles.darkSubtitle, { width: wrap(760) }),
        ]),
        column({ name: "ask-list", width: fill, height: fill, gap: 38, justify: "center" }, [
          ideaLine("Design partners", "High-intent teams with messy creation workflows and real files.", C.blue2, true),
          ideaLine("Package creators", "Early sellers who can turn repeated workflows into reusable capabilities.", C.coral, true),
          ideaLine("Launch support", "Infra, security, provider coverage, observability, and go-to-market runway.", C.green, true),
        ]),
        source("Forgefora | forgefora.com | Pitch deck generated from local repo truth", true),
      ],
    ),
  ),
);

const pptx = await PresentationFile.exportPptx(presentation);
await pptx.save(path.join(outDir, "output.pptx"));

for (const [index, slide] of presentation.slides.items.entries()) {
  const slideNo = String(index + 1).padStart(2, "0");
  const png = await presentation.export({ slide, format: "png" });
  fs.writeFileSync(path.join(renderDir, `slide-${slideNo}.png`), Buffer.from(await png.arrayBuffer()));
  const layout = await presentation.export({ slide, format: "layout" });
  fs.writeFileSync(path.join(layoutDir, `slide-${slideNo}.layout.json`), Buffer.from(await layout.arrayBuffer()));
}

fs.writeFileSync(
  path.join(scratchDir, "build-summary.json"),
  JSON.stringify(
    {
      deck: "Forgefora pitch deck",
      slides: presentation.slides.items.length,
      output: path.join(outDir, "output.pptx"),
      renders: renderDir,
      layouts: layoutDir,
      sources: ["GLANCE.md", "README.md", "hopeofjulia.md", "dev/deploy/README.md"],
    },
    null,
    2,
  ) + "\n",
);
