import { useCallback, useEffect, useRef } from "react";
import type { ThemeMode } from "../types/ui";
import { useLocalStorage } from "./useLocalStorage";

const THEME_STORAGE_KEY = "kpi-compiler.theme.v1";

function isThemeMode(value: unknown): value is ThemeMode {
  return value === "light" || value === "dark";
}

/**
 * Gère le thème clair / sombre persisté dans localStorage.
 * Désactive proprement les transitions CSS durant la bascule via
 * `[data-theme-switching]` + reflow forcé + nettoyage sur la frame suivante.
 */
export function useTheme() {
  const [theme, setStoredTheme] = useLocalStorage<ThemeMode>(
    THEME_STORAGE_KEY,
    "light",
    isThemeMode,
  );
  const rafRef = useRef<number | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    return () => {
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
      }
      document.documentElement.removeAttribute("data-theme-switching");
    };
  }, []);

  const applyThemeWithInstantFlip = useCallback(
    (next: ThemeMode) => {
      const root = document.documentElement;
      if (rafRef.current !== null) {
        window.cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }

      root.setAttribute("data-theme-switching", "");
      root.dataset.theme = next;
      // Reflow synchrone pour appliquer les variables du nouveau thème sans animer
      void document.body.offsetHeight;

      setStoredTheme(next);

      rafRef.current = window.requestAnimationFrame(() => {
        root.removeAttribute("data-theme-switching");
        rafRef.current = null;
      });
    },
    [setStoredTheme],
  );

  const toggleTheme = useCallback(() => {
    applyThemeWithInstantFlip(theme === "dark" ? "light" : "dark");
  }, [applyThemeWithInstantFlip, theme]);

  return {
    theme,
    setTheme: applyThemeWithInstantFlip,
    toggleTheme,
  };
}
