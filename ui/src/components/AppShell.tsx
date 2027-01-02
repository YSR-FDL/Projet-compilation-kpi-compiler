/*
 * Theme switch adapted from Uiverse.io by jubayer-10 - https://uiverse.io/jubayer-10/lovely-treefrog-86
 * MIT License, Copyright (c) jubayer-10 (MD Jubayer Hossain)
 *
 * Play/Pause toggle adapted from Uiverse.io by bbaginuk - https://uiverse.io/bbaginuk/quiet-lionfish-18
 * MIT License, Copyright (c) bbaginuk
 *
 * Sidebar navigation adapted from Uiverse.io by bob_3989 - https://uiverse.io/bob_3989/wonderful-walrus-98
 * MIT License, Copyright (c) bob_3989 (Bob Bigsmuth)
 *
 * Burger toggle adapted from Uiverse.io by Cevorob - https://uiverse.io/Cevorob/good-wolverine-51
 * MIT License, Copyright (c) Cevorob (Cevorob)
 */
import { useEffect, useId } from "react";
import type { ReactNode } from "react";
import { BackgroundCanvas } from "./BackgroundCanvas";
import Icon, { type IconName } from "./Icon";
import { useLocalStorage } from "../hooks/useLocalStorage";
import type { ThemeMode, ViewId } from "../types/ui";

export type ApiConnectionStatus = "checking" | "online" | "mocked" | "no-llm" | "offline";

export interface AppShellProps {
  activeView: ViewId;
  onSelectView: (view: ViewId) => void;
  theme: ThemeMode;
  onToggleTheme: () => void;
  bgPaused: boolean;
  onToggleBgPaused: () => void;
  apiStatus: ApiConnectionStatus;
  mockedModules?: string[];
  onRetryConnection: () => void;
  pendingValidationCount?: number;
  databaseName?: string | null;
  databaseDialect?: string | null;
  children: ReactNode;
}

interface NavConfig {
  id: ViewId;
  label: string;
  shortLabel: string;
  shortcut: string;
  icon: IconName;
}

const SIDEBAR_COLLAPSED_STORAGE_KEY = "kpi-compiler.sidebar-collapsed.v1";

const NAV_ITEMS: readonly NavConfig[] = [
  {
    id: "ask",
    label: "Accueil",
    shortLabel: "Accueil",
    shortcut: "1",
    icon: "home",
  },
  {
    id: "schema",
    label: "Schéma BDD",
    shortLabel: "Schéma",
    shortcut: "2",
    icon: "database",
  },
  {
    id: "validation",
    label: "Validation",
    shortLabel: "Validation",
    shortcut: "3",
    icon: "check",
  },
  {
    id: "history",
    label: "Historique",
    shortLabel: "Historique",
    shortcut: "4",
    icon: "history",
  },
];

const SHORTCUT_TO_VIEW: Record<string, ViewId> = {
  "1": "ask",
  "2": "schema",
  "3": "validation",
  "4": "history",
};

function isBoolean(value: unknown): value is boolean {
  return typeof value === "boolean";
}

function isEditableElement(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tag = target.tagName;
  if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") {
    return true;
  }
  if (target.isContentEditable) {
    return true;
  }
  return Boolean(target.closest("[contenteditable='true']"));
}

