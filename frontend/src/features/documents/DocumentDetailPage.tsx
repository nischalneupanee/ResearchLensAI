import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, RefreshCw } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  api,
  ApiError,
  type DocumentChunk,
  type DocumentDetail,
  type EmbeddingStatus,
} from "@/api/client";
import { PdfViewer } from "@/components/pdf/PdfViewer";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ResearchQAPanel } from "@/features/qa/ResearchQAPanel";

export function DocumentDetailPage() {
  const { documentId } = useParams<{ documentId: string }>();
  const [searchParams] = useSearchParams();
  const initialPage = Number(searchParams.get("page") || "1") || 1;
  const [targetPage, setTargetPage] = useState<number>(initialPage);
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [embStatus, setEmbStatus] = useState<EmbeddingStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDocument = useCallback(async () => {
    if (!documentId) return;
    try {
      const detail = await api.getDocument(documentId);
      setDoc(detail);
      if (detail.latest_version?.status === "completed") {
        const [chunkPage, emb] = await Promise.all([
          api.listDocumentChunks(documentId, 30, 0),
          api.getEmbeddingStatus(documentId).catch(() => null),
        ]);
        setChunks(chunkPage.items);
        setEmbStatus(emb);
      }
      setError(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load document."
      );
    } finally {
      setLoading(false);
    }
  }, [documentId]);

  useEffect(() => {
    setLoading(true);
    void loadDocument();
  }, [loadDocument]);

  useEffect(() => {
    const status = doc?.latest_version?.status;
    if (status !== "queued" && status !== "processing") return;
    const timer = setInterval(() => {
      void loadDocument();
    }, 3000);
    return () => clearInterval(timer);
  }, [doc?.latest_version?.status, loadDocument]);

  const handleRetry = async () => {
    if (!documentId) return;
    try {
      await api.retryDocument(documentId);
      await loadDocument();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retry failed.");
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-500">Loading paper details...</p>;
  }

  if (error || !doc) {
    return (
      <div className="space-y-4">
        <Link
          to="/libraries"
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Libraries
        </Link>
        <Alert variant="error">{error || "Document not found."}</Alert>
      </div>
    );
  }

  const ver = doc.latest_version;

  return (
    <div className="space-y-6">
      <div>
        <Link
          to={`/libraries/${doc.library_id}`}
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900 mb-3"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Library
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {doc.title}
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              {ver?.original_filename} · Version {ver?.version_number ?? 1}
              {ver?.page_count != null ? ` · ${ver.page_count} pages` : ""}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Badge
              variant={
                ver?.status === "completed"
                  ? "emerald"
                  : ver?.status === "failed"
                    ? "rose"
                    : "indigo"
              }
            >
              {ver?.status || "unknown"}
            </Badge>
            {ver?.status === "failed" && (
              <Button variant="outline" size="sm" onClick={handleRetry}>
                <RefreshCw className="h-3.5 w-3.5" />
                Retry Processing
              </Button>
            )}
          </div>
        </div>
      </div>

      {ver?.status === "failed" && (
        <Alert variant="error">
          <strong>{ver.error_code || "PROCESSING_FAILED"}:</strong>{" "}
          {ver.error_message || "Document processing failed."}
        </Alert>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <PdfViewer
          documentId={doc.id}
          filename={ver?.original_filename || "paper.pdf"}
          targetPage={targetPage}
        />

        <div className="space-y-6">
          {ver?.status === "completed" && (
            <ResearchQAPanel
              libraryId={doc.library_id}
              documentIds={[doc.id]}
              onCitationClick={(cit) => setTargetPage(cit.page_number)}
            />
          )}

          {embStatus && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between pb-2">
                <div>
                  <CardTitle className="text-sm">Embedding Status</CardTitle>
                  <CardDescription className="text-xs">
                    {embStatus.embedding_model} ({embStatus.embedding_dimensions}d)
                  </CardDescription>
                </div>
                <Badge
                  variant={
                    embStatus.embedding_status === "completed"
                      ? "emerald"
                      : embStatus.embedding_status === "failed"
                        ? "rose"
                        : "amber"
                  }
                >
                  {embStatus.embedded_chunks}/{embStatus.total_chunks} embedded
                </Badge>
              </CardHeader>
              {embStatus.embedding_error && (
                <CardContent className="pt-0 space-y-2">
                  <p className="text-xs text-rose-700">
                    {embStatus.embedding_error}
                  </p>
                </CardContent>
              )}
              {(embStatus.embedding_status === "failed" ||
                embStatus.embedding_status === "pending") && (
                <CardContent className="pt-0">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      await api.retryEmbeddings(doc.id).catch((err) => {
                        setError(
                          err instanceof ApiError
                            ? err.message
                            : "Embedding retry failed."
                        );
                      });
                      await loadDocument();
                    }}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    Retry Embeddings
                  </Button>
                </CardContent>
              )}
            </Card>
          )}
          <Card>
            <CardHeader>
              <CardTitle>Extracted Metadata</CardTitle>
              <CardDescription>
                Distinguishes embedded PDF metadata from content-inferred
                fields.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              <div>
                <span className="font-medium text-slate-700">
                  PDF Metadata Title:
                </span>{" "}
                <span className="text-slate-600">
                  {ver?.pdf_metadata?.title || "Not present"}
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-700">
                  PDF Metadata Author:
                </span>{" "}
                <span className="text-slate-600">
                  {ver?.pdf_metadata?.author || "Not present"}
                </span>
              </div>
              <div>
                <span className="font-medium text-slate-700">
                  Inferred Title:
                </span>{" "}
                <span className="text-slate-600">
                  {ver?.inferred_title || "Not inferred"}
                </span>
              </div>
              {ver?.inferred_abstract && (
                <div>
                  <span className="font-medium text-slate-700 block mb-1">
                    Inferred Abstract:
                  </span>
                  <p className="text-slate-600 text-xs leading-relaxed bg-slate-50 p-3 rounded border border-slate-200">
                    {ver.inferred_abstract}
                  </p>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Extracted Chunks ({doc.chunk_count})</CardTitle>
              <CardDescription>
                Section-aware, page-indexed text segments ready for M3
                embeddings.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {chunks.length === 0 ? (
                <p className="text-sm text-slate-500">
                  {ver?.status === "completed"
                    ? "No chunks available."
                    : "Chunks will appear once background processing completes."}
                </p>
              ) : (
                <div className="space-y-3 max-h-[420px] overflow-y-auto pr-1">
                  {chunks.map((ch) => (
                    <div
                      key={ch.id}
                      className="rounded-md border border-slate-200 p-3 space-y-1.5 bg-slate-50"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Badge variant="indigo">{ch.section_name}</Badge>
                        <span className="text-xs text-slate-500">
                          #{ch.chunk_index} · p. {ch.page_start}
                          {ch.page_end !== ch.page_start
                            ? `–${ch.page_end}`
                            : ""}{" "}
                          · ~{ch.token_count} tok
                        </span>
                      </div>
                      <p className="text-xs text-slate-700 leading-relaxed whitespace-pre-line">
                        {ch.content}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
