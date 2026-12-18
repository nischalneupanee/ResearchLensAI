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

async function request<T>(
  path: string,
  options: RequestInit = {},
  auth = true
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
};
