import { afterEach, beforeEach, describe, expect, it } from "vitest";

import {
  defaultPublishSurfaceSelection,
  getPublishSurfaceSelection,
  isSurfaceVisible,
  setPublishSurfaceEnabled,
  setPublishSurfaceSelection,
} from "./publishSurfaces";

describe("publishSurfaces", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  afterEach(() => {
    window.localStorage.clear();
  });

  it("defaults optional surfaces off in publish", () => {
    const defaults = defaultPublishSurfaceSelection();
    expect(defaults.store).toBe(false);
    expect(defaults.seller).toBe(false);
    expect(defaults.admin).toBe(false);
  });

  it("keeps store/seller/admin permanently removed even if enabled in storage", () => {
    setPublishSurfaceEnabled("store", true);
    expect(getPublishSurfaceSelection().store).toBe(true);
    expect(isSurfaceVisible("store", "dev")).toBe(false);
    expect(isSurfaceVisible("store", "publish")).toBe(false);
    expect(isSurfaceVisible("seller", "publish")).toBe(false);
    expect(isSurfaceVisible("admin", "dev")).toBe(false);
  });

  it("never shows removed marketplace surfaces in any mode", () => {
    setPublishSurfaceSelection(defaultPublishSurfaceSelection());
    expect(isSurfaceVisible("store", "dev")).toBe(false);
    expect(isSurfaceVisible("admin", "dev")).toBe(false);
    expect(isSurfaceVisible("packages", "dev")).toBe(false);
    expect(isSurfaceVisible("billing", "dev")).toBe(false);
  });
});
