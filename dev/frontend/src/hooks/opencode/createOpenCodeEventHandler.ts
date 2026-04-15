"use client";

import type { Dispatch, MutableRefObject, SetStateAction } from "react";

import { JULIA_RUNTIME_COPY } from "@/lib/juliaRuntime";
import type { Event, Message, Part, Permission, Session, Todo } from "@/types/opencode";

import { sortById, upsertById } from "./openCodeProviderUtils";

interface CreateOpenCodeEventHandlerOptions {
  activeSessionIdRef: MutableRefObject<string | null>;
  queuePart: (part: Part) => void;
  setConnected: Dispatch<SetStateAction<boolean>>;
  setStreaming: Dispatch<SetStateAction<boolean>>;
  setMessages: Dispatch<SetStateAction<Message[]>>;
  setParts: Dispatch<SetStateAction<Map<string, Part[]>>>;
  setPermissions: Dispatch<SetStateAction<Permission[]>>;
  setTodos: Dispatch<SetStateAction<Todo[]>>;
  setError: Dispatch<SetStateAction<string | null>>;
  setSessions: Dispatch<SetStateAction<Session[]>>;
  setSession: Dispatch<SetStateAction<Session | null>>;
}

export function createOpenCodeEventHandler({
  activeSessionIdRef,
  queuePart,
  setConnected,
  setStreaming,
  setMessages,
  setParts,
  setPermissions,
  setTodos,
  setError,
  setSessions,
  setSession,
}: CreateOpenCodeEventHandlerOptions) {
  return (event: Event) => {
    if (event.type === "server.connected") {
      setConnected(true);
      return;
    }
    if (event.type === "server.instance.disposed") {
      setConnected(false);
      setStreaming(false);
      return;
    }
    if (event.type === "message.updated") {
      if (event.properties.info.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setMessages((current) => upsertById(current, event.properties.info));
      return;
    }
    if (event.type === "message.removed") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setMessages((current) => current.filter((message) => message.id !== event.properties.messageID));
      setParts((current) => {
        const next = new Map(current);
        next.delete(event.properties.messageID);
        return next;
      });
      return;
    }
    if (event.type === "message.part.updated") {
      if (event.properties.part.sessionID !== activeSessionIdRef.current) {
        return;
      }
      queuePart(event.properties.part);
      return;
    }
    if (event.type === "message.part.removed") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setParts((current) => {
        const next = new Map(current);
        const existing = next.get(event.properties.messageID);
        if (!existing) {
          return next;
        }
        next.set(
          event.properties.messageID,
          existing.filter((part) => part.id !== event.properties.partID),
        );
        return next;
      });
      return;
    }
    if (event.type === "permission.updated") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setPermissions((current) => upsertById(current, event.properties));
      return;
    }
    if (event.type === "permission.replied") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setPermissions((current) => current.filter((permission) => permission.id !== event.properties.permissionID));
      return;
    }
    if (event.type === "todo.updated") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setTodos(sortById(event.properties.todos));
      return;
    }
    if (event.type === "session.status") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setStreaming(event.properties.status.type !== "idle");
      return;
    }
    if (event.type === "session.idle") {
      if (event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      setStreaming(false);
      return;
    }
    if (event.type === "session.error") {
      if (event.properties.sessionID && event.properties.sessionID !== activeSessionIdRef.current) {
        return;
      }
      const details = event.properties.error?.data;
      const message =
        details && typeof details === "object" && "message" in details && typeof details.message === "string"
          ? details.message
          : JULIA_RUNTIME_COPY.sessionError;
      setError(message);
      setStreaming(false);
      return;
    }
    if (event.type === "session.created") {
      setSessions((current) => upsertById(current, event.properties.info));
      return;
    }
    if (event.type === "session.updated") {
      setSessions((current) => upsertById(current, event.properties.info));
      if (event.properties.info.id === activeSessionIdRef.current) {
        setSession(event.properties.info);
      }
      return;
    }
    if (event.type === "session.deleted") {
      setSessions((current) => current.filter((entry) => entry.id !== event.properties.info.id));
      if (event.properties.info.id === activeSessionIdRef.current) {
        setSession(null);
        setMessages([]);
        setParts(new Map());
        setPermissions([]);
        setTodos([]);
      }
    }
  };
}
