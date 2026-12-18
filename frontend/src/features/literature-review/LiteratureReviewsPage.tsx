import { useEffect, useState, type FormEvent } from "react";
import { Download, ScrollText, ShieldCheck, Sparkles, Trash2 } from "lucide-react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  downloadAuthenticatedExport,
  type DocumentSummary,
  type Library,
  type LiteratureReviewRecord,
  type OutlineItem,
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

export function LiteratureReviewsPage() {
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [selectedLibraryId, setSelectedLibraryId] = useState("");
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  const [title, setTitle] = useState("");
  const [topic, setTopic] = useState("");
  const [researchQuestion, setResearchQuestion] = useState("");
  const [scopeNotes, setScopeNotes] = useState("");
  const [targetLength, setTargetLength] = useState<
    "short" | "medium" | "comprehensive"
  >("medium");

  const [reviews, setReviews] = useState<LiteratureReviewRecord[]>([]);
  const [active, setActive] = useState<LiteratureReviewRecord | null>(null);
  const [outlineDraft, setOutlineDraft] = useState<OutlineItem[]>([]);
  const [sectionDrafts, setSectionDrafts] = useState<Record<string, string>>(
    {}
  );

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listLibraries(), api.listLiteratureReviews()])
      .then(([libs, revs]) => {
        setLibraries(libs);
        setReviews(revs);
        if (libs.length > 0) setSelectedLibraryId(libs[0].id);
        if (revs.length > 0) syncActive(revs[0]);
      })
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load reviews.")
      );
  }, []);

  useEffect(() => {
    if (!selectedLibraryId) return;
    api
      .listLibraryDocuments(selectedLibraryId, 100, 0)
      .then((res) => setDocs(res.items))
      .catch(() => setDocs([]));
  }, [selectedLibraryId]);

  function syncActive(rev: LiteratureReviewRecord) {
    setActive(rev);
    setOutlineDraft(rev.outline_json || []);
    const map: Record<string, string> = {};
    for (const s of rev.sections) {
      map[s.id] = s.content;
    }
    setSectionDrafts(map);
    setReviews((prev) =>
      prev.some((r) => r.id === rev.id)
        ? prev.map((r) => (r.id === rev.id ? rev : r))
        : [rev, ...prev]
    );
  }

  const toggleDoc = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId)
        ? prev.filter((id) => id !== docId)
        : prev.length < 8
          ? [...prev, docId]
          : prev
    );
  };

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (selectedDocIds.length < 2) {
      setError("Select at least 2 processed papers.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await api.createLiteratureReview({
        title: title.trim(),
        library_id: selectedLibraryId || undefined,
        document_ids: selectedDocIds,
        topic: topic.trim(),
        research_question: researchQuestion.trim(),
        scope_notes: scopeNotes.trim() || undefined,
        target_length: targetLength,
      });
      syncActive(created);
      setTitle("");
      setTopic("");
      setResearchQuestion("");
      setScopeNotes("");
      setSelectedDocIds([]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create review.");
    } finally {
      setBusy(false);
    }
  };

  const runAction = async (fn: () => Promise<LiteratureReviewRecord>) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await fn();
      syncActive(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Operation failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteLiteratureReview(id);
      const next = reviews.filter((r) => r.id !== id);
      setReviews(next);
      if (active?.id === id) {
        if (next[0]) syncActive(next[0]);
        else setActive(null);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Literature Review Studio
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Staged, evidence-backed synthesis: Source Selection → Outline →
          Section Drafting → Grounding Audit → Markdown/DOCX Export.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ScrollText className="h-4 w-4 text-indigo-600" />
            Stage 1 — Source Selection & Research Focus
          </CardTitle>
          <CardDescription>
            Select 2–8 completed papers and define your review focus.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <Input
                placeholder="Review title"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
              <select
                aria-label="Library"
                className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm"
                value={selectedLibraryId}
                onChange={(e) => {
                  setSelectedLibraryId(e.target.value);
                  setSelectedDocIds([]);
                }}
              >
                {libraries.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.name}
                  </option>
                ))}
              </select>
              <Input
                placeholder="Topic (e.g., Hybrid Retrieval in Scientific QA)"
                required
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
              />
              <select
                aria-label="Target length"
                className="h-9 rounded-md border border-slate-300 bg-white px-3 text-sm"
                value={targetLength}
                onChange={(e) =>
                  setTargetLength(
                    e.target.value as "short" | "medium" | "comprehensive"
                  )
                }
              >
                <option value="short">Short</option>
                <option value="medium">Medium</option>
                <option value="comprehensive">Comprehensive</option>
              </select>
            </div>
            <Input
              placeholder="Central research question"
              required
              value={researchQuestion}
              onChange={(e) => setResearchQuestion(e.target.value)}
            />
            <Input
              placeholder="Optional scope or emphasis notes"
              value={scopeNotes}
              onChange={(e) => setScopeNotes(e.target.value)}
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {docs.map((d) => {
                const ready = d.latest_version_status === "completed";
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
                        checked={selectedDocIds.includes(d.id)}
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

            <div className="flex justify-end">
              <Button
                type="submit"
                disabled={busy || selectedDocIds.length < 2}
              >
                {busy ? "Collecting Evidence..." : "Create & Collect Evidence"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {reviews.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {reviews.map((r) => (
            <div
              key={r.id}
              className={`inline-flex items-center gap-2 rounded-md border px-3 py-1.5 text-xs font-medium ${
                active?.id === r.id
                  ? "border-indigo-500 bg-indigo-50 text-indigo-700"
                  : "border-slate-200 bg-white text-slate-700"
              }`}
            >
              <button
                type="button"
                className="cursor-pointer"
                onClick={() => syncActive(r)}
              >
                {r.title}
              </button>
              <button
                type="button"
                aria-label={`Delete ${r.title}`}
                className="text-slate-400 hover:text-rose-600 cursor-pointer"
                onClick={() => handleDelete(r.id)}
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
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>{active.title}</CardTitle>
                  <CardDescription>
                    {active.evidence_count} evidence passages collected across{" "}
                    {active.sources.length} selected papers.
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="indigo">Stage: {active.status}</Badge>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() =>
                      runAction(() => api.generateReviewOutline(active.id))
                    }
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Generate Outline
                  </Button>
                </div>
              </div>
            </CardHeader>

            {outlineDraft.length > 0 && (
              <CardContent className="space-y-3 border-t border-slate-200 pt-4">
                <div className="flex items-center justify-between">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                    Stage 3 — Editable Outline
                  </p>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() =>
                      runAction(() =>
                        api.updateReviewOutline(active.id, outlineDraft)
                      )
                    }
                  >
                    Save Outline
                  </Button>
                </div>
                <div className="space-y-2">
                  {outlineDraft.map((item, idx) => (
                    <div
                      key={idx}
                      className="grid grid-cols-1 md:grid-cols-2 gap-2"
                    >
                      <Input
                        value={item.heading}
                        onChange={(e) => {
                          const next = [...outlineDraft];
                          next[idx] = { ...next[idx], heading: e.target.value };
                          setOutlineDraft(next);
                        }}
                      />
                      <Input
                        value={item.description}
                        placeholder="Section focus"
                        onChange={(e) => {
                          const next = [...outlineDraft];
                          next[idx] = {
                            ...next[idx],
                            description: e.target.value,
                          };
                          setOutlineDraft(next);
                        }}
                      />
                    </div>
                  ))}
                </div>
              </CardContent>
            )}
          </Card>

          {active.sections.length > 0 && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>Stage 4 — Section Drafting & Editor</CardTitle>
                  <CardDescription>
                    Draft or regenerate individual sections and inspect source
                    citations.
                  </CardDescription>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  onClick={() =>
                    runAction(() => api.auditLiteratureReview(active.id))
                  }
                >
                  <ShieldCheck className="h-4 w-4 text-emerald-600" />
                  Run Grounding Audit
                </Button>
              </CardHeader>
              <CardContent className="space-y-6">
                {active.sections.map((sec, idx) => (
                  <div
                    key={sec.id}
                    className="rounded-md border border-slate-200 p-4 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h4 className="font-semibold text-slate-900">
                        {sec.heading}
                      </h4>
                      <div className="flex items-center gap-2">
                        {sec.is_user_edited && <Badge>Edited</Badge>}
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy}
                          onClick={() =>
                            runAction(() =>
                              api.draftReviewSection(active.id, idx)
                            )
                          }
                        >
                          {sec.content ? "Regenerate" : "Draft Section"}
                        </Button>
                        <Button
                          size="sm"
                          disabled={busy || !(sectionDrafts[sec.id] || "").trim()}
                          onClick={() =>
                            runAction(() =>
                              api.updateReviewSection(active.id, sec.id, {
                                content: sectionDrafts[sec.id] || "",
                              })
                            )
                          }
                        >
                          Save Edit
                        </Button>
                      </div>
                    </div>

                    <textarea
                      rows={5}
                      className="w-full rounded-md border border-slate-300 p-2.5 text-sm text-slate-800 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      value={sectionDrafts[sec.id] ?? ""}
                      placeholder="Click 'Draft Section' to generate an evidence-grounded draft..."
                      onChange={(e) =>
                        setSectionDrafts((prev) => ({
                          ...prev,
                          [sec.id]: e.target.value,
                        }))
                      }
                    />

                    {sec.citations_json.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {sec.citations_json.map((cit, cIdx) => (
                          <Link
                            key={cIdx}
                            to={`/documents/${cit.document_id}?page=${cit.page_number}`}
                            className="inline-flex items-center rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                            title={cit.quote}
                          >
                            {cit.document_title}, p. {cit.page_number}
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {active.grounding_audit_json &&
            active.grounding_audit_json.total_sections_audited != null && (
              <Card>
                <CardHeader>
                  <div className="flex items-center justify-between">
                    <CardTitle>Stage 5 — Grounding Audit Report</CardTitle>
                    <Badge
                      variant={
                        active.grounding_audit_json.passed ? "emerald" : "rose"
                      }
                    >
                      {active.grounding_audit_json.passed
                        ? "Audit Passed"
                        : "Findings Require Review"}
                    </Badge>
                  </div>
                  <CardDescription>
                    {active.grounding_audit_json.limitation_note}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <div className="flex flex-wrap gap-3 text-xs text-slate-700">
                    <span>
                      Sections audited:{" "}
                      <strong>
                        {active.grounding_audit_json.total_sections_audited}
                      </strong>
                    </span>
                    <span>
                      Valid references:{" "}
                      <strong>
                        {active.grounding_audit_json.valid_reference_count} /{" "}
                        {active.grounding_audit_json.total_citations_checked}
                      </strong>
                    </span>
                    <span>
                      Quotes verified:{" "}
                      <strong>
                        {active.grounding_audit_json.quote_verified_count}
                      </strong>
                    </span>
                  </div>
                  {(active.grounding_audit_json.findings || []).map((f, i) => (
                    <Alert
                      key={i}
                      variant={f.severity === "error" ? "error" : "info"}
                    >
                      <strong>[{f.section_heading}]</strong> {f.message}
                    </Alert>
                  ))}
                </CardContent>
              </Card>
            )}

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle>Stage 6 — Export Saved Review</CardTitle>
                <CardDescription>
                  Exports are generated strictly from saved sections and
                  selected sources.
                </CardDescription>
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    downloadAuthenticatedExport(
                      `/literature-reviews/${active.id}/export/markdown`,
                      `${active.title}.md`
                    )
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  Export Markdown
                </Button>
                <Button
                  size="sm"
                  onClick={() =>
                    downloadAuthenticatedExport(
                      `/literature-reviews/${active.id}/export/docx`,
                      `${active.title}.docx`
                    )
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  Export DOCX
                </Button>
              </div>
            </CardHeader>
          </Card>
        </div>
      )}
    </div>
  );
}
