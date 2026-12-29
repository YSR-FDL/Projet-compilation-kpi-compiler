type AstTreeProps = {
  value: unknown;
};

type AstNodeProps = {
  label: string | null;
  value: unknown;
  depth: number;
};

const DEFAULT_OPEN_DEPTH = 2;
const NODE_NAME_KEYS = ["type", "kind", "node"] as const;

function isBranch(value: unknown): value is Record<string, unknown> | unknown[] {
  return (
    typeof value === "object" && value !== null && Object.keys(value).length > 0
  );
}

/** Nom du nœud syntaxique s'il est fourni par le compilateur. */
function findNameKey(value: Record<string, unknown>): string | undefined {
  return NODE_NAME_KEYS.find((key) => typeof value[key] === "string");
}

function leafClassName(value: unknown): string {
  if (typeof value === "string") return "tok-str";
  if (typeof value === "number") return "tok-num";
  if (typeof value === "boolean") return "tok-kw";
  return "tok-punct";
}

function AstNode({ label, value, depth }: AstNodeProps) {
  if (!isBranch(value)) {
    return (
      <div className="ast-leaf">
        {label !== null && <span className="ast-key">{label} : </span>}
        <span className={leafClassName(value)}>{JSON.stringify(value)}</span>
      </div>
    );
  }

  const isList = Array.isArray(value);
  const nameKey = isList ? undefined : findNameKey(value);
  const name = nameKey === undefined ? null : (value as Record<string, unknown>)[nameKey];
  const children = Object.entries(value).filter(([key]) => key !== nameKey);

  // Un nœud réduit à son seul nom n'a rien à déplier
  if (nameKey !== undefined && children.length === 0) {
    return (
      <div className="ast-leaf">
        {label !== null && <span className="ast-key">{label} : </span>}
        <span className="ast-name">{String(name)}</span>
      </div>
    );
  }

  return (
    <details className="ast-node" open={depth < DEFAULT_OPEN_DEPTH}>
      <summary className="ast-summary">
        {label !== null && <span className="ast-key">{label}</span>}
        {nameKey !== undefined && (
          <span className="ast-name">{String(name)}</span>
        )}
        <span className="ast-count">
          {isList ? `[${children.length}]` : `{${children.length}}`}
        </span>
      </summary>
      <div className="ast-children">
        {children.map(([key, child]) => (
          <AstNode key={key} label={key} value={child} depth={depth + 1} />
        ))}
      </div>
    </details>
  );
}

/** Arbre syntaxique dépliable (clavier et lecteurs d'écran via <details>). */
export default function AstTree({ value }: AstTreeProps) {
  return (
    <div className="ast-tree">
      <AstNode label={null} value={value} depth={0} />
    </div>
  );
}
