"use client";

import { useCallback, useEffect, useState } from "react";

import {
  getPublishSurfaceSelection,
  PUBLISH_SURFACES_CHANGED_EVENT,
  setPublishSurfaceEnabled,
  setPublishSurfaceSelection,
  type PublishSurfaceId,
  type PublishSurfaceSelection,
} from "@/lib/publishSurfaces";

export function usePublishSurfaces() {
  const [selection, setSelection] = useState<PublishSurfaceSelection>(() => getPublishSurfaceSelection());

  useEffect(() => {
    const sync = () => setSelection(getPublishSurfaceSelection());
    window.addEventListener(PUBLISH_SURFACES_CHANGED_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(PUBLISH_SURFACES_CHANGED_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const setEnabled = useCallback((id: PublishSurfaceId, enabled: boolean) => {
    setSelection(setPublishSurfaceEnabled(id, enabled));
  }, []);

  const replaceSelection = useCallback((next: PublishSurfaceSelection) => {
    setSelection(setPublishSurfaceSelection(next));
  }, []);

  return {
    selection,
    setEnabled,
    replaceSelection,
  };
}
