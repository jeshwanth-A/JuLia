import type { Metadata } from "next";
import Link from "next/link";

import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "Fora - Windows AI Developer Desk",
  description:
    "Fora is a Windows-first AI developer desk for context, links, API keys, notes, prompts, and small AI-dev utilities.",
};

const modules = [
  "Reusable context blocks",
  "Project links and references",
  "API key desk and local settings",
  "Prompt notes and workflows",
];

export default function ForaPage() {
  return (
    <main className={styles.shell}>
      <section className={styles.hero} aria-labelledby="fora-heading">
        <div className={styles.heroCopy}>
          <Link className={styles.origin} href="/">
            From the developer of Forgefora.com
          </Link>
          <h1 id="fora-heading">Fora</h1>
          <p className={styles.lede}>
            A Windows-first AI developer desk for context, links, keys, notes, prompts, and useful tools that grow
            from real work.
          </p>
          <div className={styles.actions} aria-label="Fora actions">
            <span className={styles.primaryAction}>Windows preview in preparation</span>
            <a className={styles.secondaryAction} href="mailto:fora@forgefora.com">
              Contact
            </a>
          </div>
        </div>
        <div className={styles.deskVisual} aria-label="Fora desktop preview">
          <div className={styles.windowChrome}>
            <span />
            <span />
            <span />
          </div>
          <div className={styles.workspaceGrid}>
            <div className={styles.sideRail}>
              <span>Context</span>
              <span>Links</span>
              <span>Keys</span>
              <span>Notes</span>
            </div>
            <div className={styles.mainPane}>
              <p className={styles.paneLabel}>Project context</p>
              <h2>Ship with the right working memory.</h2>
              <div className={styles.contextLines}>
                <span />
                <span />
                <span />
              </div>
            </div>
            <div className={styles.utilityPane}>
              <span>Local first</span>
              <span>Bring your own APIs</span>
              <span>Weekend free</span>
            </div>
          </div>
        </div>
      </section>

      <section className={styles.details} aria-label="Fora details">
        <div>
          <p className={styles.sectionLabel}>What it starts with</p>
          <ul className={styles.moduleList}>
            {modules.map((module) => (
              <li key={module}>{module}</li>
            ))}
          </ul>
        </div>
        <div className={styles.pricing}>
          <p className={styles.sectionLabel}>Access</p>
          <p>Free on weekends. Pro unlocks all-time access.</p>
          <dl>
            <div>
              <dt>Monthly</dt>
              <dd>$5</dd>
            </div>
            <div>
              <dt>Quarterly</dt>
              <dd>$10</dd>
            </div>
            <div>
              <dt>Yearly</dt>
              <dd>$20</dd>
            </div>
            <div>
              <dt>Lifetime</dt>
              <dd>$50</dd>
            </div>
          </dl>
        </div>
      </section>
    </main>
  );
}
