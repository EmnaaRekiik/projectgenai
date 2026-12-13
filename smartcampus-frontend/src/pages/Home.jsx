import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LIMITS } from "../config";

const EXAMPLES = [
  { lang: "Français", dir: "ltr", text: "Je viens d'avoir mon bac et je ne sais pas quelle filière choisir." },
  { lang: "درجة", dir: "rtl", text: "عندي باك علوم و نحب نولي مهندس، شنوة نعمل؟" },
  { lang: "Arabizi", dir: "ltr", text: "3andi bac info, nheb na9ra cybersécurité." },
];

const STEPS = [
  { title: "Vous écrivez", text: "Dans la langue de votre choix, sans formulaire : votre bac, vos matières préférées, ce que vous voulez faire plus tard." },
  { title: "L'assistant vous questionne", text: "Il vous aide à préciser vos envies et à comparer les pistes, sans décider à votre place." },
  { title: "Vous vérifiez", text: "Les formations, conditions et frais se confirment dans le catalogue, qui ne contient que des informations sourcées." },
];

const LIMITS_LIST = [
  "Il ne promet jamais d'admission et ne vous inscrit pas.",
  "Il n'annonce ni frais, ni dates, ni prérequis absents du catalogue vérifié.",
  "Il ne remplace pas un conseiller : en cas de doute, contactez l'établissement.",
];

export default function Home() {
  const [text, setText] = useState("");
  const input = useRef(null);
  const navigate = useNavigate();

  function start(event) {
    event.preventDefault();
    const first = text.trim();
    // Le message est transmis à la page assistant, qui crée la session et l'envoie.
    navigate("/assistant", { state: first ? { first } : undefined });
  }

  function pick(example) {
    setText(example);
    input.current?.focus();
  }

  return (
    <>
      <section className="home-hero">
        <div className="container home-hero__grid">
          <div className="home-hero__copy">
            <h1>Écrivez comme vous parlez. L'assistant vous aide à choisir votre filière.</h1>
            <p className="home-hero__lead">
              IIT et ISB, en français, en derja ou en arabizi. Sans compte : votre conversation est
              supprimée au bout de 24 h.
            </p>

            <form className="starter" onSubmit={start}>
              <label htmlFor="starter-input" className="sr-only">Votre premier message</label>
              <textarea
                id="starter-input"
                ref={input}
                dir="auto"
                rows={3}
                maxLength={LIMITS.messageMaxChars}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="Par exemple : 3andi bac sciences, nheb nwalli ingénieur…"
              />
              <div className="starter__bar">
                <span className="starter__hint">Un exemple à essayer :</span>
                <ul className="starter__examples">
                  {EXAMPLES.map((e) => (
                    <li key={e.lang}>
                      <button type="button" className="example" onClick={() => pick(e.text)} title={e.text}>
                        {e.lang}
                      </button>
                    </li>
                  ))}
                </ul>
                <button className="btn btn--accent btn--lg" type="submit">
                  {text.trim() ? "Envoyer à l'assistant" : "Ouvrir l'assistant"}
                </button>
              </div>
            </form>
          </div>

          <div className="home-hero__art" aria-hidden="true">
            <div className="arch">
              <span className="arch__line arch__line--1" lang="fr">Bonjour</span>
              <span className="arch__line arch__line--2" lang="ar" dir="rtl">سلام</span>
              <span className="arch__line arch__line--3" lang="aeb-Latn">Salem</span>
            </div>
          </div>
        </div>
      </section>

      <section className="container home-section" aria-labelledby="how">
        <h2 id="how" className="home-section__title">Trois étapes, dans l'ordre</h2>
        <ol className="steps">
          {STEPS.map((s, i) => (
            <li key={s.title} className="steps__item">
              <span className="steps__n" aria-hidden="true">{i + 1}</span>
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="container home-section home-split">
        <div>
          <h2 className="home-section__title">Ce que l'assistant ne fait pas</h2>
          <ul className="limits">
            {LIMITS_LIST.map((l) => <li key={l}>{l}</li>)}
          </ul>
        </div>
        <div className="home-split__cta">
          <h2 className="home-section__title">Voir les formations d'abord ?</h2>
          <p>Le catalogue liste les formations de l'IIT et de l'ISB, avec la source officielle de chaque information.</p>
          <div className="home-split__buttons">
            <Link to="/formations" className="btn btn--primary">Parcourir les formations</Link>
            <Link to="/inscription" className="btn btn--ghost">Créer un compte pour garder mes conversations</Link>
          </div>
        </div>
      </section>
    </>
  );
}
