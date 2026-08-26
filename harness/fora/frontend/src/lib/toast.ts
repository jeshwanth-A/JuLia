export type ToastTone = "success" | "error" | "info" | "warning";

export interface ToastPayload {
  message: string;
  tone?: ToastTone;
}

export const TOAST_EVENT = "julia:toast";

export function emitToast(payload: ToastPayload): void {
  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(new CustomEvent<ToastPayload>(TOAST_EVENT, { detail: payload }));
}

export const toast = {
  success(message: string): void {
    emitToast({ message, tone: "success" });
  },
  error(message: string): void {
    emitToast({ message, tone: "error" });
  },
  info(message: string): void {
    emitToast({ message, tone: "info" });
  },
  warning(message: string): void {
    emitToast({ message, tone: "warning" });
  },
};
