export type Administrator = { id: number; username: string; role: string };
export type Host = { id: string; name: string; version: string; version_id: string; pretty_name: string; architecture: string; supported: boolean };
export type Plan = { type: string; path: string; exists: boolean; current_sha256: string; proposed_sha256: string; bytes: number };
export type AuditEvent = { id: number; actor_id: number | null; event_type: string; target: string; outcome: string; created_at: string };
const csrfNames = ["__Host-modern_script_csrf", "modern_script_csrf"];
export function csrfToken(): string {
  for (const name of csrfNames) {
    const value = document.cookie.split("; ").find((part) => part.startsWith(name + "="))?.split("=").slice(1).join("=");
    if (value) return decodeURIComponent(value);
  }
  return "";
}
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (["POST", "PATCH", "PUT", "DELETE"].includes((init.method || "GET").toUpperCase())) {
    const csrf = csrfToken();
    if (csrf) headers.set("X-CSRF-Token", csrf);
  }
  const response = await fetch(path, { ...init, headers, credentials: "same-origin", cache: "no-store" });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data as T;
}
export const post = <T = unknown>(path: string, body: unknown) => api<T>(path, { method: "POST", body: JSON.stringify(body) });
