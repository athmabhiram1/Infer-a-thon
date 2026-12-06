import { apiGet, isObj, str } from "@/components/ledger/http";

export type ModelStatus = "loaded" | "not_observed" | "unknown";
export type ModelRow = {
  id: string;
  role: string | null;
  group: string | null;
  sie_call: string | null;
  purpose: string | null;
  code_path: string | null;
  status: ModelStatus;
  last_probed_utc: string | null;
};

export const fetchModels = () =>
  apiGet<ModelRow[]>("/v1/models", (r) => {
    if (!Array.isArray(r)) return null;
    return r.filter(isObj).flatMap((e) => {
      const id = str(e.id);
      if (!id) return [];
      const s = str(e.status);
      return [
        {
          id,
          role: str(e.role),
          group: str(e.group),
          sie_call: str(e.sie_call),
          purpose: str(e.purpose),
          code_path: str(e.code_path),
          status: (s === "loaded" || s === "not_observed" ? s : "unknown") as ModelStatus,
          last_probed_utc: str(e.last_probed_utc),
        },
      ];
    });
  });
