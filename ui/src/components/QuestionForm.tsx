/*
 * Home question input adapted from Uiverse.io by Lakshay-art - https://uiverse.io/Lakshay-art/curvy-earwig-22
 * MIT License, Copyright (c) Lakshay-art (Lakshay Gupta)
 *
 * Example question buttons adapted from Uiverse.io by ryota1231 - https://uiverse.io/ryota1231/fast-mouse-17
 * MIT License, Copyright (c) gharsh11032000 (Harsh Gupta), ryota1231
 */
import { useId, useRef, useState, type FormEvent } from "react";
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
  const svgUid = useId().replace(/:/g, "");

  const trimmed = value.trim();
  const canSubmit = !loading && trimmed.length >= MIN_QUESTION_LENGTH;
  const showClear = value.length > 0 && !loading;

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
          </div>
        )}

        <form
          className="uiv-poda"
          onSubmit={handleSubmit}
          role="search"
          aria-label="Poser une question"
        >
          <div className="uiv-poda-glow" aria-hidden="true" />
          <div className="uiv-poda-dark-border" aria-hidden="true" />
          <div className="uiv-poda-dark-border" aria-hidden="true" />
          <div className="uiv-poda-dark-border" aria-hidden="true" />
          <div className="uiv-poda-white" aria-hidden="true" />
          <div className="uiv-poda-border" aria-hidden="true" />

          <div
            className={
              showClear ? "uiv-poda-main has-clear" : "uiv-poda-main"
            }
          >
            <label htmlFor="kpi-question-input" className="sr-only">
              Question
            </label>

            <span className="uiv-poda-search-icon" aria-hidden="true">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                strokeWidth="2"
                strokeLinejoin="round"
                strokeLinecap="round"
                fill="none"
              >
                <defs>
                  <linearGradient
                    gradientTransform="rotate(50)"
                    id={`uiv-search-${svgUid}`}
                  >
                    <stop stopColor="var(--accent-text)" offset="0%" />
                    <stop stopColor="var(--accent)" offset="100%" />
                  </linearGradient>
                </defs>
                <circle
                  stroke={`url(#uiv-search-${svgUid})`}
                  r="8"
                  cy="11"
                  cx="11"
                />
                <line
                  stroke={`url(#uiv-search-${svgUid})`}
                  y2="16.65"
                  y1="22"
                  x2="16.65"
                  x1="22"
                />
              </svg>
            </span>

            <input
              ref={inputRef}
              id="kpi-question-input"
              type="text"
              className="uiv-poda-input"
              value={value}
              onChange={(e) => handleInputChange(e.target.value)}
              placeholder="Ex. : salaire moyen par département"
              disabled={loading}
              autoComplete="off"
              aria-invalid={tooShortWarning || undefined}
              aria-describedby={
                tooShortWarning ? "kpi-question-hint" : undefined
              }
            />

            <div className="uiv-poda-accent-mask" aria-hidden="true" />

            {showClear && (
              <button
                type="button"
                className="text-btn qf-clear-btn uiv-poda-clear"
                onClick={handleClear}
              >
                Effacer
              </button>
            )}

            <div className="uiv-poda-action-wrap">
              <div className="uiv-poda-action-border" aria-hidden="true" />
              <button
                type="submit"
                className="uiv-poda-action-btn"
                disabled={!canSubmit}
                aria-busy={loading}
                aria-label={loading ? "Calcul en cours" : "Calculer"}
                title={loading ? "Calcul en cours" : "Calculer"}
              >
                {loading ? (
                  <svg
                    className="icon-spin"
                    width="18"
                    height="18"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    aria-hidden="true"
                  >
                    <path d="M12 3a9 9 0 1 0 9 9" />
                  </svg>
                ) : (
                  <svg
                    width="18"
                    height="18"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M5 12h14" />
                    <path d="m13 6 6 6-6 6" />
                  </svg>
                )}
              </button>
            </div>
          </div>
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
                  className="uiv-example-btn"
                  onClick={() => onSubmit(example)}
                  disabled={loading}
                >
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    className="uiv-ex-arr-2"
                    viewBox="0 0 24 24"
                    aria-hidden="true"
                  >
                    <path d="M16.1716 10.9999L10.8076 5.63589L12.2218 4.22168L20 11.9999L12.2218 19.778L10.8076 18.3638L16.1716 12.9999H4V10.9999H16.1716Z" />
                  </svg>
                  <span className="uiv-ex-text">{example}</span>
                  <span className="uiv-ex-circle" aria-hidden="true" />
                  <svg
                    xmlns="http://www.w3.org/2000/svg"
                    className="uiv-ex-arr-1"
                    viewBox="0 0 24 24"
                    aria-hidden="true"
                  >
                    <path d="M16.1716 10.9999L10.8076 5.63589L12.2218 4.22168L20 11.9999L12.2218 19.778L10.8076 18.3638L16.1716 12.9999H4V10.9999H16.1716Z" />
                  </svg>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
