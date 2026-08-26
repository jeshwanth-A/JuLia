"use client";

import { useCallback } from "react";

import { CenteredOverlay } from "./CenteredOverlay";
import { useWorkspaceState } from "./WorkspaceStateContext";

const ABOUT_SECTION = {
  label: "Licensing",
  note: "Open-source attribution for the embedded engine surface.",
} as const;

const ABOUT_COPY = {
  title: "Forgefora",
  intro: "Platform background, licensing, and provenance notes.",
  sectionTitle: "Licensing",
  sectionCopy: "Current licensing and attribution notes for Forgefora.",
  summary:
    "Forgefora includes an embedded engine surface under dev/engine derived from OpenCode, an MIT-licensed open-source project.",
  details:
    "See the root LICENSE file for the repository license text and dev/engine/LICENSE for the embedded engine attribution.",
} as const;

export function AboutOverlay() {
  const {
    state: { aboutOverlayOpen },
    setAboutOverlayOpen,
  } = useWorkspaceState();

  const close = useCallback(() => setAboutOverlayOpen(false), [setAboutOverlayOpen]);

  return (
    <CenteredOverlay
      ariaLabel="About"
      closeLabel="Close about"
      onClose={close}
      open={aboutOverlayOpen}
      scrollBody
      size="standard"
      title="About"
    >
        <div className="settings-shell">
          <aside className="settings-sidebar">
            <section className="settings-sidebar__card app-border app-bg">
              <div className="settings-sidebar__eyebrow">About</div>
              <h2 className="settings-sidebar__title">{ABOUT_COPY.title}</h2>
              <p className="settings-sidebar__copy">{ABOUT_COPY.intro}</p>
            </section>

            <section className="settings-sidebar__card app-border app-bg">
              <div className="settings-sidebar__section-title">Sections</div>
              <div className="settings-sidebar__nav-list">
                <div aria-current="page" className="settings-sidebar__nav-link settings-sidebar__nav-link--active">
                  <span className="settings-sidebar__nav-label">{ABOUT_SECTION.label}</span>
                  <span className="settings-sidebar__nav-note">{ABOUT_SECTION.note}</span>
                </div>
              </div>
            </section>

          </aside>

          <div className="settings-main">
            <section className="route-card">
              <div className="route-inline" style={{ justifyContent: "space-between", alignItems: "flex-start", gap: 16, flexWrap: "wrap" }}>
                <div className="route-stack" style={{ gap: 6 }}>
                  <h2 className="route-card-title" style={{ marginBottom: 0 }}>{ABOUT_COPY.sectionTitle}</h2>
                  <p className="route-copy" style={{ margin: 0 }}>{ABOUT_COPY.sectionCopy}</p>
                </div>
              </div>
            </section>

            <section className="route-card route-stack">
              <p className="route-copy" style={{ margin: 0 }}>{ABOUT_COPY.summary}</p>
              <p className="route-copy" style={{ margin: 0 }}>{ABOUT_COPY.details}</p>
            </section>
          </div>
        </div>
    </CenteredOverlay>
  );
}
