import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, FileWarning } from "lucide-react";
import * as pdfjsLib from "pdfjs-dist";
import pdfWorkerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";
import { ApiError, fetchAuthenticatedPdfBytes } from "@/api/client";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

interface PdfViewerProps {
  documentId: string;
  filename: string;
  targetPage?: number;
}

export function PdfViewer({ documentId, filename, targetPage }: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<pdfjsLib.PDFDocumentProxy | null>(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [numPages, setNumPages] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [rawBytes, setRawBytes] = useState<ArrayBuffer | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setPdfDoc(null);
    setPageNumber(1);

    fetchAuthenticatedPdfBytes(documentId)
      .then(async (bytes) => {
        if (cancelled) return;
        setRawBytes(bytes.slice(0));
        const task = pdfjsLib.getDocument({ data: new Uint8Array(bytes) });
        const doc = await task.promise;
        if (cancelled) {
          await doc.destroy();
          return;
        }
        setPdfDoc(doc);
        setNumPages(doc.numPages);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError ? err.message : "Unable to render PDF preview."
        );
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [documentId]);

  useEffect(() => {
    if (targetPage && numPages > 0) {
      const clamped = Math.min(Math.max(1, targetPage), numPages);
      setPageNumber(clamped);
    }
  }, [targetPage, numPages]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let renderTask: pdfjsLib.RenderTask | null = null;
    let cancelled = false;

    pdfDoc.getPage(pageNumber).then((page: pdfjsLib.PDFPageProxy) => {
      if (cancelled || !canvasRef.current) return;
      const viewport = page.getViewport({ scale: 1.25 });
      const canvas = canvasRef.current;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      canvas.height = viewport.height;
      canvas.width = viewport.width;
      renderTask = page.render({ canvasContext: ctx, viewport });
      renderTask.promise.catch(() => {
        // Ignore cancellation errors on rapid page switches
      });
    });

    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [pdfDoc, pageNumber]);

  const handleDownload = () => {
    if (!rawBytes) return;
    const blob = new Blob([rawBytes], { type: "application/pdf" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="h-[520px] flex items-center justify-center border border-slate-200 rounded-lg bg-slate-100">
        <p className="text-sm text-slate-500">Loading PDF preview...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6 border border-slate-200 rounded-lg bg-white space-y-3">
        <div className="flex items-center gap-2 text-slate-700">
          <FileWarning className="h-5 w-5 text-amber-600" />
          <span className="text-sm font-medium">PDF Preview Unavailable</span>
        </div>
        <Alert variant="error">{error}</Alert>
      </div>
    );
  }

  return (
    <div className="border border-slate-200 rounded-lg bg-slate-100 overflow-hidden">
      <div className="flex items-center justify-between px-3 py-2 bg-white border-b border-slate-200">
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={pageNumber <= 1}
            onClick={() => setPageNumber((p) => Math.max(1, p - 1))}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <span className="text-xs font-medium text-slate-700">
            Page {pageNumber} of {numPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={pageNumber >= numPages}
            onClick={() => setPageNumber((p) => Math.min(numPages, p + 1))}
            aria-label="Next page"
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>

        <Button
          variant="outline"
          size="sm"
          onClick={handleDownload}
          disabled={!rawBytes}
        >
          <Download className="h-3.5 w-3.5" />
          Download PDF
        </Button>
      </div>

      <div className="max-h-[680px] overflow-auto p-4 flex justify-center">
        <canvas ref={canvasRef} className="shadow-sm bg-white max-w-full h-auto" />
      </div>
    </div>
  );
}
