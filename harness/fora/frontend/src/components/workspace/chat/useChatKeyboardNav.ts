import { useEffect, useRef, useState } from "react";
import type { Message } from "@/types/opencode";

export function useChatKeyboardNav(messages: Message[], autoScrollEnabled: boolean = true) {
  const [focusedIndex, setFocusedIndex] = useState<number | null>(null);
  const [isFocusedMode, setIsFocusedMode] = useState(false);
  const messageRefs = useRef<(HTMLDivElement | null)[]>([]);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const handleGlobalKeyDown = (e: KeyboardEvent) => {
      if (
        document.activeElement instanceof HTMLInputElement ||
        document.activeElement instanceof HTMLTextAreaElement ||
        document.activeElement?.getAttribute("contenteditable") === "true"
      ) {
        return;
      }

      if (e.ctrlKey || e.metaKey || e.altKey) {
        return;
      }

      const maxIndex = messages.length - 1;
      const container = scrollContainerRef.current;

      switch (e.key) {
        case "a":
          if (maxIndex < 0) return;
          e.preventDefault();
          setFocusedIndex((prev) => {
            const next = prev === null ? maxIndex : Math.max(0, prev - 1);
            messageRefs.current[next]?.scrollIntoView({ behavior: "smooth", block: "center" });
            return next;
          });
          break;
        case "s":
          if (maxIndex < 0) return;
          e.preventDefault();
          setFocusedIndex((prev) => {
            const next = prev === null ? 0 : Math.min(maxIndex, prev + 1);
            messageRefs.current[next]?.scrollIntoView({ behavior: "smooth", block: "center" });
            return next;
          });
          break;
        case "d":
          e.preventDefault();
          setFocusedIndex(null);
          messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
          break;
        case "f":
          e.preventDefault();
          setIsFocusedMode((prev) => !prev);
          break;
        case "PageDown":
          if (!container) return;
          e.preventDefault();
          container.scrollBy({
            top: Math.max(220, Math.floor(container.clientHeight * 0.9)),
            behavior: "smooth",
          });
          break;
        case "PageUp":
          if (!container) return;
          e.preventDefault();
          container.scrollBy({
            top: -Math.max(220, Math.floor(container.clientHeight * 0.9)),
            behavior: "smooth",
          });
          break;
      }
    };

    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => window.removeEventListener("keydown", handleGlobalKeyDown);
  }, [messages.length]);

  // Scroll to bottom when focusedIndex is null or when a new message is added
  const latestMessageRef = useRef<Message | null>(null);
  
  useEffect(() => {
    const latestMessage = messages[messages.length - 1] ?? null;
    const isContentUpdated = latestMessageRef.current !== latestMessage;
    latestMessageRef.current = latestMessage;

    if (focusedIndex === null && autoScrollEnabled && isContentUpdated) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, focusedIndex, autoScrollEnabled]);

  return {
    focusedIndex,
    isFocusedMode,
    messageRefs,
    messagesEndRef,
    scrollContainerRef,
  };
}
