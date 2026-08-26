import Script from "next/script";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastViewport } from "@/components/common/ToastViewport";
import { workspaceFontVariables } from "@/app/fonts";
import { ThemePreferenceController } from "@/components/layout/ThemePreferenceController";
import { WorkspaceAppearanceController } from "@/components/layout/WorkspaceAppearanceController";
import { metadata } from "./appMetadata";

import "./globals.css";

export { metadata };

const stripExtensionHydrationAttributes = `
(() => {
  const attributes = ["bis_skin_checked"];
  const strip = (root = document) => {
    for (const attribute of attributes) {
      if (root.nodeType === Node.ELEMENT_NODE && root.hasAttribute(attribute)) {
        root.removeAttribute(attribute);
      }
      if ("querySelectorAll" in root) {
        root.querySelectorAll(\`[\${attribute}]\`).forEach((node) => node.removeAttribute(attribute));
      }
    }
  };

  strip();

  const observer = new MutationObserver((mutations) => {
    for (const mutation of mutations) {
      if (mutation.type === "attributes" && attributes.includes(mutation.attributeName || "")) {
        mutation.target.removeAttribute(mutation.attributeName);
      }
      mutation.addedNodes.forEach((node) => strip(node));
    }
  });

  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: attributes,
    childList: true,
    subtree: true,
  });

  window.addEventListener("load", () => window.setTimeout(() => observer.disconnect(), 5000), { once: true });
})();
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html className={workspaceFontVariables} data-theme="dark" lang="en" suppressHydrationWarning>
      <body className="app-bg font-body antialiased" suppressHydrationWarning>
        <Script id="strip-extension-hydration-attributes" strategy="beforeInteractive">
          {stripExtensionHydrationAttributes}
        </Script>
        <ThemePreferenceController />
        <WorkspaceAppearanceController />
        <nav aria-label="Skip links" className="skip-links">
          <a className="skip-link" href="#main-content">
            Skip to main content
          </a>
          <a className="skip-link" href="#workspace-chat">
            Skip to chat
          </a>
        </nav>
        <ErrorBoundary
          fallbackTitle="The app hit an unexpected render error."
          fallbackDescription="Please retry. If this persists, reload the page."
        >
          <div id="main-content" tabIndex={-1} suppressHydrationWarning>
            {children}
          </div>
        </ErrorBoundary>
        <ToastViewport />
      </body>
    </html>
  );
}
