import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useCandidateAuth } from "../auth/CandidateAuth";
import { ArchMark } from "../components/ui";

const NAV = [
  { to: "/", label: "Accueil", end: true },
  { to: "/formations", label: "Formations" },
  { to: "/assistant", label: "Assistant" },
];

export default function PublicLayout() {
  const { user, isAuthenticated, logout } = useCandidateAuth();
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const close = () => setOpen(false);

  async function handleLogout() {
    close();
    await logout();
    navigate("/", { replace: true });
  }

  return (
    <div className="shell">
      <a href="#contenu" className="skip-link">Aller au contenu</a>
      <header className="topbar">
        <div className="container topbar__inner">
          <Link to="/" className="brand" onClick={close}>
            <span className="brand__logo"><ArchMark size={22} /></span>
            SmartCampus <strong>AI</strong>
          </Link>

          <button
            className="burger"
            aria-label="Menu"
            aria-expanded={open}
            aria-controls="main-nav"
            onClick={() => setOpen((v) => !v)}
          >
            <span /><span /><span />
          </button>

          <nav id="main-nav" className={`nav${open ? " nav--open" : ""}`} aria-label="Navigation principale">
            <ul className="nav__links">
              {NAV.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} end={item.end} onClick={close}>{item.label}</NavLink>
                </li>
              ))}
            </ul>

            <div className="nav__account">
              {isAuthenticated ? (
                <>
                  <Link to="/mon-espace" className="nav__user" onClick={close}>
                    {user.display_name}
                  </Link>
                  <button className="btn btn--ghost" onClick={handleLogout}>Déconnexion</button>
                </>
              ) : (
                <>
                  <Link to="/connexion" className="btn btn--ghost" onClick={close}>Connexion</Link>
                  <Link to="/inscription" className="btn btn--primary" onClick={close}>Créer un compte</Link>
                </>
              )}
            </div>
          </nav>
        </div>
      </header>

      <main id="contenu" className="main">
        <Outlet />
      </main>

      <footer className="footer">
        <div className="container footer__inner">
          <span>© {new Date().getFullYear()} SmartCampus AI — IIT / ISB</span>
          <span>
            Les informations affichées proviennent uniquement de sources officielles vérifiées.
          </span>
          <Link to="/admin">Espace personnel</Link>
        </div>
      </footer>
    </div>
  );
}
