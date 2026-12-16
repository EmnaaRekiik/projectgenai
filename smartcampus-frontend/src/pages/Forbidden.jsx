import { Link } from "react-router-dom";

export default function Forbidden() {
  return (
    <div className="container container--narrow center-text">
      <h1>403 — Accès refusé</h1>
      <p>Votre rôle ne permet pas d'accéder à cette page.</p>
      <Link to="/admin" className="btn btn--primary">Retour au tableau de bord</Link>
    </div>
  );
}
