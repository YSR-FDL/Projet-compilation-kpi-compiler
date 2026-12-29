import { useCallback, useEffect, useState } from "react";
import type { Dispatch, SetStateAction } from "react";

function readFromStorage<T>(
  key: string,
  fallback: T,
  validate?: (value: unknown) => value is T,
): T {
  if (typeof window === "undefined") {
    return fallback;
  }
  try {
    const raw = window.localStorage.getItem(key);
    if (raw === null) {
      return fallback;
    }
    const parsed: unknown = JSON.parse(raw);
    if (validate && !validate(parsed)) {
      return fallback;
    }
    return parsed as T;
  } catch {
    return fallback;
  }
}

function writeToStorage<T>(key: string, value: T): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // Quota dépassé ou stockage désactivé : conserver l'état en mémoire sans planter
  }
}

/**
 * Hook React synchronisé avec localStorage, résilient aux erreurs de parsing
 * JSON, de quota ou de navigation privée.
 */
export function useLocalStorage<T>(
  key: string,
  initialValue: T,
  validate?: (value: unknown) => value is T,
): [T, Dispatch<SetStateAction<T>>] {
  const [storedValue, setStoredValue] = useState<T>(() =>
    readFromStorage(key, initialValue, validate),
  );

  const setValue: Dispatch<SetStateAction<T>> = useCallback(
    (updater) => {
      setStoredValue((prev) => {
        const next =
          typeof updater === "function"
            ? (updater as (prevState: T) => T)(prev)
            : updater;
        writeToStorage(key, next);
        return next;
      });
    },
    [key],
  );

  useEffect(() => {
    const handleStorage = (event: StorageEvent) => {
      if (event.key !== key) {
        return;
      }
      if (event.newValue === null) {
        setStoredValue(initialValue);
        return;
      }
      try {
        const parsed: unknown = JSON.parse(event.newValue);
        if (!validate || validate(parsed)) {
          setStoredValue(parsed as T);
        }
      } catch {
        // Ignorer une valeur corrompue provenant d'un autre onglet
      }
    };

    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, [initialValue, key, validate]);

  return [storedValue, setValue];
}
