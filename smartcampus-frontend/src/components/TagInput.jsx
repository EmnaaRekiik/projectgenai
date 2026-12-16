import { useId, useState } from "react";

/**
 * Saisie de mots-clés (centres d'intérêt). Entrée ou virgule ajoute ; Retour arrière sur champ vide
 * supprime le dernier. Règles du backend : 15 éléments max, 2 à 80 caractères chacun.
 */
export default function TagInput({ label, value, onChange, max = 15, minLen = 2, maxLen = 80, hint }) {
  const id = useId();
  const [text, setText] = useState("");
  const [error, setError] = useState(null);

  function add(raw) {
    const tag = raw.trim();
    if (!tag) return;
    if (tag.length < minLen || tag.length > maxLen) return setError(`Chaque élément doit contenir entre ${minLen} et ${maxLen} caractères.`);
    if (value.some((v) => v.toLowerCase() === tag.toLowerCase())) { setText(""); return setError(null); }
    if (value.length >= max) return setError(`Maximum ${max} éléments.`);
    onChange([...value, tag]);
    setText("");
    setError(null);
  }

  function onKeyDown(e) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      add(text);
    } else if (e.key === "Backspace" && !text && value.length) {
      onChange(value.slice(0, -1));
    }
  }

  return (
    <div className={`field${error ? " field--error" : ""}`}>
      <label htmlFor={id}>{label}</label>
      {value.length > 0 && (
        <ul className="tags" aria-label={`${label} sélectionnés`}>
          {value.map((tag) => (
            <li key={tag} className="tag">
              {tag}
              <button type="button" aria-label={`Retirer ${tag}`} onClick={() => onChange(value.filter((v) => v !== tag))}>×</button>
            </li>
          ))}
        </ul>
      )}
      <input
        id={id}
        value={text}
        disabled={value.length >= max}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
        onBlur={() => add(text)}
        aria-describedby={`${id}-help`}
      />
      <small id={`${id}-help`} className={error ? "field__error" : "field__hint"}>
        {error ?? hint ?? `Entrée ou virgule pour ajouter (${value.length}/${max}).`}
      </small>
    </div>
  );
}
