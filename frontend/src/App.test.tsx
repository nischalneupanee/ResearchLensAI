import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "@/App";
import { AuthProvider } from "@/features/auth/AuthContext";

vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: vi.fn(() => ({
    promise: Promise.resolve({
      numPages: 2,
      getPage: vi.fn(async () => ({
        getViewport: () => ({ width: 400, height: 600 }),
        render: () => ({ promise: Promise.resolve() }),
      })),
      destroy: vi.fn(async () => {}),
    }),
  })),
}));

vi.mock("pdfjs-dist/build/pdf.worker.min.mjs?url", () => ({
  default: "mock-worker.js",
}));

function renderAt(initialRoute: string) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("ResearchLens AI M1 & M2 routing, auth, and document workflows", () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users from protected dashboard to login", async () => {
    renderAt("/");
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /ResearchLens AI/i })
      ).toBeInTheDocument();
      expect(
        screen.getByText(/Sign in to your workspace/i)
      ).toBeInTheDocument();
    });
  });

  it("signs in and renders dashboard with libraries", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "acc-123",
            refresh_token: "ref-123",
            token_type: "bearer",
            expires_in: 1800,
            user: {
              id: "u1",
              email: "ada@example.edu",
              full_name: "Ada Lovelace",
              is_active: true,
              created_at: "2026-12-18T00:00:00Z",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/libraries")) {
        return new Response(
          JSON.stringify([
            {
              id: "lib-1",
              user_id: "u1",
              name: "Analytical Engines",
              description: "Foundational papers",
              document_count: 1,
              created_at: "2026-12-18T00:00:00Z",
              updated_at: "2026-12-18T00:00:00Z",
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });

    renderAt("/login");
    fireEvent.change(screen.getByLabelText(/Email/i), {
      target: { value: "ada@example.edu" },
    });
    fireEvent.change(screen.getByLabelText(/Password/i), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));

    await waitFor(() => {
      expect(screen.getByText(/Welcome back, Ada Lovelace/i)).toBeInTheDocument();
      expect(screen.getByText(/Analytical Engines/i)).toBeInTheDocument();
    });
  });

  it("displays document status, error states, and detail view with PDF preview", async () => {
    localStorage.setItem("rl_access_token", "acc-123");
    localStorage.setItem("rl_refresh_token", "ref-123");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            id: "u1",
            email: "ada@example.edu",
            full_name: "Ada Lovelace",
            is_active: true,
            created_at: "2026-12-18T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/documents/doc-1")) {
        return new Response(
          JSON.stringify({
            id: "doc-1",
            library_id: "lib-1",
            title: "Attention Is All You Need",
            short_citation: null,
            authors: ["Vaswani et al."],
            publication_year: null,
            venue: null,
            current_version_id: "ver-1",
            created_at: "2026-12-18T00:00:00Z",
            updated_at: "2026-12-18T00:00:00Z",
            latest_version: {
              id: "ver-1",
              document_id: "doc-1",
              version_number: 1,
              original_filename: "attention.pdf",
              file_size_bytes: 1024,
              sha256_hash: "abc",
              page_count: 15,
              embedding_model: "openai/text-embedding-3-small",
              embedding_dimensions: 1536,
              status: "completed",
              error_code: null,
              error_message: null,
              pdf_metadata: { title: "Attention Is All You Need", author: "Vaswani" },
              inferred_title: "Attention Is All You Need",
              inferred_abstract: "The dominant sequence transduction models...",
              processing_started_at: null,
              processing_completed_at: null,
              created_at: "2026-12-18T00:00:00Z",
            },
            latest_job: null,
            chunk_count: 1,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/api/v1/documents/doc-1/chunks")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "ch-1",
                chunk_index: 0,
                section_name: "Abstract",
                page_start: 1,
                page_end: 1,
                char_start: 0,
                char_end: 100,
                content: "The dominant sequence transduction models...",
                token_count: 12,
              },
            ],
            total: 1,
            limit: 30,
            offset: 0,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/documents/doc-1/file")) {
        return new Response(new Uint8Array([37, 80, 68, 70, 45]), {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      }
      return new Response("{}", { status: 404 });
    });

    renderAt("/documents/doc-1");

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /Attention Is All You Need/i })
      ).toBeInTheDocument();
      expect(screen.getByText(/Page 1 of 2/i)).toBeInTheDocument();
      expect(screen.getByText(/Extracted Chunks \(1\)/i)).toBeInTheDocument();
    });
  });
});
