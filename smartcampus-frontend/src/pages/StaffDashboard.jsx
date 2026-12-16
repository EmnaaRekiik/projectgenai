import { useStaffAuth } from "../auth/StaffAuth";
import { Stats } from "./admin/Admin";
import { can, ROLE_LABELS } from "../lib/permissions";

export default function StaffDashboard() {
  const { user } = useStaffAuth();
  return (
    <>
      <h1>Bienvenue, {user.display_name}</h1>
      <Stats />
      <div className="card">
        <dl className="kv">
          <dt>Rôle</dt><dd>{ROLE_LABELS[user.role] ?? user.role}</dd>
          <dt>Lecture du catalogue</dt><dd>{can.readCatalogue(user) ? "Oui" : "Non"}</dd>
          <dt>Modification du catalogue</dt>
          <dd>{can.editCatalogue(user) ? "Oui (votre institution)" : "Non"}</dd>
          <dt>Gestion des comptes</dt><dd>{can.manageStaff(user) ? "Oui" : "Non"}</dd>
        </dl>
        {!can.readCatalogue(user) && (
          <p className="muted">Aucun module n'est encore disponible pour votre rôle.</p>
        )}
      </div>
    </>
  );
}
