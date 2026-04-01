import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ToastViewport } from "@/components/common/ToastViewport";
import { ThemePreferenceController } from "@/components/layout/ThemePreferenceController";
import { WorkspaceAppearanceController } from "@/components/layout/WorkspaceAppearanceController";

import "./globals.css";

const spaceGrotesk = Space_Grotesk({ subsets: ["latin"], variable: "--font-display-loaded" });
const inter = Inter({ subsets: ["latin"], variable: "--font-body-loaded" });
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono-loaded" });

export const metadata: Metadata = {
  title: "Forge — AI Workspace",
  description: "Collaborative workspace powered by conversational AI",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${spaceGrotesk.variable} ${inter.variable} ${jetbrainsMono.variable}`} suppressHydrationWarning>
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
