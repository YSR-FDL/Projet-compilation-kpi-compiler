import { useRef, useState, type FormEvent } from "react";
import "./CoreViews.css";

export type QuestionFormProps = {
  value: string;
  onChange: (value: string) => void;
  onSubmit: (question: string) => void;
  loading: boolean;
  centered?: boolean;
};

const MIN_QUESTION_LENGTH = 3;

const EXAMPLE_QUESTIONS: readonly string[] = [
  "Quelle est la masse salariale par département ?",
  "Quel est le salaire moyen par métier ?",
  "Combien d'employés compte chaque département ?",
];

export default function QuestionForm({
  value,
  onChange,
  onSubmit,
  loading,
  centered = false,
}: QuestionFormProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [tooShortWarning, setTooShortWarning] = useState(false);

  const trimmed = value.trim();
  const canSubmit = !loading && trimmed.length >= MIN_QUESTION_LENGTH;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (loading) return;
    if (trimmed.length < MIN_QUESTION_LENGTH) {
      setTooShortWarning(true);
      inputRef.current?.focus();
      return;
    }
    setTooShortWarning(false);
    onSubmit(trimmed);
  }

  function handleInputChange(nextValue: string) {
    if (tooShortWarning && nextValue.trim().length >= MIN_QUESTION_LENGTH) {
      setTooShortWarning(false);
    }
    onChange(nextValue);
  }

  function handleClear() {
    setTooShortWarning(false);
    onChange("");
    inputRef.current?.focus();
  }

  return (
    <div className={centered ? "qf-wrapper is-centered" : "qf-wrapper"}>
      <div className="qf-inner">
        {centered && (
          <div className="qf-intro">
            <h1>Posez une question, obtenez un KPI</h1>
            <p>
              Votre question est traduite en script, compilée en SQL, puis
              affichée sous forme de chiffre, de graphique ou de tableau.
            </p>
          </div>
        )}

        <form
          className="prompt-bar"
          onSubmit={handleSubmit}
          role="search"
          aria-label="Poser une question"
        >
          <label htmlFor="kpi-question-input" className="sr-only">
            Question
          </label>
          <input
            ref={inputRef}
            id="kpi-question-input"
            type="text"
            className="prompt-bar-input"
            value={value}
            onChange={(e) => handleInputChange(e.target.value)}
            placeholder="Posez votre question…"
            disabled={loading}
            autoComplete="off"
            aria-invalid={tooShortWarning || undefined}
            aria-describedby={tooShortWarning ? "kpi-question-hint" : undefined}
          />

          {value.length > 0 && !loading && (
            <button
              type="button"
              className="text-btn qf-clear-btn"
              onClick={handleClear}
            >
              Effacer
            </button>
          )}

          <button
            type="submit"
            className="btn btn-primary prompt-bar-submit qf-submit"
            disabled={!canSubmit}
            aria-busy={loading}
          >
            {loading ? "Calcul…" : "Calculer"}
          </button>
        </form>

        {tooShortWarning && (
          <p id="kpi-question-hint" className="qf-feedback" role="status">
            Minimum {MIN_QUESTION_LENGTH} caractères.
          </p>
        )}

        {centered && (
          <ul className="qf-examples" aria-label="Exemples de questions">
            {EXAMPLE_QUESTIONS.map((example) => (
              <li key={example}>
                <button
                  type="button"
                  className="chip"
                  onClick={() => onSubmit(example)}
                  disabled={loading}
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
