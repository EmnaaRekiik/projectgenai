import { createAuth } from "./createAuth";
import { staffAuthApi } from "../api";
import { KEYS } from "../lib/storage";

const { Provider, useAuth } = createAuth({
  kind: "staff",
  storageKey: KEYS.staffAuth,
  loginApi: staffAuthApi.login,
  meApi: staffAuthApi.me,
  logoutApi: staffAuthApi.logout,
});

export const StaffAuthProvider = Provider;
export const useStaffAuth = useAuth;
