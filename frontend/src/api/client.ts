export interface User {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Library {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentSummary {
  id: string;
  library_id: string;
  title: string;
  short_citation: string | null;
  authors: string[];
  publication_year: number | null;
  venue: string | null;
  current_version_id: string | null;
  latest_version_status: string | null;
  page_count: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
}

export interface PaginatedDocumentsResponse {
  items: DocumentSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface DocumentVersion {
  id: string;
  document_id: string;
  version_number: number;
  original_filename: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count: number | null;
  embedding_model: string;
  embedding_dimensions: number;
  status: string;
  error_code: string | NoneOrString;
  error_message: string | null;
  pdf_metadata: Record<string, string | null>;
  inferred_title: string | NoneOrString;
  inferred_abstract: string | NoneOrString;
  processing_started_at: string | null;
  processing_completed_at: string | null;
  created_at: string;
}

type NoneOrString = string | null;

export interface ProcessingJob {
  id: string;
  document_version_id: string;
  job_type: string;
  status: string;
  progress_pct: number;
  error_code: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface DocumentDetail {
  id: string;
  library_id: string;
  title: string;
  short_citation: string | null;
  authors: string[];
  publication_year: number | null;
  venue: string | null;
  current_version_id: string | null;
  created_at: string;
  updated_at: string;
  latest_version: DocumentVersion | null;
  latest_job: ProcessingJob | null;
  chunk_count: number;
}

export interface DocumentStatus {
  document_id: string;
  version_id: string;
  status: string;
  progress_pct: number;
  page_count: number | null;
  error_code: string | null;
  error_message: string | null;
}

export interface DocumentUploadResponse {
  document: DocumentSummary;
  version: DocumentVersion;
  job: ProcessingJob;
}

export interface DocumentChunk {
  id: string;
  chunk_index: number;
  section_name: string;
  page_start: number;
  page_end: number;
  char_start: number;
  char_end: number;
  content: string;
  token_count: number;
}

export interface PaginatedChunksResponse {
  items: DocumentChunk[];
  total: number;
  limit: number;
  offset: number;
}

export interface EmbeddingStatus {
  document_id: string;
  version_id: string;
  embedding_model: string;
  embedding_dimensions: number;
  embedding_status: string;
  embedding_error: string | null;
  total_chunks: number;
  embedded_chunks: number;
  failed_chunks: number;
}

export interface VerifiedCitation {
  document_id: string;
  document_title: string;
  document_version_id: string;
  chunk_id: string;
  section_name: string;
  page_start: number;
  page_end: number;
  page_number: number;
  quote: string;
}

export interface VerifiedFact {
  statement: string;
  citations: VerifiedCitation[];
}

export interface EvidencePassage {
  chunk_id: string;
  document_id: string;
  document_title: string;
  document_version_id: string;
  section_name: string;
  page_start: number;
  page_end: number;
  content: string;
  dense_score: number | null;
  lexical_score: number | null;
  rrf_score: number;
}

export interface QAAnswerResponse {
  thread_id: string;
  message_id: string;
  analysis_run_id: string;
  question: string;
  answer_summary: string;
  source_supported_facts: VerifiedFact[];
  interpretation: string | null;
  insufficient_evidence: boolean;
  citations: VerifiedCitation[];
  supporting_evidence: EvidencePassage[];
}

export interface ComparisonSource {
  document_id: string;
  document_version_id: string;
  document_title: string;
  position: number;
}

export interface ComparisonCell {
  dimension_key: string;
  dimension_label: string;
  status: string;
  summary: string;
  evidence: Array<{
    document_id: string;
    document_version_id: string;
    document_title: string;
    chunk_id: string;
    page_number: number;
    quote: string;
    quote_verified: boolean;
  }>;
}

export interface ComparisonRecord {
  id: string;
  title: string;
  library_id: string | null;
  analysis_run_id: string | null;
  status: string;
  sources: ComparisonSource[];
  dimensions: Array<{ key: string; label: string }>;
  matrix_data: Record<string, Record<string, ComparisonCell>>;
  synthesis_data: {
    shared_objectives?: string[];
    common_methodologies?: string[];
    methodological_differences?: string[];
    dataset_and_setup_differences?: string[];
    findings_comparison?: string[];
    reported_limitations?: string[];
    inconsistencies?: string[];
    further_investigation?: string[];
    evidence_limitations_note?: string | null;
  };
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface OutlineItem {
  heading: string;
  description: string;
  focus_document_ids: string[];
}

export interface LiteratureReviewSection {
  id: string;
  section_order: number;
  heading: string;
  content: string;
  citations_json: Array<{
    document_id: string;
    document_title: string;
    page_number: number;
    quote: string;
    quote_verified?: boolean;
  }>;
  is_user_edited: boolean;
  updated_at: string;
}

export interface LiteratureReviewSource {
  document_id: string;
  document_version_id: string;
  document_title: string;
  authors_json: string[];
  publication_year: number | null;
  venue: string | null;
  position: number;
}

export interface AuditFinding {
  severity: "error" | "warning";
  category: string;
  section_heading: string;
  message: string;
  check_type: "deterministic" | "semantic_llm";
}

export interface LiteratureReviewRecord {
  id: string;
  title: string;
  library_id: string | null;
  analysis_run_id: string | null;
  topic: string;
  research_question: string;
  scope_notes: string | null;
  target_length: "short" | "medium" | "comprehensive";
  status: string;
  sources: LiteratureReviewSource[];
  outline_json: OutlineItem[];
  evidence_count: number;
  sections: LiteratureReviewSection[];
  grounding_audit_json: {
    passed?: boolean;
    deterministic_checks_run?: string[];
    semantic_review_performed?: boolean;
    total_sections_audited?: number;
    total_citations_checked?: number;
    valid_reference_count?: number;
    quote_verified_count?: number;
    findings?: AuditFinding[];
    limitation_note?: string;
  };
  error_message: string | null;
  created_at: string;
  updated_at: string;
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

const API_BASE = "/api/v1";

const ACCESS_KEY = "rl_access_token";
const REFRESH_KEY = "rl_refresh_token";

export function getStoredTokens() {
  return {
    accessToken: localStorage.getItem(ACCESS_KEY),
    refreshToken: localStorage.getItem(REFRESH_KEY),
  };
}

export function setStoredTokens(accessToken: string, refreshToken: string) {
  localStorage.setItem(ACCESS_KEY, accessToken);
  localStorage.setItem(REFRESH_KEY, refreshToken);
}

export function clearStoredTokens() {
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let refreshInFlight: Promise<boolean> | null = null;

async function tryRefreshTokens(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  const { refreshToken } = getStoredTokens();
  if (!refreshToken) return false;

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) {
        clearStoredTokens();
        return false;
      }
      const data = (await res.json()) as AuthResponse;
      setStoredTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  auth = true,
  allowRetry = true
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) {
    const { accessToken } = getStoredTokens();
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (res.status === 401 && auth && allowRetry) {
    const refreshed = await tryRefreshTokens();
    if (refreshed) {
      return request<T>(path, options, auth, false);
    }
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const code = data?.error?.code || "REQUEST_FAILED";
    const message = data?.error?.message || `Request failed (${res.status})`;
    throw new ApiError(res.status, code, message);
  }
  return data as T;
}

export function uploadLibraryDocument(
  libraryId: string,
  file: File,
  onProgress?: (pct: number) => void
): Promise<DocumentUploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}/libraries/${libraryId}/documents`);

    const { accessToken } = getStoredTokens();
    if (accessToken) {
      xhr.setRequestHeader("Authorization", `Bearer ${accessToken}`);
    }

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && onProgress) {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };

    xhr.onload = () => {
      try {
        const data = JSON.parse(xhr.responseText || "{}");
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(data as DocumentUploadResponse);
        } else {
          reject(
            new ApiError(
              xhr.status,
              data?.error?.code || "UPLOAD_FAILED",
              data?.error?.message || `Upload failed (${xhr.status})`
            )
          );
        }
      } catch {
        reject(new ApiError(xhr.status, "UPLOAD_FAILED", "Invalid server response."));
      }
    };

    xhr.onerror = () => {
      reject(new ApiError(0, "NETWORK_ERROR", "Network error during upload."));
    };

    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

export async function fetchAuthenticatedPdfBytes(documentId: string): Promise<ArrayBuffer> {
  const { accessToken } = getStoredTokens();
  const headers: HeadersInit = {};
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }
  const res = await fetch(`${API_BASE}/documents/${documentId}/file`, { headers });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new ApiError(
      res.status,
      data?.error?.code || "PDF_FETCH_FAILED",
      data?.error?.message || "Failed to load PDF file."
    );
  }
  return res.arrayBuffer();
}

export const api = {
  register: (payload: {
    email: string;
    password: string;
    full_name?: string;
  }) =>
    request<AuthResponse>(
      "/auth/register",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  login: (payload: { email: string; password: string }) =>
    request<AuthResponse>(
      "/auth/login",
      { method: "POST", body: JSON.stringify(payload) },
      false
    ),

  logout: (refreshToken: string | null) =>
    request<{ status: string }>(
      "/auth/logout",
      {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      },
      false
    ),

  me: () => request<User>("/auth/me"),

  listLibraries: () => request<Library[]>("/libraries"),

  createLibrary: (payload: { name: string; description?: string }) =>
    request<Library>("/libraries", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getLibrary: (id: string) => request<Library>(`/libraries/${id}`),

  updateLibrary: (id: string, payload: { name?: string; description?: string }) =>
    request<Library>(`/libraries/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteLibrary: (id: string) =>
    request<void>(`/libraries/${id}`, { method: "DELETE" }),

  listLibraryDocuments: (id: string, limit = 50, offset = 0) =>
    request<PaginatedDocumentsResponse>(
      `/libraries/${id}/documents?limit=${limit}&offset=${offset}`
    ),

  getDocument: (documentId: string) =>
    request<DocumentDetail>(`/documents/${documentId}`),

  getDocumentStatus: (documentId: string) =>
    request<DocumentStatus>(`/documents/${documentId}/status`),

  listDocumentChunks: (documentId: string, limit = 50, offset = 0) =>
    request<PaginatedChunksResponse>(
      `/documents/${documentId}/chunks?limit=${limit}&offset=${offset}`
    ),

  retryDocument: (documentId: string) =>
    request<DocumentStatus>(`/documents/${documentId}/retry`, {
      method: "POST",
    }),

  deleteDocument: (documentId: string) =>
    request<void>(`/documents/${documentId}`, { method: "DELETE" }),

  getEmbeddingStatus: (documentId: string) =>
    request<EmbeddingStatus>(`/documents/${documentId}/embeddings/status`),

  retryEmbeddings: (documentId: string) =>
    request<{ status: string }>(`/documents/${documentId}/embeddings/retry`, {
      method: "POST",
    }),

  askQuestion: (payload: {
    library_id: string;
    question: string;
    document_ids?: string[];
    thread_id?: string;
  }) =>
    request<QAAnswerResponse>("/qa/ask", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listComparisons: () => request<ComparisonRecord[]>("/comparisons"),

  createComparison: (payload: {
    title: string;
    library_id?: string;
    document_ids: string[];
    run_immediately?: boolean;
  }) =>
    request<ComparisonRecord>("/comparisons", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteComparison: (id: string) =>
    request<void>(`/comparisons/${id}`, { method: "DELETE" }),

  listLiteratureReviews: () =>
    request<LiteratureReviewRecord[]>("/literature-reviews"),

  createLiteratureReview: (payload: {
    title: string;
    library_id?: string;
    document_ids: string[];
    topic: string;
    research_question: string;
    scope_notes?: string;
    target_length?: "short" | "medium" | "comprehensive";
  }) =>
    request<LiteratureReviewRecord>("/literature-reviews", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateReviewOutline: (id: string) =>
    request<LiteratureReviewRecord>(`/literature-reviews/${id}/outline`, {
      method: "POST",
    }),

  updateReviewOutline: (id: string, outline: OutlineItem[]) =>
    request<LiteratureReviewRecord>(`/literature-reviews/${id}/outline`, {
      method: "PUT",
      body: JSON.stringify({ outline }),
    }),

  draftReviewSection: (id: string, sectionIndex: number) =>
    request<LiteratureReviewRecord>(
      `/literature-reviews/${id}/sections/${sectionIndex}/draft`,
      { method: "POST" }
    ),

  updateReviewSection: (
    id: string,
    sectionId: string,
    payload: { heading?: string; content: string }
  ) =>
    request<LiteratureReviewRecord>(
      `/literature-reviews/${id}/sections/${sectionId}`,
      { method: "PUT", body: JSON.stringify(payload) }
    ),

  auditLiteratureReview: (id: string) =>
    request<LiteratureReviewRecord>(`/literature-reviews/${id}/audit`, {
      method: "POST",
    }),

  deleteLiteratureReview: (id: string) =>
    request<void>(`/literature-reviews/${id}`, { method: "DELETE" }),
};

export async function downloadAuthenticatedExport(
  urlPath: string,
  fallbackFilename: string
): Promise<void> {
  const { accessToken } = getStoredTokens();
  const headers: HeadersInit = {};
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }
  const res = await fetch(`${API_BASE}${urlPath}`, { headers });
  if (!res.ok) {
    throw new ApiError(res.status, "EXPORT_FAILED", "Export failed.");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fallbackFilename;
  a.click();
  URL.revokeObjectURL(url);
}
