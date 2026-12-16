import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="container container--narrow center-text">
      <h1>404 — Page introuvable</h1>
      <p>Cette adresse n'existe pas.</p>
      <Link to="/" className="btn btn--primary">Retour à l'accueil</Link>
    </div>
  );
}
