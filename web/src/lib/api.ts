/**
 * Minimal API client for the local PactScope backend.
 *
 * Base URL defaults to the local API on port 8001 (8000 is PayableFix's
 * API on this machine). Override with NEXT_PUBLIC_API_URL.
 */

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8001";

export interface ContractSummary {
  id: string;
  organization_id: string;
  title: string;
  contract_type: string | null;
  status: string;
  created_at: string;
}

export interface ContractsList {
  items: ContractSummary[];
  total: number;
}

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, token?: string): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const body = (await response.json()) as {
    error?: { code?: string; message?: string };
  } & T;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      body.error?.code ?? "UNKNOWN_ERROR",
      body.error?.message ?? `Request failed with status ${response.status}`,
    );
  }
  return body as T;
}

/** Local-only dev token: the backend issues it by email in local mode. */
export async function requestDevToken(email: string): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/dev-token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  const body = (await response.json()) as {
    access_token?: string;
    error?: { code?: string; message?: string };
  };
  if (!response.ok || !body.access_token) {
    throw new ApiError(
      response.status,
      body.error?.code ?? "UNKNOWN_ERROR",
      body.error?.message ?? "Sign-in failed.",
    );
  }
  return body.access_token;
}

export function listContracts(token: string): Promise<ContractsList> {
  return request<ContractsList>("/api/v1/contracts", token);
}
