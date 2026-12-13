import { Link } from "react-router-dom";
import { PROGRAM_LEVELS } from "../../config";
import { formatDate, truncate } from "../../lib/format";

export default function ProgramCard({ program, institution }) {
  return (
    <article className="card program-card">
      <div className="program-card__badges">
        {institution && <span className="badge badge--primary">{institution.code}</span>}
        <span className="badge">{PROGRAM_LEVELS[program.level] ?? program.level}</span>
        {program.duration_years && (
          <span className="badge">{program.duration_years} an{program.duration_years > 1 ? "s" : ""}</span>
        )}
      </div>
      <h2 className="program-card__title">
        <Link to={`/formations/${program.id}`}>{program.title}</Link>
      </h2>
      <p className="program-card__code">{program.code}{institution ? ` · ${institution.name}` : ""}</p>
      {program.description && <p className="program-card__desc">{truncate(program.description, 200)}</p>}
      {program.verified_at && (
        <p className="program-card__meta">Vérifié le {formatDate(program.verified_at)}</p>
      )}
    </article>
  );
}
