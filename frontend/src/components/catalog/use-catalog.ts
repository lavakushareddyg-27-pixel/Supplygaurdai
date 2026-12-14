import { useEffect, useState } from "react";
import { catalogRequest } from "@/lib/catalog";

type Result<T> = { path: string; data?: T; error?: string };

export function useCatalog<T>(path: string | null) {
  const [result, setResult] = useState<Result<T>>();
  const [revision, setRevision] = useState(0);
  function reload() {
    setResult(undefined);
    setRevision((v) => v + 1);
  }
  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await catalogRequest<T>(path, "GET", undefined, controller.signal);
        if (!controller.signal.aborted) setResult({ path, data });
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult({ path, error: error instanceof Error ? error.message : "Failed to load records." });
        }
      }
    }, 180);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [path, revision]);
  const current = result?.path === path ? result : undefined;
  return { data: current?.data, error: current?.error, reload };
}
