import { createAuth } from "./createAuth";
import { candidatesApi } from "../api";
import { KEYS } from "../lib/storage";

const { Provider, useAuth } = createAuth({
  kind: "candidate",
  storageKey: KEYS.candidateAuth,
  loginApi: candidatesApi.login,
  meApi: candidatesApi.me,
  logoutApi: candidatesApi.logout,
});

export const CandidateAuthProvider = Provider;
export const useCandidateAuth = useAuth;
