import { useEffect, useState } from "react";

/**
 * useState that survives a reload, kept in this browser's localStorage only (never sent anywhere).
 * `sanitize` turns whatever was stored (possibly from an older version) into a valid value.
 */
export function useStoredState<T>(key: string, initial: T, sanitize: (raw: unknown) => T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw === null ? initial : sanitize(JSON.parse(raw));
    } catch {
      return initial;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // storage full or disabled: the app still works, it just won't remember
    }
  }, [key, value]);

  return [value, setValue] as const;
}
