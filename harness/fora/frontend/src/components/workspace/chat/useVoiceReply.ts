"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { synthesizeVoiceSpeech } from "@/lib/api";
import { sanitizeVisibleText } from "@/lib/publicText";
import { toast } from "@/lib/toast";
import { getErrorMessage } from "@/lib/utils";

function visibleText(value: string): string {
  return sanitizeVisibleText(value).replace(/\s+/g, " ").trim();
}

function speakWithBrowserSpeech(
  text: string,
  onEnd?: () => void,
): boolean {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    return false;
  }
  try {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    if (onEnd) {
      utterance.onend = onEnd;
      utterance.onerror = onEnd;
    }
    window.speechSynthesis.speak(utterance);
    return true;
  } catch {
    return false;
  }
}

export function useVoiceReply(enabled: boolean) {
  const enabledRef = useRef(enabled);
  enabledRef.current = enabled;
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const spokenKeyRef = useRef<string>("");
  const activeIdRef = useRef<string | null>(null);
  const requestSeqRef = useRef(0);
  const [activeId, setActiveId] = useState<string | null>(null);

  const setActive = useCallback((id: string | null) => {
    activeIdRef.current = id;
    setActiveId(id);
  }, []);

  const stopAudio = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore
      }
    }
    const audio = audioRef.current;
    audioRef.current = null;
    if (!audio) return;
    try {
      audio.pause();
    } catch {
      // Ignore — playback may already be stopped.
    }
    try {
      const url = audio.src;
      audio.removeAttribute("src");
      audio.load();
      if (url.startsWith("blob:")) URL.revokeObjectURL(url);
    } catch {
      // Ignore cleanup failures.
    }
  }, []);

  const stop = useCallback(() => {
    requestSeqRef.current += 1;
    setActive(null);
    stopAudio();
  }, [setActive, stopAudio]);

  useEffect(() => {
    if (!enabled) stop();
  }, [enabled, stop]);

  useEffect(() => () => stop(), [stop]);

  const playNow = useCallback(
    async (messageId: string | null, text: string) => {
      const cleaned = visibleText(text).slice(0, 2000);
      if (!cleaned) return;
      const key = `${messageId ?? "latest"}:${cleaned.length}:${cleaned.slice(0, 64)}`;
      spokenKeyRef.current = key;
      const seq = requestSeqRef.current + 1;
      requestSeqRef.current = seq;
      stopAudio();
      setActive(messageId);
      try {
        const blob = await synthesizeVoiceSpeech(cleaned);
        if (requestSeqRef.current !== seq) return;
        if (blob.size === 0) {
          if (activeIdRef.current === messageId) setActive(null);
          return;
        }
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;
        audio.onended = () => {
          if (audioRef.current === audio) audioRef.current = null;
          URL.revokeObjectURL(url);
          if (activeIdRef.current === messageId) setActive(null);
        };
        audio.onerror = () => {
          if (audioRef.current === audio) audioRef.current = null;
          URL.revokeObjectURL(url);
          if (activeIdRef.current === messageId) setActive(null);
        };
        await audio.play();
      } catch (cause) {
        if (requestSeqRef.current !== seq) return;
        const spokeFallback = speakWithBrowserSpeech(cleaned, () => {
          if (activeIdRef.current === messageId) setActive(null);
        });
        if (spokeFallback) {
          return;
        }
        if (activeIdRef.current === messageId) setActive(null);
        throw cause;
      }
    },
    [setActive, stopAudio],
  );

  const speak = useCallback(
    (messageId: string | null, text: string) => {
      if (!enabledRef.current) return;
      const cleaned = visibleText(text).slice(0, 2000);
      if (!cleaned) return;
      const key = `${messageId ?? "latest"}:${cleaned.length}:${cleaned.slice(0, 64)}`;
      if (spokenKeyRef.current === key) return;
      void playNow(messageId, text).catch(() => {
        // Silent: auto voice reply must never break chat.
      });
    },
    [playNow],
  );

  const speakNow = useCallback(
    (messageId: string | null, text: string) => {
      if (!visibleText(text)) {
        toast.info("That message has no readable text.");
        return;
      }
      void playNow(messageId, text).catch((cause) => {
        toast.error(getErrorMessage(cause, "Could not read that message aloud."));
      });
    },
    [playNow],
  );

  return { speak, speakNow, stop, activeId };
}
