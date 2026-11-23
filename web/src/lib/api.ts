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
  counterparty_name: string | null;
  governing_law: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ContractsList {
  items: ContractSummary[];
  total: number;
}

export interface ContractCreateIn {
  title: string;
  contract_type?: string | null;
  counterparty_name?: string | null;
  governing_law?: string | null;
}

export type ExtractionStatus =
  | "queued"
  | "processing"
  | "ready"
  | "partial"
  | "failed";

export interface DocumentVersion {
  id: string;
  contract_id: string;
  version_number: number;
  original_filename: string | null;
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  page_count: number | null;
  extraction_status: ExtractionStatus | null;
  extraction_metadata: Record<string, unknown>;
  created_at: string;
}

export interface DocumentVersionList {
  items: DocumentVersion[];
  total: number;
}

export interface DocumentPage {
  page_number: number;
  text_content: string | null;
  extraction_quality: string | null;
  metadata: Record<string, unknown>;
}

export interface AuditEvent {
  id: string;
  event_type: string;
  actor_user_id: string | null;
  resource_type: string | null;
  resource_id: string | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AuditEventList {
  items: AuditEvent[];
  total: number;
}

export interface DocumentPageList {
  items: DocumentPage[];
  total: number;
}

export type ClassificationConfidence = "high" | "medium" | "low";

export interface Clause {
  id: string;
  document_version_id: string;
  parent_clause_id: string | null;
  clause_number: string | null;
  heading: string | null;
  clause_type: string;
  text_content: string;
  start_page: number;
  end_page: number;
  start_char: number;
  end_char: number;
  ordinal: number;
  classification_confidence: ClassificationConfidence | string;
  classifier_version: string;
  /**
   * X-03 Option A (M3-C-R1, migration 010): the classifier's
   * runner-up taxonomy label for this clause, read-only, bound to
   * `classifier_version`. NULL means the classifier produced no
   * rival; it does NOT mean the classification was proven
   * unambiguous. A model artefact, never a finding or evidence.
   * Optional here so older payloads/mocks without the field still
   * typecheck; absent is treated exactly like NULL.
   */
  secondary_candidate?: string | null;
  created_at: string;
}

export interface ClauseList {
  items: Clause[];
  total: number;
}

export interface SegmentResult {
  document_version_id: string;
  clause_count: number;
  classifier_version: string;
}

export interface UploadResult {
  document_version_id: string;
  status: string;
  sha256: string;
  duplicate: boolean;
  message: string;
}

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export const TERMINAL_STATUSES: ExtractionStatus[] = [
  "ready",
  "partial",
  "failed",
];

export function isTerminalStatus(
  status: ExtractionStatus | null | undefined,
): status is ExtractionStatus {
  return (
    status !== null &&
    status !== undefined &&
    (TERMINAL_STATUSES as string[]).includes(status)
  );
}

/** Plain-language reason for a failed extraction (doc 05 §4). */
export function failureReason(metadata: Record<string, unknown>): string {
  const code = typeof metadata.error_code === "string" ? metadata.error_code : "";
  switch (code) {
    case "EXTRACTION_TIMEOUT":
      return "Extraction took longer than the 60-second limit.";
    case "WORKER_CRASHED":
      return "The extraction worker stopped unexpectedly.";
    case "STORAGE_READ_FAILED":
      return "The stored file could not be read.";
    case "PARSER_ERROR":
      return "The file could not be read as a PDF or DOCX document.";
    case "EMPTY_EXTRACTION":
      return "No text was found in the document.";
    case "ENCRYPTED_DOCUMENT":
      return "This PDF is password-protected. Remove the password and upload again.";
    default:
      return "Extraction failed for an unknown reason.";
  }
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

export function getContract(
  token: string,
  contractId: string,
): Promise<ContractSummary> {
  return request<ContractSummary>(`/api/v1/contracts/${contractId}`, token);
}

async function requestJson<T>(
  path: string,
  token: string,
  method: string,
  body: unknown,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  const parsed = (await response.json()) as {
    error?: { code?: string; message?: string };
  } & T;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      parsed.error?.code ?? "UNKNOWN_ERROR",
      parsed.error?.message ?? `Request failed with status ${response.status}`,
    );
  }
  return parsed as T;
}

export function createContract(
  token: string,
  body: ContractCreateIn,
): Promise<ContractSummary> {
  return requestJson<ContractSummary>("/api/v1/contracts", token, "POST", body);
}

export function listVersions(
  token: string,
  contractId: string,
): Promise<DocumentVersionList> {
  return request<DocumentVersionList>(
    `/api/v1/contracts/${contractId}/documents`,
    token,
  );
}

export function getVersion(
  token: string,
  versionId: string,
): Promise<DocumentVersion> {
  return request<DocumentVersion>(`/api/v1/documents/${versionId}`, token);
}

export function listPages(
  token: string,
  versionId: string,
  limit = 100,
  offset = 0,
): Promise<DocumentPageList> {
  return request<DocumentPageList>(
    `/api/v1/documents/${versionId}/pages?limit=${limit}&offset=${offset}`,
    token,
  );
}

