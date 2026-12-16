import { NavLink, Outlet } from "react-router-dom";

const LINKS = [
  { to: "/mon-espace", label: "Vue d'ensemble", end: true },
  { to: "/mon-espace/conversations", label: "Conversations" },
  { to: "/mon-espace/profil", label: "Profil" },
  { to: "/mon-espace/securite", label: "Sécurité" },
];

export default function CandidateSpaceLayout() {
  return (
    <div className="container">
      <nav className="space-nav" aria-label="Mon espace">
        {LINKS.map((l) => (
          <NavLink key={l.to} to={l.to} end={l.end}>{l.label}</NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}
