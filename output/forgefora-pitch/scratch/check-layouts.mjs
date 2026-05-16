import fs from "node:fs";
import path from "node:path";

const workspace = path.resolve(".");
const layoutDir = path.join(workspace, "scratch", "layouts");
const reportPath = path.join(workspace, "scratch", "layout-check.json");
const files = fs
  .readdirSync(layoutDir)
  .filter((name) => name.endsWith(".layout.json"))
  .sort();

const failures = [];
const slides = [];
const placeholderPattern = /\b(Slide Number|Click to add|Lorem ipsum|Replace with|TODO|TBD|Creating image)\b/i;

for (const file of files) {
  const fullPath = path.join(layoutDir, file);
  const layout = JSON.parse(fs.readFileSync(fullPath, "utf8"));
  const width = layout.slide?.frame?.width ?? 1920;
  const height = layout.slide?.frame?.height ?? 1080;
  const slideNo = layout.slide?.slide ?? file;
  const textBoxes = [];
  let offSlide = 0;
  let placeholders = 0;

  for (const element of layout.elements ?? []) {
    const bbox = element.bbox;
    if (Array.isArray(bbox) && bbox.length === 4) {
      const [x, y, w, h] = bbox;
      if (x < -1 || y < -1 || x + w > width + 1 || y + h > height + 1) {
        offSlide += 1;
        failures.push({ slide: slideNo, element: element.name, kind: element.kind, reason: "off-slide", bbox });
      }
    }
    if (typeof element.text === "string") {
      textBoxes.push({
        name: element.name,
        text: element.text,
        lineCount: element.textLayout?.lineCount ?? null,
      });
      if (placeholderPattern.test(element.text)) {
        placeholders += 1;
        failures.push({ slide: slideNo, element: element.name, kind: element.kind, reason: "placeholder-text", text: element.text });
      }
    }
  }
  slides.push({ slide: slideNo, elements: (layout.elements ?? []).length, textBoxes: textBoxes.length, offSlide, placeholders });
}

const report = {
  layout_dir: layoutDir,
  slide_count: files.length,
  slides,
  failures,
};

fs.writeFileSync(reportPath, `${JSON.stringify(report, null, 2)}\n`, "utf8");
console.log(reportPath);
if (failures.length > 0) process.exit(1);
