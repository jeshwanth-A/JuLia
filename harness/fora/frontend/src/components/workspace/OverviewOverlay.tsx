"use client";

import type { ReactNode } from "react";

import { CenteredOverlay } from "./CenteredOverlay";

interface OverviewOverlayProps {
  title: string;
  subtitle?: string;
  open: boolean;
  onClose: () => void;
  children: ReactNode;
}

export function OverviewOverlay({ title, subtitle, open, onClose, children }: OverviewOverlayProps) {
  return (
    <CenteredOverlay
      closeLabel="Close overview"
      onClose={onClose}
      open={open}
      size="standard"
      subtitle={subtitle}
      title={title}
    >
      {children}
    </CenteredOverlay>
  );
}
