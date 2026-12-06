"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

type ToastFn = (message: string, ms?: number) => void;
const ToastCtx = createContext<ToastFn>(() => {});

/** `const toast = useToast(); toast("Copied ✓")` */
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<{ text: string; id: number } | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const toast = useCallback<ToastFn>((text, ms = 1200) => {
    if (timer.current) clearTimeout(timer.current);
    setMsg({ text, id: Date.now() });
    timer.current = setTimeout(() => setMsg(null), ms);
  }, []);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  return (
    <ToastCtx.Provider value={toast}>
      {children}
      <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-6 z-[150] flex justify-center">
        {msg && (
          <div
            key={msg.id}
            className="t-mono rounded-sm border border-line bg-text px-4 py-2 text-bg"
            style={{ position: "fixed", left: "50%", bottom: 24, animation: "toast-in 160ms ease-out both" }}
          >
            {msg.text}
          </div>
        )}
      </div>
    </ToastCtx.Provider>
  );
}
