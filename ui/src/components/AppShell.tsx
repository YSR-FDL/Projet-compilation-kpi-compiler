import { useEffect } from "react";
import type { ReactNode } from "react";
import { BackgroundCanvas } from "./BackgroundCanvas";
import Icon, { type IconName } from "./Icon";
import { useLocalStorage } from "../hooks/useLocalStorage";
import type { ThemeMode, ViewId } from "../types/ui";

export type ApiConnectionStatus = "checking" | "online" | "mocked" | "offline";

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
  historyCount?: number;
  databaseLabel?: string | null;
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
  historyCount = 0,
  databaseLabel = null,
  children,
}: AppShellProps) {
  const [sidebarCollapsed, setSidebarCollapsed] = useLocalStorage<boolean>(
    SIDEBAR_COLLAPSED_STORAGE_KEY,
    false,
    isBoolean,
  );

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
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
  }, [onSelectView]);

  const statusConfig = (() => {
    switch (apiStatus) {
      case "online":
        return {
          dotClass: "status-dot is-success",
          label: "API en ligne",
          title: "Backend connecté · Cliquer pour actualiser",
        };
      case "mocked":
        return {
          dotClass: "status-dot is-warning",
          label: "Mode aperçu",
          title:
            mockedModules.length > 0
              ? `API connectée avec modules simulés (${mockedModules.join(", ")}) · Cliquer pour actualiser`
              : "API connectée en mode aperçu · Cliquer pour actualiser",
        };
      case "offline":
        return {
          dotClass: "status-dot is-danger",
          label: "API hors ligne",
          title: "Impossible de joindre le backend · Cliquer pour réessayer",
        };
      case "checking":
      default:
        return {
          dotClass: "status-dot",
          label: "Connexion…",
          title: "Vérification de la connexion au backend",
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
    if (id === "history" && historyCount > 0) {
      return (
        <span className="nav-badge" aria-label={`${historyCount} questions`}>
          {historyCount}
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
        <aside
          className={`app-sidebar${sidebarCollapsed ? " is-collapsed" : ""}`}
          aria-label="Navigation principale"
        >
          <div className="sidebar-header">
            <button
              type="button"
              className="sidebar-toggle"
              onClick={() => setSidebarCollapsed(true)}
              aria-expanded={!sidebarCollapsed}
              aria-label="Réduire la navigation"
            >
              Réduire
            </button>
          </div>

          <nav className="sidebar-nav" aria-label="Vues de l'application">
            {NAV_ITEMS.map((item) => {
              const isActive = activeView === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item${isActive ? " is-active" : ""}`}
                  onClick={() => onSelectView(item.id)}
                  aria-current={isActive ? "page" : undefined}
                  title={`${item.label} (Touche ${item.shortcut})`}
                >
                  <Icon name={item.icon} />
                  <span className="nav-item-label">{item.label}</span>
                  {renderBadge(item.id)}
                  <kbd className="nav-kbd" aria-hidden="true">
                    {item.shortcut}
                  </kbd>
                </button>
              );
            })}
          </nav>

          {databaseLabel ? (
            <div className="sidebar-footer">
              <div className="sidebar-status-row" title="Base de données active">
                <span className="mono truncate">{databaseLabel}</span>
              </div>
            </div>
          ) : null}
        </aside>

        <div className="app-main">
          <header className="app-topbar">
            <div className="app-topbar-left">
              {sidebarCollapsed ? (
                <button
                  type="button"
                  className="sidebar-toggle"
                  onClick={() => setSidebarCollapsed(false)}
                  aria-expanded={!sidebarCollapsed}
                  aria-label="Ouvrir la navigation"
                >
                  Menu
                </button>
              ) : null}
            </div>

            <div className="app-topbar-right">
              <button
                type="button"
                className="text-btn"
                onClick={onRetryConnection}
                title={statusConfig.title}
                aria-label={`${statusConfig.label}. Cliquer pour vérifier la connexion`}
              >
                <span className={statusConfig.dotClass} aria-hidden="true" />
                <span>{statusConfig.label}</span>
              </button>

              <button
                type="button"
                className="text-btn"
                onClick={onToggleBgPaused}
                aria-pressed={bgPaused}
                title={
                  bgPaused
                    ? "Reprendre l'animation de fond"
                    : "Mettre l'animation de fond en pause"
                }
              >
                {bgPaused ? "Fond : pause" : "Fond : actif"}
              </button>

              <button
                type="button"
                className="text-btn"
                onClick={onToggleTheme}
                aria-label={
                  theme === "dark"
                    ? "Passer au thème clair"
                    : "Passer au thème sombre"
                }
                title={
                  theme === "dark"
                    ? "Passer au thème clair"
                    : "Passer au thème sombre"
                }
              >
                <Icon name={theme === "dark" ? "sun" : "moon"} />
                <span>{theme === "dark" ? "Clair" : "Sombre"}</span>
              </button>
            </div>
          </header>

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
