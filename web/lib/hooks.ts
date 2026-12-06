"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { ApiResult } from "./api";

/** True when the user prefers reduced motion. SSR-safe (false until mounted). */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  return reduced;
}

export type InViewOptions = { once?: boolean; rootMargin?: string; threshold?: number };

/** IntersectionObserver hook. Attach `ref` to an element; `inView` flips true on entry. */
export function useInView<T extends Element = HTMLDivElement>(opts: InViewOptions = {}) {
  const { once = true, rootMargin = "0px 0px -8% 0px", threshold = 0.1 } = opts;
  const ref = useRef<T | null>(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (typeof IntersectionObserver === "undefined") {
      setInView(true);
      return;
    }
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            setInView(true);
            if (once) io.disconnect();
          } else if (!once) {
            setInView(false);
          }
        }
      },
      { rootMargin, threshold },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [once, rootMargin, threshold]);
  return { ref, inView };
}

export type PollingOptions = { pauseWhenHidden?: boolean; enabled?: boolean };

export type PollingState<T> = {
  data: T | null;
  loading: boolean;
  /** epoch ms of the last completed call, null before the first one */
  updatedAt: number | null;
  refresh: () => void;
};

/**
 * Calls `fn` immediately and then every `ms`. Pauses while the tab is hidden
 * (default) and resumes with an immediate call on becoming visible. `fn` must not throw
 * (api.ts functions never do); a throw is swallowed and leaves `data` unchanged.
 */
export function usePolling<T>(
  fn: () => Promise<T>,
  ms: number,
  { pauseWhenHidden = true, enabled = true }: PollingOptions = {},
): PollingState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [updatedAt, setUpdatedAt] = useState<number | null>(null);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  const tickRef = useRef<() => void>(() => {});

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let inflight = false;

    const schedule = () => {
      if (!alive) return;
      if (timer) clearTimeout(timer);
      timer = setTimeout(tick, ms);
    };
    const tick = async () => {
      if (!alive || inflight) return;
      if (pauseWhenHidden && document.visibilityState === "hidden") return; // resumed by visibilitychange
      inflight = true;
      try {
        const next = await fnRef.current();
        if (alive) {
          setData(next);
          setUpdatedAt(Date.now());
        }
      } catch {
        /* keep previous data */
      } finally {
        inflight = false;
        if (alive) {
          setLoading(false);
          schedule();
        }
      }
    };
    const onVisibility = () => {
      if (document.visibilityState === "visible") void tick();
      else if (timer) clearTimeout(timer);
    };
    tickRef.current = () => void tick();
    void tick();
    if (pauseWhenHidden) document.addEventListener("visibilitychange", onVisibility);
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [ms, pauseWhenHidden, enabled]);

  const refresh = useCallback(() => tickRef.current(), []);
  return { data, loading, updatedAt, refresh };
}

export type ApiState<T> = {
  /** null until the first response arrives */
  result: ApiResult<T> | null;
  loading: boolean;
  reload: () => void;
};

/** One-shot API call on mount (and when `deps` change). Never throws. */
export function useApi<T>(fn: () => Promise<ApiResult<T>>, deps: ReadonlyArray<unknown> = []): ApiState<T> {
  const [result, setResult] = useState<ApiResult<T> | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);
  const fnRef = useRef(fn);
  fnRef.current = fn;
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fnRef
      .current()
      .then((r) => {
        if (alive) setResult(r);
      })
      .catch(() => {
        if (alive) setResult({ ok: false, offline: true, status: null, error: "request failed", body: null });
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nonce, ...deps]);
  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { result, loading, reload };
}
