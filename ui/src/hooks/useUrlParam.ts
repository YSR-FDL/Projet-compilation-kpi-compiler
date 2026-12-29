import { useCallback, useEffect, useState } from "react";

type HistoryMode = "replace" | "push";

interface UseUrlParamOptions<T extends string | null> {
  validate?: (raw: string) => raw is Exclude<T, null>;
  historyMode?: HistoryMode;
}

function readParam<T extends string | null>(
  key: string,
  defaultValue: T,
  validate?: (raw: string) => raw is Exclude<T, null>,
): T {
  if (typeof window === "undefined") {
    return defaultValue;
  }
  const raw = new URLSearchParams(window.location.search).get(key);
  if (raw === null) {
    return defaultValue;
  }
  if (validate) {
    return validate(raw) ? raw : defaultValue;
  }
  return raw as T;
}

function writeParam(
  key: string,
  value: string | null,
  defaultValue: string | null,
  historyMode: HistoryMode,
): void {
  if (typeof window === "undefined") {
    return;
  }
  const url = new URL(window.location.href);
  if (value === null || value === defaultValue) {
    url.searchParams.delete(key);
  } else {
    url.searchParams.set(key, value);
  }
  const next = `${url.pathname}${url.search}${url.hash}`;
  const current = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  if (next === current) {
    return;
  }
  if (historyMode === "push") {
    window.history.pushState(null, "", next);
  } else {
    window.history.replaceState(null, "", next);
  }
}

/** Synchronise un paramètre de vue avec l'URL sans écraser les autres paramètres. */
export function useUrlParam<T extends string | null>(
  key: string,
  defaultValue: T,
  options?: UseUrlParamOptions<T>,
): [T, (next: T) => void] {
  const validate = options?.validate;
  const historyMode = options?.historyMode ?? "replace";

  const [value, setValue] = useState<T>(() =>
    readParam(key, defaultValue, validate),
  );

  useEffect(() => {
    const handlePopState = () => {
      setValue(readParam(key, defaultValue, validate));
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, [key, defaultValue, validate]);

  const updateValue = useCallback(
    (next: T) => {
      setValue(next);
      writeParam(key, next, defaultValue, historyMode);
    },
    [key, defaultValue, historyMode],
  );

  return [value, updateValue];
}