/** One page of a version's clauses, in ordinal order (M2-A). */
export function listClauses(
  token: string,
  versionId: string,
  limit = 100,
  offset = 0,
): Promise<ClauseList> {
  return request<ClauseList>(
    `/api/v1/documents/${versionId}/clauses?limit=${limit}&offset=${offset}`,
    token,
  );
}

/**
 * All clauses of a version, in ordinal order. The list endpoint is
 * paginated (default limit 20 server-side), so this follows pages
 * until `total` is reached instead of assuming one page covers a
 * document. A version with no segmentation returns an empty list.
 */
export async function listAllClauses(
  token: string,
  versionId: string,
): Promise<Clause[]> {
  const all: Clause[] = [];
  const limit = 100;
  let offset = 0;
  let total = Infinity;
  while (all.length < total) {
    const page = await listClauses(token, versionId, limit, offset);
    total = page.total;
    all.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0) break;
  }
  return all.sort((a, b) => a.ordinal - b.ordinal);
}

/** One clause with its exact source span (M2-A). */
export function getClause(token: string, clauseId: string): Promise<Clause> {
  return request<Clause>(`/api/v1/clauses/${clauseId}`, token);
}

/** Segment a version into clauses (M2-A; 409 unless ready/partial). */
export function segmentDocument(
  token: string,
  versionId: string,
): Promise<SegmentResult> {
  return requestJson<SegmentResult>(
    `/api/v1/documents/${versionId}/segment`,
    token,
    "POST",
    {},
  );
}

export function retryExtraction(
  token: string,
  versionId: string,
): Promise<DocumentVersion> {
  return requestJson<DocumentVersion>(
    `/api/v1/documents/${versionId}/retry-extraction`,
    token,
    "POST",
    {},
  );
}

export function listAuditEvents(
  token: string,
  contractId: string,
): Promise<AuditEventList> {
  return request<AuditEventList>(
    `/api/v1/contracts/${contractId}/audit-events`,
    token,
  );
}

