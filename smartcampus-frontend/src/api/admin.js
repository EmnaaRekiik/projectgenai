import { get, post, del } from "./http";
const S = { auth: "staff" };
const D = "/admin/documents";
const I = "/admin/ingestion";
export const adminApi = {
  documents: (query) => get(D, { ...S, query }),
  upload: (form) => post(D, form, S),
  action: (id, name) => post(`${D}/${id}/${name}`, undefined, S),
  remove: (id) => del(`${D}/${id}`, S),
  documentJobs: (id) => get(`${D}/${id}/ingestion`, S),
  jobs: (status) => get(`${I}/jobs`, { ...S, query: { status, limit: 200 } }),
  retry: (id) => post(`${I}/jobs/${id}/retry`, undefined, S),
  consistency: () => get(`${I}/consistency`, S),
  repair: () => post(`${I}/repair`, undefined, S),
  institutions: () => get("/institutions"),
  health: () => get("/health/ready"),
};
