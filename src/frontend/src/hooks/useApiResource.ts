import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/apiClient";

/**
 * Fetch a JSON resource, optionally re-polling it. Returns the latest data,
 * an error message, and a `reload` function. Polls keep the previous data
 * visible while refreshing.
 */
export function useApiResource<T>(path: string | null, pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const pathRef = useRef(path);
  pathRef.current = path;

  const reload = useCallback(async () => {
    const current = pathRef.current;
    if (!current) return;
    try {
      const result = await api.get<T>(current);
      if (pathRef.current === current) {
        setData(result);
        setError(null);
        setErrorStatus(null);
      }
    } catch (e) {
      if (pathRef.current === current) {
        setError((e as Error).message);
        setErrorStatus(e instanceof ApiError ? e.status : null);
      }
    } finally {
      if (pathRef.current === current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    setData(null);
    setLoading(Boolean(path));
    void reload();
    if (!path || !pollMs) return;
    const t = setInterval(() => void reload(), pollMs);
    return () => clearInterval(t);
  }, [path, pollMs, reload]);

  return { data, error, errorStatus, loading, reload, setData };
}
