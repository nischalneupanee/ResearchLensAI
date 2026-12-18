import { useEffect, useState, type FormEvent } from "react";
import { FileSpreadsheet, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  type ComparisonRecord,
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
import { Input } from "@/components/ui/input";

function statusVariant(status: string) {
  switch (status) {
    case "Reported in source":
      return "emerald";
    case "Partially reported":
      return "indigo";
    case "Conflicting information across source passages":
      return "amber";
    case "Not reported":
    case "Unable to determine from the supplied text":
    default:
      return "neutral";
  }
}

export function ComparisonsPage() {
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [selectedLibraryId, setSelectedLibraryId] = useState<string>("");
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [title, setTitle] = useState("");
  const [comparisons, setComparisons] = useState<ComparisonRecord[]>([]);
  const [active, setActive] = useState<ComparisonRecord | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listLibraries(), api.listComparisons()])
      .then(([libs, comps]) => {
        setLibraries(libs);
        setComparisons(comps);
        if (libs.length > 0) setSelectedLibraryId(libs[0].id);
        if (comps.length > 0) setActive(comps[0]);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load data.")
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selectedLibraryId) {
      setDocs([]);
      return;
    }
    api
      .listLibraryDocuments(selectedLibraryId, 100, 0)
      .then((res) => setDocs(res.items))
      .catch(() => setDocs([]));
  }, [selectedLibraryId]);

  const toggleDoc = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId)
        ? prev.filter((id) => id !== docId)
        : prev.length < 5
          ? [...prev, docId]
          : prev
    );
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (selectedDocIds.length < 2) {
      setError("Select at least 2 processed papers to compare.");
      return;
    }
    setRunning(true);
    setError(null);
    try {
      const created = await api.createComparison({
        title: title.trim() || "Multi-Paper Comparison",
        library_id: selectedLibraryId || undefined,
        document_ids: selectedDocIds,
        run_immediately: true,
      });
      setComparisons((prev) => [created, ...prev]);
      setActive(created);
      setTitle("");
      setSelectedDocIds([]);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Comparison workflow failed."
      );
    } finally {
      setRunning(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteComparison(id);
      const next = comparisons.filter((c) => c.id !== id);
      setComparisons(next);
      if (active?.id === id) setActive(next[0] ?? null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Multi-Paper Comparison
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Compare 2–5 processed papers systematically across 13 standardized
          research dimensions with page-level provenance.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FileSpreadsheet className="h-4 w-4 text-indigo-600" />
            New Structured Comparison
          </CardTitle>
          <CardDescription>
            Select a library and choose 2 to 5 completed papers.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <Input
                placeholder="Comparison title (e.g., RAG Retrievers 2024)"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />
              <select
                aria-label="Select research library"
                className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm"
                value={selectedLibraryId}
                onChange={(e) => {
                  setSelectedLibraryId(e.target.value);
                  setSelectedDocIds([]);
                }}
              >
                {libraries.map((lib) => (
                  <option key={lib.id} value={lib.id}>
                    {lib.name}
                  </option>
                ))}
              </select>
            </div>

            {docs.length === 0 ? (
              <p className="text-xs text-slate-500">
                No papers found in this library.
              </p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {docs.map((d) => {
                  const ready = d.latest_version_status === "completed";
                  const checked = selectedDocIds.includes(d.id);
                  return (
                    <label
                      key={d.id}
                      className={`flex items-center justify-between gap-2 rounded border p-2.5 text-sm ${
                        ready
                          ? "border-slate-200 bg-white cursor-pointer"
                          : "border-slate-100 bg-slate-50 opacity-60 cursor-not-allowed"
                      }`}
                    >
                      <span className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          disabled={!ready}
                          checked={checked}
                          onChange={() => toggleDoc(d.id)}
                        />
                        <span className="truncate font-medium text-slate-800">
                          {d.title}
                        </span>
                      </span>
                      <Badge variant={ready ? "emerald" : "amber"}>
                        {d.latest_version_status || "unknown"}
                      </Badge>
                    </label>
                  );
                })}
              </div>
            )}

            <div className="flex items-center justify-between">
              <span className="text-xs text-slate-500">
                {selectedDocIds.length} selected (min 2, max 5)
              </span>
              <Button
                type="submit"
                disabled={running || selectedDocIds.length < 2}
              >
                {running ? "Running LangGraph Comparison..." : "Run Comparison"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {!loading && comparisons.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {comparisons.map((c) => (
            <div
              key={c.id}
              className={`inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs font-medium ${
                active?.id === c.id
                  ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                  : "border-slate-200 bg-white text-slate-700"
              }`}
            >
              <button
                type="button"
                className="cursor-pointer"
                onClick={() => setActive(c)}
              >
                {c.title}
              </button>
              <button
                type="button"
                aria-label={`Delete ${c.title}`}
                className="text-slate-400 hover:text-rose-600 cursor-pointer"
                onClick={() => handleDelete(c.id)}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {active && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-2">
                <CardTitle>{active.title}</CardTitle>
                <Badge variant={active.status === "completed" ? "emerald" : "amber"}>
                  {active.status}
                </Badge>
              </div>
              <CardDescription>
                Structured 13-dimension comparison matrix with verified source
                links.
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50">
                    <th className="p-3 font-semibold text-slate-700 min-w-[180px]">
                      Dimension
                    </th>
                    {active.sources.map((src) => (
                      <th
                        key={src.document_version_id}
                        className="p-3 font-semibold text-slate-900 min-w-[240px]"
                      >
                        {src.document_title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {active.dimensions.map((dim) => {
                    const row = active.matrix_data[dim.key] || {};
                    return (
                      <tr key={dim.key} className="align-top">
                        <td className="p-3 font-medium text-slate-800 bg-slate-50/40">
                          {dim.label}
                        </td>
                        {active.sources.map((src) => {
                          const cell = row[src.document_version_id];
                          if (!cell) {
                            return (
                              <td key={src.document_version_id} className="p-3">
                                <Badge>Not reported</Badge>
                              </td>
                            );
                          }
                          return (
                            <td
                              key={src.document_version_id}
                              className="p-3 space-y-2"
                            >
                              <Badge variant={statusVariant(cell.status)}>
                                {cell.status}
                              </Badge>
                              <p className="text-slate-700 leading-relaxed">
                                {cell.summary}
                              </p>
                              {cell.evidence?.length > 0 && (
                                <div className="flex flex-wrap gap-1">
                                  {cell.evidence.map((ev, idx) => (
                                    <Link
                                      key={idx}
                                      to={`/documents/${ev.document_id}?page=${ev.page_number}`}
                                      className="inline-flex items-center rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 hover:bg-indigo-100"
                                      title={ev.quote}
                                    >
                                      p. {ev.page_number}
                                    </Link>
                                  ))}
                                </div>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </CardContent>
          </Card>

          {active.synthesis_data && (
            <Card>
              <CardHeader>
                <CardTitle>Cross-Paper Synthesis</CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                {[
                  ["Shared Objectives", active.synthesis_data.shared_objectives],
                  [
                    "Common Methodologies",
                    active.synthesis_data.common_methodologies,
                  ],
                  [
                    "Methodological Differences",
                    active.synthesis_data.methodological_differences,
                  ],
                  [
                    "Dataset & Setup Differences",
                    active.synthesis_data.dataset_and_setup_differences,
                  ],
                  [
                    "Findings Comparison",
                    active.synthesis_data.findings_comparison,
                  ],
                  [
                    "Reported Limitations",
                    active.synthesis_data.reported_limitations,
                  ],
                  ["Inconsistencies", active.synthesis_data.inconsistencies],
                  [
                    "Further Investigation",
                    active.synthesis_data.further_investigation,
                  ],
                ].map(([label, items]) => (
                  <div
                    key={String(label)}
                    className="rounded border border-slate-200 p-3 space-y-1.5"
                  >
                    <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                      {String(label)}
                    </p>
                    {Array.isArray(items) && items.length > 0 ? (
                      <ul className="list-disc pl-4 space-y-1 text-xs text-slate-700">
                        {items.map((it, i) => (
                          <li key={i}>{it}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-slate-400">
                        None reported across supplied passages.
                      </p>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
