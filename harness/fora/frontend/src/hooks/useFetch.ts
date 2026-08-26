"use client";

import { useCallback, useEffect, useRef } from "react";

type FetchInput = RequestInfo | URL;

export function useFetch() {
  const controllersRef = useRef<Set<AbortController>>(new Set());

  useEffect(
    () => () => {
      for (const controller of controllersRef.current) {
        controller.abort();
      }
      controllersRef.current.clear();
    },
    [],
  );

  return useCallback(async (input: FetchInput, init: RequestInit = {}) => {
    const controller = new AbortController();
    const upstream = init.signal;
    const abortRelay = () => controller.abort();
    controllersRef.current.add(controller);
    if (upstream) {
      if (upstream.aborted) {
        controller.abort();
      } else {
        upstream.addEventListener("abort", abortRelay, { once: true });
      }
    }

    try {
      return await fetch(input, { ...init, signal: controller.signal });
    } finally {
      if (upstream) {
        upstream.removeEventListener("abort", abortRelay);
      }
      controllersRef.current.delete(controller);
    }
  }, []);
}

