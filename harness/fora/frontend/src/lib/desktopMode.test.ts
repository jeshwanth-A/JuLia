import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { isDesktopMode } from "./desktopMode";

describe("isDesktopMode", () => {
  const originalEnv = process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;

  beforeEach(() => {
    delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
  });

  afterEach(() => {
    if (originalEnv !== undefined) {
      process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = originalEnv;
    } else {
      delete process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE;
    }
  });

  it("returns false when env var is not set", () => {
    expect(isDesktopMode()).toBe(false);
  });

  it("returns false when env var is empty string", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "";
    expect(isDesktopMode()).toBe(false);
  });

  it("returns false when env var is 'false'", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "false";
    expect(isDesktopMode()).toBe(false);
  });

  it("returns false when env var is '0'", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "0";
    expect(isDesktopMode()).toBe(false);
  });

  it("returns false when env var is arbitrary string", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "maybe";
    expect(isDesktopMode()).toBe(false);
  });

  it("returns true when env var is 'true'", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "true";
    expect(isDesktopMode()).toBe(true);
  });

  it("returns true when env var is 'TRUE' (case insensitive)", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "TRUE";
    expect(isDesktopMode()).toBe(true);
  });

  it("returns true when env var is 'True' (mixed case)", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "True";
    expect(isDesktopMode()).toBe(true);
  });

  it("returns true when env var has whitespace around 'true'", () => {
    process.env.NEXT_PUBLIC_JULIA_DESKTOP_MODE = "  true  ";
    expect(isDesktopMode()).toBe(true);
  });

  describe("browser fallback via localStorage", () => {
    beforeEach(() => {
      if (typeof window !== "undefined") {
        window.localStorage.removeItem("forge.runtimeMode");
      }
    });

    afterEach(() => {
      if (typeof window !== "undefined") {
        window.localStorage.removeItem("forge.runtimeMode");
      }
    });

    it("returns true when localStorage forge.runtimeMode is 'publish'", () => {
      if (typeof window !== "undefined") {
        window.localStorage.setItem("forge.runtimeMode", "publish");
        expect(isDesktopMode()).toBe(true);
      }
    });

    it("returns true when localStorage forge.runtimeMode is legacy 'desktop'", () => {
      if (typeof window !== "undefined") {
        window.localStorage.setItem("forge.runtimeMode", "desktop");
        expect(isDesktopMode()).toBe(true);
      }
    });

    it("returns false when localStorage forge.runtimeMode is another value like 'dev'", () => {
      if (typeof window !== "undefined") {
        window.localStorage.setItem("forge.runtimeMode", "dev");
        expect(isDesktopMode()).toBe(false);
      }
    });
  });
});