export default function AppShell({
  activeView,
  onSelectView,
  theme,
  onToggleTheme,
  bgPaused,
  onToggleBgPaused,
  apiStatus,
  mockedModules = [],
  onRetryConnection,
  pendingValidationCount = 0,
  databaseName = null,
  databaseDialect = null,
  children,
}: AppShellProps) {
  const burgerId = useId();
  const [sidebarCollapsed, setSidebarCollapsed] = useLocalStorage<boolean>(
    SIDEBAR_COLLAPSED_STORAGE_KEY,
    typeof window !== "undefined" && window.innerWidth <= 860,
    isBoolean,
  );

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !sidebarCollapsed) {
        if (typeof window !== "undefined" && window.innerWidth <= 860) {
          setSidebarCollapsed(true);
        }
        return;
      }
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) {
        return;
      }
      if (isEditableElement(event.target)) {
        return;
      }
      const nextView = SHORTCUT_TO_VIEW[event.key];
      if (nextView) {
        event.preventDefault();
        onSelectView(nextView);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onSelectView, setSidebarCollapsed, sidebarCollapsed]);

  const handleSelectNav = (view: ViewId) => {
    onSelectView(view);
    if (typeof window !== "undefined" && window.innerWidth <= 860) {
      setSidebarCollapsed(true);
    }
  };

  const statusConfig = (() => {
    switch (apiStatus) {
      case "online":
        return {
          dotClass: "status-dot is-success",
          label: "API en ligne",
          title: "Actualiser l'état de l'API",
        };
      case "mocked":
        return {
          dotClass: "status-dot is-warning",
          label: "Mode aperçu",
          title:
            mockedModules.length > 0
              ? `Modules simulés : ${mockedModules.join(", ")}. Actualiser l'état de l'API`
              : "API en mode aperçu. Actualiser l'état de l'API",
        };
      case "no-llm":
        return {
          dotClass: "status-dot is-warning",
          label: "LLM hors ligne",
          title:
            "Ollama ne répond pas ou le modèle n'est pas installé : questions simples uniquement. Actualiser l'état",
        };
      case "offline":
        return {
          dotClass: "status-dot is-danger",
          label: "API hors ligne",
          title: "API hors ligne. Vérifier la connexion",
        };
      case "checking":
      default:
        return {
          dotClass: "status-dot",
          label: "Connexion…",
          title: "Vérification de la connexion à l'API",
        };
    }
  })();

  const renderBadge = (id: ViewId) => {
    if (id === "validation" && pendingValidationCount > 0) {
      return (
        <span
          className="nav-badge is-warning"
          aria-label={`${pendingValidationCount} validations en attente`}
        >
          {pendingValidationCount}
        </span>
      );
    }
    return null;
  };

  return (
    <>
      <BackgroundCanvas paused={bgPaused} />

      <div
        className={`app-shell${sidebarCollapsed ? " is-sidebar-collapsed" : ""}`}
      >
        <div className="sidebar-dock">
          <aside
            className={`app-sidebar uiv-card${sidebarCollapsed ? " is-collapsed" : ""}`}
            aria-label="Navigation principale"
          >
            <div className="sidebar-header">
              <label
                className="uiv-burger"
                htmlFor={burgerId}
                title={
                  sidebarCollapsed
                    ? "Ouvrir la navigation"
                    : "Réduire la navigation"
                }
              >
                <input
                  type="checkbox"
                  id={burgerId}
                  checked={!sidebarCollapsed}
                  onChange={() => setSidebarCollapsed((prev) => !prev)}
                  aria-expanded={!sidebarCollapsed}
                  aria-label={
                    sidebarCollapsed
                      ? "Ouvrir la navigation"
                      : "Réduire la navigation"
                  }
                />
                <span />
                <span />
                <span />
              </label>
              <span className="sidebar-brand">KPI Compiler</span>
            </div>

            <div className="sidebar-body" aria-hidden={sidebarCollapsed}>
              <div className="sidebar-body-inner">
                <nav
                  className="sidebar-nav uiv-nav-list"
                  aria-label="Vues de l'application"
                >
                  {NAV_ITEMS.map((item, idx) => {
                    const isActive = activeView === item.id;
                    const debrisCount = idx % 2 === 0 ? 3 : 2;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        className={`uiv-vtab${isActive ? " is-active" : ""}`}
                        onClick={() => handleSelectNav(item.id)}
                        aria-current={isActive ? "page" : undefined}
                        tabIndex={sidebarCollapsed ? -1 : 0}
                        title={`${item.label} (Touche ${item.shortcut})`}
                      >
                        {isActive && (
                          <span className="uiv-vtab-bar" aria-hidden="true" />
                        )}
                        <span className="nav-item-label">{item.label}</span>
                        {renderBadge(item.id)}
                        <kbd className="nav-kbd" aria-hidden="true">
                          {item.shortcut}
                        </kbd>
                        {Array.from({ length: debrisCount }).map((_, dIdx) => (
                          <span
                            key={dIdx}
                            className="uiv-vtab-debris"
                            aria-hidden="true"
                          />
                        ))}
                      </button>
                    );
                  })}
                </nav>

                <div className="sidebar-footer">
                  {databaseName ? (
                    <div
                      className="sidebar-status-row"
                      title="Base de données active"
                    >
                      <span className="mono truncate">{databaseName}</span>
                      {databaseDialect ? <span>{databaseDialect}</span> : null}
                    </div>
                  ) : null}

                  <button
                    type="button"
                    className="text-btn sidebar-api-btn"
                    onClick={onRetryConnection}
                    title={statusConfig.title}
                    tabIndex={sidebarCollapsed ? -1 : 0}
                    aria-label={`${statusConfig.label}. Vérifier la connexion`}
                  >
                    <span
                      className={statusConfig.dotClass}
                      aria-hidden="true"
                    />
                    <span className="truncate">{statusConfig.label}</span>
                  </button>

                  <div className="sidebar-controls-row">
                    <label
                      className="uiv-play-toggle"
                      title={
                        bgPaused
                          ? "Reprendre l'animation de fond"
                          : "Mettre l'animation de fond en pause"
                      }
                    >
                      <input
                        type="checkbox"
                        checked={!bgPaused}
                        onChange={onToggleBgPaused}
                        tabIndex={sidebarCollapsed ? -1 : 0}
                        aria-label={
                          bgPaused
                            ? "Reprendre l'animation de fond"
                            : "Mettre l'animation de fond en pause"
                        }
                      />
                      <svg
                        className="uiv-play-icon"
                        xmlns="http://www.w3.org/2000/svg"
                        height="1em"
                        viewBox="0 0 384 512"
                        aria-hidden="true"
                      >
                        <path d="M73 39c-14.8-9.1-33.4-9.4-48.5-.9S0 62.6 0 80V432c0 17.4 9.4 33.4 24.5 41.9s33.7 8.1 48.5-.9L361 297c14.3-8.7 23-24.2 23-41s-8.7-32.2-23-41L73 39z" />
                      </svg>
                      <svg
                        className="uiv-pause-icon"
                        xmlns="http://www.w3.org/2000/svg"
                        height="1em"
                        viewBox="0 0 320 512"
                        aria-hidden="true"
                      >
                        <path d="M48 64C21.5 64 0 85.5 0 112V400c0 26.5 21.5 48 48 48H80c26.5 0 48-21.5 48-48V112c0-26.5-21.5-48-48-48H48zm192 0c-26.5 0-48 21.5-48 48V400c0 26.5 21.5 48 48 48h32c26.5 0 48-21.5 48-48V112c0-26.5-21.5-48-48-48H240z" />
                      </svg>
                    </label>

                    <label
                      className="uiv-theme-switch"
                      title={
                        theme === "dark"
                          ? "Passer au thème clair"
                          : "Passer au thème sombre"
                      }
                    >
                      <input
                        className="uiv-theme-switch-input"
                        type="checkbox"
                        checked={theme === "dark"}
                        onChange={onToggleTheme}
                        tabIndex={sidebarCollapsed ? -1 : 0}
                        aria-label={
                          theme === "dark"
                            ? "Passer au thème clair"
                            : "Passer au thème sombre"
                        }
                      />
                      <span
                        className="uiv-theme-switch-track"
                        aria-hidden="true"
                      />
                      <svg
                        viewBox="0 0 24 24"
                        xmlns="http://www.w3.org/2000/svg"
                        className="uiv-theme-switch-sun"
                        aria-hidden="true"
                      >
                        <path d="M12,17c-2.76,0-5-2.24-5-5s2.24-5,5-5,5,2.24,5,5-2.24,5-5,5ZM13,0h-2V5h2V0Zm0,19h-2v5h2v-5ZM5,11H0v2H5v-2Zm19,0h-5v2h5v-2Zm-2.81-6.78l-1.41-1.41-3.54,3.54,1.41,1.41,3.54-3.54ZM7.76,17.66l-1.41-1.41-3.54,3.54,1.41,1.41,3.54-3.54Zm0-11.31l-3.54-3.54-1.41,1.41,3.54,3.54,1.41-1.41Zm13.44,13.44l-3.54-3.54-1.41,1.41,3.54,3.54,1.41-1.41Z" />
                      </svg>
                      <svg
                        viewBox="0 0 24 24"
                        xmlns="http://www.w3.org/2000/svg"
                        className="uiv-theme-switch-moon"
                        aria-hidden="true"
                      >
                        <path d="M12.009,24A12.067,12.067,0,0,1,.075,10.725,12.121,12.121,0,0,1,10.1.152a13,13,0,0,1,5.03.206,2.5,2.5,0,0,1,1.8,1.8,2.47,2.47,0,0,1-.7,2.425c-4.559,4.168-4.165,10.645.807,14.412h0a2.5,2.5,0,0,1-.7,4.319A13.875,13.875,0,0,1,12.009,24Zm.074-22a10.776,10.776,0,0,0-1.675.127,10.1,10.1,0,0,0-8.344,8.8A9.928,9.928,0,0,0,4.581,18.7a10.473,10.473,0,0,0,11.093,2.734.5.5,0,0,0,.138-.856h0C9.883,16.1,9.417,8.087,14.865,3.124a.459.459,0,0,0,.127-.465.491.491,0,0,0-.356-.362A10.68,10.68,0,0,0,12.083,2ZM20.5,12a1,1,0,0,1-.97-.757l-.358-1.43L17.74,9.428a1,1,0,0,1,.035-1.94l1.4-.325.351-1.406a1,1,0,0,1,1.94,0l.355,1.418,1.418.355a1,1,0,0,1,0,1.94l-1.418.355-.355,1.418A1,1,0,0,1,20.5,12ZM16,14a1,1,0,0,0,2,0A1,1,0,0,1,16,14Zm6,4a1,1,0,0,0,2,0A1,1,0,0,1,22,18Z" />
                      </svg>
                    </label>
                  </div>
                </div>
              </div>
            </div>
          </aside>
        </div>

        <div className="app-main">
          <main className="app-content">
            <div className="view-stage" key={activeView}>
              {children}
            </div>
          </main>
        </div>
      </div>

      <nav className="mobile-nav" aria-label="Navigation mobile">
        {NAV_ITEMS.map((item) => {
          const isActive = activeView === item.id;
          const badge = renderBadge(item.id);
          return (
            <button
              key={item.id}
              type="button"
              className={`mobile-nav-item${isActive ? " is-active" : ""}`}
              onClick={() => onSelectView(item.id)}
              aria-current={isActive ? "page" : undefined}
            >
              <Icon name={item.icon} />
              <span className="mobile-nav-label">
                <span className="truncate">{item.shortLabel}</span>
                {badge}
              </span>
            </button>
          );
        })}
      </nav>
    </>
  );
}
