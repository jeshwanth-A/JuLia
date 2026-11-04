"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { transcribeVoiceAudio } from "@/lib/api";
import { toast } from "@/lib/toast";

export const QUERY_MIC_TOGGLE_EVENT = "fora:query-mic-toggle";

export function requestQueryMicToggle(inputId?: string): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent(QUERY_MIC_TOGGLE_EVENT, {
      detail: inputId ? { inputId } : {},
    }),
  );
}

export type QueryMicPhase = "idle" | "recording" | "transcribing";

function pickRecorderMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/mp4",
    "audio/ogg;codecs=opus",
  ];
  for (const candidate of candidates) {
    try {
      if (MediaRecorder.isTypeSupported(candidate)) return candidate;
    } catch {
      // Ignore and try the next candidate.
    }
  }
  return "";
}

async function blobToBase64(blob: Blob): Promise<string> {
  const buffer = await blob.arrayBuffer();
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + chunkSize));
  }
  return btoa(binary);
}

export interface UseQueryMicOptions {
  inputId: string;
  disabled?: boolean;
  sttModel?: string;
  onTranscript: (text: string) => void;
}

export function useQueryMic({ inputId, disabled = false, sttModel, onTranscript }: UseQueryMicOptions) {
  const [phase, setPhase] = useState<QueryMicPhase>("idle");
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const phaseRef = useRef<QueryMicPhase>("idle");
  const startingRef = useRef(false);
  const onTranscriptRef = useRef(onTranscript);
  onTranscriptRef.current = onTranscript;
  const sttModelRef = useRef(sttModel);
  sttModelRef.current = sttModel;

  const setPhaseBoth = useCallback((next: QueryMicPhase) => {
    phaseRef.current = next;
    setPhase(next);
  }, []);

  const stopTracks = useCallback(() => {
    for (const track of streamRef.current?.getTracks() ?? []) {
      try {
        track.stop();
      } catch {
        // Ignore — the track may already be stopped.
      }
    }
    streamRef.current = null;
  }, []);

  const stopRecorder = useCallback(() => {
    const recorder = recorderRef.current;
    recorderRef.current = null;
    if (!recorder) {
      stopTracks();
      return;
    }
    try {
      if (recorder.state !== "inactive") {
        recorder.stop();
      } else {
        stopTracks();
      }
    } catch {
      stopTracks();
    }
  }, [stopTracks]);

  const cancel = useCallback(() => {
    if (phaseRef.current === "idle") return;
    chunksRef.current = [];
    stopRecorder();
    setPhaseBoth("idle");
  }, [setPhaseBoth, stopRecorder]);

  const toggle = useCallback(async () => {
    if (disabled) return;
    if (phaseRef.current === "transcribing") return;

    if (phaseRef.current === "recording") {
      const recorder = recorderRef.current;
      if (!recorder) {
        cancel();
        return;
      }
      setPhaseBoth("transcribing");
      try {
        if (recorder.state !== "inactive") {
          recorder.stop();
        } else {
          cancel();
        }
      } catch {
        cancel();
      }
      return;
    }

    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      toast.error("This browser does not allow microphone recording.");
      return;
    }
    if (typeof MediaRecorder === "undefined") {
      toast.error("This browser does not allow microphone recording.");
      return;
    }
    if (startingRef.current) return;

    let stream: MediaStream;
    startingRef.current = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast.error("Microphone blocked — allow mic access and try again.");
      return;
    } finally {
      startingRef.current = false;
    }

    const mimeType = pickRecorderMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch {
      stopTracks();
      toast.error("Could not start the microphone.");
      return;
    }

    chunksRef.current = [];
    streamRef.current = stream;
    recorderRef.current = recorder;

    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) {
        chunksRef.current.push(event.data);
      }
    };

    recorder.onerror = () => {
      cancel();
      toast.error("Microphone recording failed.");
    };

    recorder.onstop = () => {
      recorderRef.current = null;
      const chunks = chunksRef.current;
      chunksRef.current = [];
      stopTracks();
      if (phaseRef.current !== "transcribing") {
        setPhaseBoth("idle");
        return;
      }
      const blob = new Blob(chunks, { type: recorder.mimeType || mimeType || "audio/webm" });
      if (blob.size === 0) {
        setPhaseBoth("idle");
        toast.error("Heard nothing — try again.");
        return;
      }
      void (async () => {
        try {
          const base64 = await blobToBase64(blob);
          const { text } = await transcribeVoiceAudio({
            audio: base64,
            mime: blob.type || "audio/webm",
            model: sttModelRef.current,
          });
          const cleaned = String(text ?? "").trim();
          if (!cleaned) {
            toast.info("Heard nothing — try again.");
            return;
          }
          onTranscriptRef.current(cleaned);
        } catch (cause) {
          const message = cause instanceof Error ? cause.message : "Transcription failed.";
          toast.error(message);
        } finally {
          setPhaseBoth("idle");
        }
      })();
    };

    try {
      recorder.start();
    } catch {
      cancel();
      toast.error("Could not start the microphone.");
      return;
    }
    setPhaseBoth("recording");
  }, [cancel, disabled, setPhaseBoth, stopTracks]);

  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<{ inputId?: unknown }>).detail;
      const target = typeof detail?.inputId === "string" ? detail.inputId.trim() : "";
      if (target && target !== inputId) return;
      void toggle();
    };
    window.addEventListener(QUERY_MIC_TOGGLE_EVENT, handler as EventListener);
    return () => window.removeEventListener(QUERY_MIC_TOGGLE_EVENT, handler as EventListener);
  }, [inputId, toggle]);

  useEffect(() => () => cancel(), [cancel]);

  return { phase, toggle, cancel };
}
