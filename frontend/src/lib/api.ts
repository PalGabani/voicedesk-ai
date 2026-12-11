const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

type RequestBody = BodyInit | Record<string, unknown> | null;
type ApiRequestInit = Omit<RequestInit, "body"> & { body?: RequestBody };

export async function apiRequest<T>(
  path: string,
  init: ApiRequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  const token = window.localStorage.getItem("voicedesk_access_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let body: BodyInit | null | undefined;
  if (init.body instanceof FormData || typeof init.body === "string" || init.body === null) {
    body = init.body;
  } else if (init.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.body);
  }

  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers,
    body,
  });
  if (response.status === 204) return undefined as T;

  const payload = (await response.json()) as { detail?: string } & T;
  if (!response.ok) {
    throw new Error(payload.detail ?? `Request failed (${response.status})`);
  }
  return payload;
}

export type Agent = {
  id: string;
  name: string;
  description: string;
  language: string;
  voice: string;
  status: "draft" | "published" | "paused" | "archived";
  active_version_id: string | null;
  updated_at: string;
};

export type KnowledgeBase = {
  id: string;
  name: string;
  created_at: string;
};

export type KnowledgeDocument = {
  id: string;
  knowledge_base_id: string;
  file_name: string;
  source_type: string;
  source_url: string | null;
  status: string;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
};
