import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import {
  ArrowLeft,
  FileText,
  RefreshCw,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import {
  api,
  ApiError,
  uploadLibraryDocument,
  type DocumentSummary,
  type Library,
} from "@/api/client";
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

const MAX_CLIENT_UPLOAD_MB = 50;

function statusBadge(status: string | null) {
  switch (status) {
    case "completed":
      return <Badge variant="emerald">Completed</Badge>;
    case "processing":
      return <Badge variant="indigo">Processing</Badge>;
    case "queued":
      return <Badge variant="amber">Queued</Badge>;
    case "failed":
      return <Badge variant="rose">Failed</Badge>;
    default:
      return <Badge>Uploaded</Badge>;
  }
}

export function LibraryDetailPage() {
  const { libraryId } = useParams<{ libraryId: string }>();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [library, setLibrary] = useState<Library | null>(null);
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!libraryId) return;
    try {
      const [lib, docsPage] = await Promise.all([
        api.getLibrary(libraryId),
        api.listLibraryDocuments(libraryId),
      ]);
      setLibrary(lib);
      setDocuments(docsPage.items);
      setError(null);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load library."
      );
    } finally {
      setLoading(false);
    }
  }, [libraryId]);

  useEffect(() => {
    setLoading(true);
    void loadData();
  }, [loadData]);

  // Poll only while at least one document is queued or processing
  useEffect(() => {
    const hasActive = documents.some(
      (d) =>
        d.latest_version_status === "queued" ||
        d.latest_version_status === "processing"
    );
    if (!hasActive) return;

    const timer = setInterval(() => {
      void loadData();
    }, 3000);
    return () => clearInterval(timer);
  }, [documents, loadData]);

  const handleFileSelected = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file || !libraryId) return;

    setError(null);
    setUploadNotice(null);

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Only PDF files (.pdf) are supported.");
      return;
    }
    if (file.size > MAX_CLIENT_UPLOAD_MB * 1024 * 1024) {
      setError(`File exceeds maximum allowed size of ${MAX_CLIENT_UPLOAD_MB} MB.`);
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    try {
      const res = await uploadLibraryDocument(libraryId, file, setUploadProgress);
      setDocuments((prev) => [res.document, ...prev]);
      setUploadNotice(
        `"${res.version.original_filename}" uploaded and queued for background text extraction.`
      );
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "PDF upload failed."
      );
    } finally {
      setUploading(false);
    }
  };

  const handleRetry = async (docId: string) => {
    setError(null);
    try {
      await api.retryDocument(docId);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retry failed.");
    }
  };

  const handleDelete = async (docId: string) => {
    setError(null);
    try {
      await api.deleteDocument(docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  if (loading) {
    return <p className="text-sm text-slate-500">Loading library...</p>;
  }

  if (error && !library) {
    return (
      <div className="space-y-4">
        <Link
          to="/libraries"
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Libraries
        </Link>
        <Alert variant="error">{error}</Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <Link
          to="/libraries"
          className="inline-flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900 mb-3"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Libraries
        </Link>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {library?.name}
            </h1>
            {library?.description && (
              <p className="text-sm text-slate-500 mt-1">
                {library.description}
              </p>
            )}
          </div>
          <Badge variant="indigo">{documents.length} papers</Badge>
        </div>
      </div>

      {error && <Alert variant="error">{error}</Alert>}
      {uploadNotice && <Alert variant="info">{uploadNotice}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <UploadCloud className="h-4 w-4 text-indigo-600" />
            Upload Research Paper (PDF)
          </CardTitle>
          <CardDescription>
            Digital-text academic PDFs up to {MAX_CLIENT_UPLOAD_MB} MB. Scanned
            image-only PDFs are detected and flagged.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            aria-label="Select PDF file"
            className="hidden"
            onChange={handleFileSelected}
          />
          <div className="flex flex-wrap items-center gap-3">
            <Button
              type="button"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
            >
              <UploadCloud className="h-4 w-4" />
              {uploading ? `Uploading (${uploadProgress}%)...` : "Select PDF"}
            </Button>
            {uploading && (
              <div className="flex-1 min-w-[180px] max-w-xs bg-slate-200 rounded-full h-2 overflow-hidden">
                <div
                  className="bg-indigo-600 h-2 transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {documents.some((d) => d.latest_version_status === "completed") &&
        libraryId && <ResearchQAPanel libraryId={libraryId} />}

      <Card>
        <CardHeader>
          <CardTitle>Papers in this Library</CardTitle>
        </CardHeader>
        <CardContent>
          {documents.length === 0 ? (
            <div className="py-10 text-center space-y-2">
              <FileText className="h-8 w-8 text-slate-400 mx-auto" />
              <p className="text-sm font-medium text-slate-900">
                No papers in this library yet
              </p>
              <p className="text-sm text-slate-500 max-w-md mx-auto">
                Upload a PDF above to extract text, metadata, and page-indexed
                chunks.
              </p>
            </div>
          ) : (
            <ul className="divide-y divide-slate-200">
              {documents.map((doc) => (
                <li
                  key={doc.id}
                  className="py-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <Link
                        to={`/documents/${doc.id}`}
                        className="text-sm font-semibold text-slate-900 hover:text-indigo-600"
                      >
                        {doc.title}
                      </Link>
                      {statusBadge(doc.latest_version_status)}
                      {doc.page_count != null && (
                        <Badge>{doc.page_count} pages</Badge>
                      )}
                    </div>
                    <p className="text-xs text-slate-500">
                      {doc.authors.length > 0
                        ? doc.authors.join(", ")
                        : "Authors not extracted"}{" "}
                      · Uploaded{" "}
                      {new Date(doc.created_at).toLocaleDateString()}
                    </p>
                    {doc.latest_version_status === "failed" &&
                      doc.error_message && (
                        <p className="text-xs text-rose-700">
                          {doc.error_code ? `[${doc.error_code}] ` : ""}
                          {doc.error_message}
                        </p>
                      )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    <Link to={`/documents/${doc.id}`}>
                      <Button variant="outline" size="sm">
                        Inspect
                      </Button>
                    </Link>
                    {doc.latest_version_status === "failed" && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => handleRetry(doc.id)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Retry
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Delete ${doc.title}`}
                      onClick={() => handleDelete(doc.id)}
                    >
                      <Trash2 className="h-4 w-4 text-slate-500 hover:text-rose-600" />
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
