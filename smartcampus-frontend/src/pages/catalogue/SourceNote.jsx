import { formatDate, safeHttpsUrl } from "../../lib/format";

// Affiche la preuve officielle d'une information : lien HTTPS + date de vérification.
export default function SourceNote({ url, verifiedAt }) {
  const link = safeHttpsUrl(url);
  const date = formatDate(verifiedAt);
  if (!link && !date) return null;
  return (
    <p className="source-note">
      {link ? (
        <a href={link.href} target="_blank" rel="noopener noreferrer">
          Source officielle ({link.hostname})
        </a>
      ) : (
        "Source officielle"
      )}
      {date && <> · vérifié le {date}</>}
    </p>
  );
}