export async function downloadDocument(
  token: string,
  versionId: string,
): Promise<{ blob: Blob; filename: string }> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/documents/${versionId}/download`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  if (!response.ok) {
    const parsed = (await response.json().catch(() => ({}))) as {
      error?: { code?: string; message?: string };
    };
    throw new ApiError(
      response.status,
      parsed.error?.code ?? "UNKNOWN_ERROR",
      parsed.error?.message ?? `Download failed with status ${response.status}`,
    );
  }
  const disposition = response.headers.get("content-disposition") ?? "";
  const match = /filename\*=UTF-8''([^;]+)|filename="([^"]+)"/.exec(disposition);
  const filename = decodeURIComponent(match?.[1] ?? match?.[2] ?? "document");
  return { blob: await response.blob(), filename };
}

export interface UploadProgress {
  loaded: number;
  total: number;
}

// ---------------------------------------------------------------------------
// Risk analysis (M3-B; docs/API.md §5/§8/§9, docs/m3/12). The analysis
// runs synchronously: POST /analyze returns 200 with the completed
// (or failed) run — the UI never polls for a queued run. Findings
// are contract-scoped server-side and exclude stale/invalidated
// candidates by default; callers filter to one document version
// client-side (there is no version filter on the list endpoint).
// ---------------------------------------------------------------------------

export type AnalysisPurpose = "evaluation" | "review";

export interface AnalysisRun {
  id: string;
  document_version_id: string;
  contract_id: string;
  status: string;
  error_code: string | null;
  rule_version: string;
  classifier_version: string;
  taxonomy_version: string;
  rubric_version: string;
  verifier_version: string;
  run_purpose: string;
  summary: Record<string, unknown>;
  created_at: string;
  completed_at: string | null;
}

export interface EvidenceSpan {
  id: string;
  clause_id: string | null;
  document_version_id: string;
  start_char: number;
  end_char: number;
  page_number: number;
  end_page: number;
  quoted_text: string;
  verification_status: string;
  verifier_version: string;
  evidence_role: string | null;
}

export interface RiskFinding {
  id: string;
  analysis_run_id: string;
  contract_id: string;
  document_version_id: string;
  primary_clause_id: string | null;
  risk_category: string;
  severity: string;
  review_priority: string;
  title: string;
  explanation: string;
  severity_rationale: string;
  confidence: string;
  source_method: string;
  rule_id: string;
  rule_version: string;
  taxonomy_version: string;
  rubric_version: string;
  classifier_version: string;
  review_status: string;
  candidate_status: string;
  invalidation_reason: string | null;
  evidence_verification_status: string;
  evidence: EvidenceSpan[];
  disclaimer: string;
  disclaimer_full: string;
  disclaimer_provisional: boolean;
  created_at: string;
}

export interface RiskFindingList {
  items: RiskFinding[];
  total: number;
  disclaimer: string;
  disclaimer_full: string;
  disclaimer_provisional: boolean;
}

export interface PerRuleOutcome {
  rule_id: string;
  candidates: number;
  abstentions: number;
  rejected_verification: number;
}

export interface RunOutcomes {
  run_id: string;
  candidates: number;
  abstentions: number;
  rejected_verification: number;
  per_rule: PerRuleOutcome[];
  per_category_abstention_rates: Record<string, number>;
}

export interface ListFindingsParams {
  severity?: string;
  review_status?: string;
  candidate_status?: string;
  risk_category?: string;
  rule_id?: string;
  limit?: number;
  offset?: number;
}

/**
 * Run an analysis over a version (M3-B; synchronous 200 with the
 * completed run). `purpose` is "evaluation" (default) or "review";
 * a review-purpose run without a recorded D-10 review is refused
 * with 422 REVIEW_NOT_COMPLETE, and an unsegmented version with
 * 409 NOT_SEGMENTED. Re-running the same inputs returns the same
 * completed run (same run id, no duplicate candidates).
 */
export function analyzeContract(
  token: string,
  contractId: string,
  documentVersionId: string,
  purpose: AnalysisPurpose = "evaluation",
): Promise<AnalysisRun> {
  return requestJson<AnalysisRun>(
    `/api/v1/contracts/${contractId}/analyze`,
    token,
    "POST",
    { document_version_id: documentVersionId, purpose },
  );
}

/** One analysis run: status, configuration, summary counts. */
export function getAnalysisRun(
  token: string,
  runId: string,
): Promise<AnalysisRun> {
  return request<AnalysisRun>(`/api/v1/analysis-runs/${runId}`, token);
}

/** One page of a contract's current findings, server-side filtered. */
export function listFindings(
  token: string,
  contractId: string,
  params: ListFindingsParams = {},
): Promise<RiskFindingList> {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value));
  }
  const suffix = query.size > 0 ? `?${query.toString()}` : "";
  return request<RiskFindingList>(
    `/api/v1/contracts/${contractId}/findings${suffix}`,
    token,
  );
}

/**
 * All current findings of a contract, in list order. The list
 * endpoint is paginated (default limit 20 server-side), so this
 * follows pages until `total` is reached. Stale/invalidated
 * findings are excluded by the server default — they are never
 * re-added client-side.
 */
export async function listAllFindings(
  token: string,
  contractId: string,
): Promise<RiskFindingList> {
  const all: RiskFinding[] = [];
  const limit = 100;
  let offset = 0;
  let total = Infinity;
  let disclaimer = "";
  let disclaimerFull = "";
  let disclaimerProvisional = true;
  while (all.length < total) {
    const page = await listFindings(token, contractId, { limit, offset });
    total = page.total;
    disclaimer = page.disclaimer;
    disclaimerFull = page.disclaimer_full;
    disclaimerProvisional = page.disclaimer_provisional;
    all.push(...page.items);
    offset += page.items.length;
    if (page.items.length === 0) break;
  }
  return {
    items: all,
    total,
    disclaimer,
    disclaimer_full: disclaimerFull,
    disclaimer_provisional: disclaimerProvisional,
  };
}

/** One finding with its verified evidence spans. */
export function getFinding(
  token: string,
  findingId: string,
): Promise<RiskFinding> {
  return request<RiskFinding>(`/api/v1/findings/${findingId}`, token);
}

/** Run diagnostics: per-rule counts + per-category abstention rates. */
export function getRunOutcomes(
  token: string,
  runId: string,
): Promise<RunOutcomes> {
  return request<RunOutcomes>(`/api/v1/analysis-runs/${runId}/outcomes`, token);
}

/**
 * Upload one file with progress events and cancellation (doc 05 §3).
 * fetch() reports no upload progress, so this uses XMLHttpRequest.
 * The server re-validates everything; the client-side pre-checks in
 * the dropzone are a courtesy only.
 */
export function uploadDocument(
  token: string,
  contractId: string,
  file: File,
  onProgress: (progress: UploadProgress) => void,
  signal: AbortSignal,
): Promise<UploadResult> {
  return new Promise<UploadResult>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", file);
    xhr.open("POST", `${API_BASE_URL}/api/v1/contracts/${contractId}/documents`);
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress({ loaded: event.loaded, total: event.total });
      }
    };
    signal.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.onload = () => {
      let parsed: {
        error?: { code?: string; message?: string };
      } & UploadResult;
      try {
        parsed = JSON.parse(xhr.responseText) as typeof parsed;
      } catch {
        reject(new ApiError(xhr.status, "UNKNOWN_ERROR", "The upload failed."));
        return;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed as UploadResult);
      } else {
        reject(
          new ApiError(
            xhr.status,
            parsed.error?.code ?? "UNKNOWN_ERROR",
            parsed.error?.message ?? `Upload failed with status ${xhr.status}`,
          ),
        );
      }
    };
    xhr.onerror = () => {
      reject(
        new ApiError(0, "NETWORK_ERROR", "Could not reach the local API."),
      );
    };
    xhr.onabort = () => {
      reject(new ApiError(0, "ABORTED", "Upload cancelled."));
    };
    xhr.send(form);
  });
}
