import { useState, type FormEvent } from "react";
import { BookOpenCheck, Search, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  type QAAnswerResponse,
  type VerifiedCitation,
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

interface ResearchQAPanelProps {
  libraryId: string;
  documentIds?: string[];
  onCitationClick?: (citation: VerifiedCitation) => void;
}

export function ResearchQAPanel({
  libraryId,
  documentIds,
  onCitationClick,
}: ResearchQAPanelProps) {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [answer, setAnswer] = useState<QAAnswerResponse | null>(null);
  const [showPassages, setShowPassages] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (question.trim().length < 3) return;
    setAsking(true);
    setError(null);
    try {
      const res = await api.askQuestion({
        library_id: libraryId,
        question: question.trim(),
        document_ids: documentIds,
      });
      setAnswer(res);
      setShowPassages(false);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to complete evidence-grounded Q&A."
      );
    } finally {
      setAsking(false);
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-base">
          <BookOpenCheck className="h-4 w-4 text-indigo-600" />
          Evidence-Grounded Research Q&A
        </CardTitle>
        <CardDescription>
          Answers are strictly grounded in retrieved passages with verifiable
          page-level citations.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={handleSubmit} className="flex gap-2">
          <Input
            placeholder="Ask a specific research question (e.g., What dataset and metrics were used?)"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            minLength={3}
            required
          />
          <Button type="submit" disabled={asking}>
            <Search className="h-4 w-4" />
            {asking ? "Analyzing..." : "Ask"}
          </Button>
        </form>

        {error && <Alert variant="error">{error}</Alert>}

        {answer && (
          <div className="space-y-4 pt-2 border-t border-slate-200">
            {answer.insufficient_evidence ? (
              <Alert variant="info">
                <strong>Insufficient Evidence:</strong> {answer.answer_summary}
              </Alert>
            ) : (
              <>
                <div className="space-y-1">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Summary
                  </p>
                  <p className="text-sm text-slate-800 leading-relaxed">
                    {answer.answer_summary}
                  </p>
                </div>

                {answer.source_supported_facts.length > 0 && (
                  <div className="space-y-2.5">
                    <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
                      Source-Supported Findings
                    </p>
                    <ul className="space-y-2.5">
                      {answer.source_supported_facts.map((fact, idx) => (
                        <li
                          key={idx}
                          className="rounded-md border border-slate-200 bg-slate-50 p-3 space-y-2"
                        >
                          <p className="text-sm text-slate-800">
                            {fact.statement}
                          </p>
                          <div className="flex flex-wrap gap-1.5">
                            {fact.citations.map((cit, cIdx) =>
                              onCitationClick ? (
                                <button
                                  key={`${cit.chunk_id}-${cIdx}`}
                                  type="button"
                                  onClick={() => onCitationClick(cit)}
                                  className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 cursor-pointer"
                                  title={cit.quote}
                                >
                                  {cit.document_title}, p. {cit.page_number}
                                </button>
                              ) : (
                                <Link
                                  key={`${cit.chunk_id}-${cIdx}`}
                                  to={`/documents/${cit.document_id}?page=${cit.page_number}`}
                                  className="inline-flex items-center gap-1 rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                                  title={cit.quote}
                                >
                                  {cit.document_title}, p. {cit.page_number}
                                </Link>
                              )
                            )}
                          </div>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {answer.interpretation && (
                  <div className="rounded-md border border-indigo-100 bg-indigo-50/50 p-3 space-y-1">
                    <p className="text-xs font-semibold uppercase tracking-wide text-indigo-700 flex items-center gap-1">
                      <Sparkles className="h-3.5 w-3.5" />
                      AI Interpretation
                    </p>
                    <p className="text-sm text-slate-700 leading-relaxed">
                      {answer.interpretation}
                    </p>
                  </div>
                )}
              </>
            )}

            {answer.supporting_evidence.length > 0 && (
              <div>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setShowPassages((v) => !v)}
                >
                  {showPassages
                    ? "Hide Supporting Passages"
                    : `Inspect Supporting Passages (${answer.supporting_evidence.length})`}
                </Button>

                {showPassages && (
                  <div className="mt-3 space-y-2 max-h-72 overflow-y-auto pr-1">
                    {answer.supporting_evidence.map((ev) => (
                      <div
                        key={ev.chunk_id}
                        className="rounded border border-slate-200 bg-white p-2.5 space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-800 truncate">
                            {ev.document_title}
                          </span>
                          <Badge variant="indigo">
                            {ev.section_name} · p. {ev.page_start}
                            {ev.page_end !== ev.page_start
                              ? `–${ev.page_end}`
                              : ""}
                          </Badge>
                        </div>
                        <p className="text-xs text-slate-600 leading-relaxed">
                          {ev.content}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
