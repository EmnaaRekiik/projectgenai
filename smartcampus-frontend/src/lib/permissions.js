// Miroir côté client des règles du backend (app/core/security.py + docs/SPRINT_PHASE_4.md).
// ATTENTION : ces règles servent uniquement à adapter l'interface (masquer un menu, éviter
// un clic inutile). La sécurité réelle reste imposée par le serveur (401/403).

export const ROLES = {
  PLATFORM_ADMIN: "PLATFORM_ADMIN",
  ACADEMIC_IIT: "ACADEMIC_IIT",
  ACADEMIC_ISB: "ACADEMIC_ISB",
  INTERVIEW_MANAGER: "INTERVIEW_MANAGER",
  DIRECTION: "DIRECTION",
};

export const ROLE_LABELS = {
  PLATFORM_ADMIN: "Administrateur plateforme",
  ACADEMIC_IIT: "Responsable académique IIT",
  ACADEMIC_ISB: "Responsable académique ISB",
  INTERVIEW_MANAGER: "Responsable des entretiens",
  DIRECTION: "Direction",
};

// require_catalogue_reader : lecture du catalogue admin
export const CATALOGUE_READERS = [
  ROLES.PLATFORM_ADMIN,
  ROLES.ACADEMIC_IIT,
  ROLES.ACADEMIC_ISB,
  ROLES.DIRECTION,
];
// require_catalogue_editor : écriture (DIRECTION = lecture seule)
export const CATALOGUE_EDITORS = [ROLES.PLATFORM_ADMIN, ROLES.ACADEMIC_IIT, ROLES.ACADEMIC_ISB];
// require_roles(PLATFORM_ADMIN) : gestion des comptes staff
export const STAFF_MANAGERS = [ROLES.PLATFORM_ADMIN];

export const can = {
  readCatalogue: (user) => !!user && CATALOGUE_READERS.includes(user.role),
  editCatalogue: (user) => !!user && CATALOGUE_EDITORS.includes(user.role),
  manageStaff: (user) => !!user && STAFF_MANAGERS.includes(user.role),
  // Un responsable académique n'agit que sur SA propre institution (require_same_institution).
  editInstitution: (user, institutionId) => {
    if (!user) return false;
    if (user.role === ROLES.PLATFORM_ADMIN) return true;
    if (user.role === ROLES.ACADEMIC_IIT || user.role === ROLES.ACADEMIC_ISB) {
      return user.institution_id === institutionId;
    }
    return false;
  },
};
