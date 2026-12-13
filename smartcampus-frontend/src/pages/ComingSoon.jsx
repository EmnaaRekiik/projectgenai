// Page temporaire pour les routes dont le contenu arrive dans une partie ultérieure.
export default function ComingSoon({ title, part }) {
  return (
    <div className="container container--narrow center-text">
      <h1>{title}</h1>
      <p className="muted">Cette page sera construite dans la Partie {part}.</p>
    </div>
  );
}
