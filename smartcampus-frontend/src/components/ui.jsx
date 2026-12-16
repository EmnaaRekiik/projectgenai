import { useId } from "react";

export function Spinner({ label = "Chargement…" }) {
  return (
    <div className="spinner" role="status" aria-live="polite">
      <span className="spinner__dot" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function PageLoader() {
  return (
    <div className="page-loader">
      <Spinner />
    </div>
  );
}

// type : "error" | "success" | "info" | "warning"
export function Alert({ type = "info", children }) {
  if (!children) return null;
  return (
    <div className={`alert alert--${type}`} role={type === "error" ? "alert" : "status"}>
      {children}
    </div>
  );
}

// Champ de formulaire accessible : label relié, message d'erreur annoncé (aria-describedby).
export function Field({ label, error, hint, children, ...inputProps }) {
  const id = useId();
  const describedBy = error ? `${id}-err` : hint ? `${id}-hint` : undefined;
  return (
    <div className={`field${error ? " field--error" : ""}`}>
      <label htmlFor={id}>{label}</label>
      {children ? (
        children({ id, "aria-describedby": describedBy, "aria-invalid": !!error })
      ) : (
        <input id={id} aria-describedby={describedBy} aria-invalid={!!error} {...inputProps} />
      )}
      {hint && !error && <small id={`${id}-hint`} className="field__hint">{hint}</small>}
      {error && <small id={`${id}-err`} className="field__error">{error}</small>}
    </div>
  );
}

// Arche : motif de la marque (porte et arcades de l'architecture tunisienne). Décoratif.
export function ArchMark({ size = 28, className = "" }) {
  return (
    <svg className={className} width={size} height={size} viewBox="0 0 28 28" aria-hidden="true" focusable="false">
      <path d="M4 27V12.5C4 6.7 8.5 2 14 2s10 4.7 10 10.5V27z" fill="currentColor" />
      <path d="M9.5 27V13.2c0-2.8 2-5 4.5-5s4.5 2.2 4.5 5V27z" fill="var(--arch-inner, #fff)" />
    </svg>
  );
}
