import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useStaffAuth } from "../auth/StaffAuth";
import "../pages/admin/admin.css";
import { can, ROLE_LABELS } from "../lib/permissions";

export default function StaffLayout() {
  const { user, logout } = useStaffAuth();
  const navigate = useNavigate();

  // Le menu est construit à partir des droits réels du rôle (miroir de la matrice backend).
  const items = [{ to: "/admin", label: "Tableau de bord", end: true }];
  if (can.readCatalogue(user)) items.push({ to: "/admin/formations", label: "Formations" });
  if (can.readCatalogue(user)) items.push({ to: "/admin/documents", label: "Documents" }, { to: "/admin/ingestion", label: "Ingestion" });
  if (can.manageStaff(user)) items.push({ to: "/admin/comptes", label: "Comptes staff" });

  async function handleLogout() {
    await logout();
    navigate("/admin/connexion", { replace: true });
  }

  return (
    <div className="admin">
      <aside className="admin__side">
        <div className="brand brand--side">
          <span className="brand__logo" aria-hidden="true">SC</span>
          Back-office
        </div>
        <nav aria-label="Navigation administration">
          <ul>
            {items.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end={item.end}>{item.label}</NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="admin__me">
          <strong>{user.display_name}</strong>
          <span>{ROLE_LABELS[user.role] ?? user.role}</span>
          <button className="btn btn--ghost btn--block" onClick={handleLogout}>Déconnexion</button>
          <NavLink to="/" className="admin__back">← Retour au site</NavLink>
        </div>
      </aside>
      <main className="admin__main" id="contenu">
        <Outlet />
      </main>
    </div>
  );
}
