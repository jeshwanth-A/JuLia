"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "@/lib/toast";
import { readMicButtonSettings } from "./queryDefaults";

export const DIRECT_VOICE_RECORD_TOGGLE_EVENT = "fora:direct-voice-record-toggle";

export function requestDirectVoiceRecordToggle(inputId?: string): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent(DIRECT_VOICE_RECORD_TOGGLE_EVENT, {
      detail: inputId ? { inputId } : {},
    }),
  );
}

function pickRecorderMimeType(): { mimeType: string; extension: string } {
  if (typeof MediaRecorder === "undefined") {
    return { mimeType: "", extension: "webm" };
  }
  const candidates: Array<{ mimeType: string; extension: string }> = [
    { mimeType: "audio/webm;codecs=opus", extension: "webm" },
    { mimeType: "audio/webm", extension: "webm" },
    { mimeType: "audio/mp4", extension: "mp4" },
    { mimeType: "audio/ogg;codecs=opus", extension: "ogg" },
  ];
  for (const candidate of candidates) {
    try {
      if (MediaRecorder.isTypeSupported(candidate.mimeType)) {
        return candidate;
      }
    } catch {
      // Ignore and try the next candidate.
    }
  }
  return { mimeType: "", extension: "webm" };
}

export interface UseDirectVoiceRecordOptions {
  inputId?: string;
  disabled?: boolean;
  onAttachAudio: (file: File, options?: { autoSend?: boolean }) => void;
}

export function useDirectVoiceRecord({
  inputId,
  disabled = false,
  onAttachAudio,
}: UseDirectVoiceRecordOptions) {
  const [isRecording, setIsRecording] = useState(false);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const isRecordingRef = useRef(false);
  const onAttachAudioRef = useRef(onAttachAudio);
  onAttachAudioRef.current = onAttachAudio;

  const setIsRecordingBoth = useCallback((next: boolean) => {
    isRecordingRef.current = next;
    setIsRecording(next);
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
    if (!isRecordingRef.current) return;
    chunksRef.current = [];
    stopRecorder();
    setIsRecordingBoth(false);
  }, [setIsRecordingBoth, stopRecorder]);

  const toggle = useCallback(async () => {
    if (disabled) return;

    if (isRecordingRef.current) {
      const recorder = recorderRef.current;
      if (!recorder) {
        cancel();
        return;
      }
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

    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      toast.error("Microphone blocked — allow mic access and try again.");
      return;
    }

    const { mimeType, extension } = pickRecorderMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch {
      stopTracks();
      toast.error("Could not start audio recording.");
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
      toast.error("Audio recording failed.");
    };

    recorder.onstop = () => {
      if (recorderRef.current !== null && recorderRef.current !== recorder) {
        for (const track of stream.getTracks()) {
          try {
            track.stop();
          } catch {
            // Ignore — the track may already be stopped.
          }
        }
        return;
      }
      recorderRef.current = null;
      const chunks = chunksRef.current;
      chunksRef.current = [];
      stopTracks();
      setIsRecordingBoth(false);

      const effectiveMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(chunks, { type: effectiveMime });
      if (blob.size === 0) {
        toast.error("No audio recorded — try again.");
        return;
      }

      const timestamp = new Date()
        .toISOString()
        .replace(/[-:T.]/g, "")
        .slice(0, 14);
      const filename = `recording-${timestamp}.${extension}`;
      const file = new File([blob], filename, { type: effectiveMime });

      const micSettings = readMicButtonSettings();
      const autoSend = micSettings.autoSend;

      onAttachAudioRef.current(file, { autoSend });
      if (autoSend) {
        toast.info("Sending voice query…");
      } else {
        toast.info(`Attached recording ${filename}`);
      }
    };

    try {
      recorder.start();
    } catch {
      cancel();
      toast.error("Could not start audio recording.");
      return;
    }
    setIsRecordingBoth(true);
  }, [cancel, disabled, setIsRecordingBoth, stopTracks]);

  useEffect(() => {
    const handler = (event: Event) => {
      const detail = (event as CustomEvent<{ inputId?: unknown }>).detail;
      const target = typeof detail?.inputId === "string" ? detail.inputId.trim() : "";
      if (target && target !== inputId) return;
      void toggle();
    };
    window.addEventListener(DIRECT_VOICE_RECORD_TOGGLE_EVENT, handler as EventListener);
    return () => window.removeEventListener(DIRECT_VOICE_RECORD_TOGGLE_EVENT, handler as EventListener);
  }, [inputId, toggle]);

  useEffect(() => () => cancel(), [cancel]);

  return {
    isRecording,
    toggle,
    cancel,
  };
}
