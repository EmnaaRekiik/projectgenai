// Pagination offset/limit du backend. `page` commence à 1.
export default function Pagination({ page, total, pageSize, onChange }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return null;
  return (
    <nav className="pagination" aria-label="Pagination">
      <button className="btn btn--ghost" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        ← Précédent
      </button>
      <span aria-live="polite">Page {page} sur {pages}</span>
      <button className="btn btn--ghost" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        Suivant →
      </button>
    </nav>
  );
}
