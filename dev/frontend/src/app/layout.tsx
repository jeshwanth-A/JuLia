import type { Metadata } from "next";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastViewport } from "@/components/common/ToastViewport";
import { workspaceFontVariables } from "@/app/fonts";
import { ThemePreferenceController } from "@/components/layout/ThemePreferenceController";
import { WorkspaceAppearanceController } from "@/components/layout/WorkspaceAppearanceController";

import "./globals.css";

export const metadata: Metadata = {
  title: "Forge — AI Workspace",
  description: "Collaborative workspace powered by conversational AI",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html className={workspaceFontVariables} lang="en" suppressHydrationWarning>
      <body className="app-bg font-body antialiased" suppressHydrationWarning>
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
