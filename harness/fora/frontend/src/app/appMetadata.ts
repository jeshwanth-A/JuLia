import type { Metadata } from "next";

export const forgeIconMetadata = {
  icon: [{ url: "/icon.svg", type: "image/svg+xml" }],
  shortcut: [{ url: "/icon.svg", type: "image/svg+xml" }],
} satisfies Metadata["icons"];

export const metadata: Metadata = {
  title: "Forge — AI Workspace",
  description: "Collaborative workspace powered by conversational AI",
  icons: forgeIconMetadata,
};
