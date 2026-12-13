import { useEffect, useRef, useState } from "react";
import { LIMITS } from "../../config";

export default function Composer({ onSend, disabled }) {
  const [text, setText] = useState("");
  const ref = useRef(null);

  // Auto-agrandissement du champ (jusqu'à ~6 lignes).
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [text]);

  function submit() {
    const value = text.trim();
    if (!value || disabled) return;
    setText("");
    onSend(value);
    ref.current?.focus();
  }

  function onKeyDown(event) {
    // Entrée envoie ; Maj+Entrée = retour à la ligne ; on ignore Entrée pendant une composition (IME, clavier arabe).
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  const remaining = LIMITS.messageMaxChars - text.length;

  return (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <label htmlFor="chat-input" className="sr-only">Votre message</label>
      <textarea
        id="chat-input"
        ref={ref}
        rows={1}
        dir="auto"
        value={text}
        maxLength={LIMITS.messageMaxChars}
        placeholder="Écrivez votre question…"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={onKeyDown}
      />
      <div className="composer__side">
        {remaining < 500 && <small className={remaining < 100 ? "composer__count composer__count--warn" : "composer__count"}>{remaining}</small>}
        <button className="composer__send" disabled={disabled || !text.trim()} aria-label="Envoyer">
          <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
            <path d="M3.4 20.4 21 12 3.4 3.6 3.3 10l12 2-12 2z" fill="currentColor" />
          </svg>
        </button>
      </div>
      <p className="composer__hint">Entrée pour envoyer · Maj+Entrée pour passer à la ligne</p>
    </form>
  );
}
