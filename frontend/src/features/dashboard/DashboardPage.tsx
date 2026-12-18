import { useEffect, useState } from "react";
import { ArrowRight, FolderOpen, Library as LibraryIcon } from "lucide-react";
import { Link } from "react-router-dom";
import { api, ApiError, type Library } from "@/api/client";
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
import { useAuth } from "@/features/auth/AuthContext";

export function DashboardPage() {
  const { user } = useAuth();
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listLibraries()
      .then(setLibraries)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load libraries.")
      )
      .finally(() => setLoading(false));
  }, []);

  const totalDocuments = libraries.reduce(
    (sum, lib) => sum + lib.document_count,
    0
  );

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Welcome back{user?.full_name ? `, ${user.full_name}` : ""}
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Organize research papers into topic-focused libraries.
          </p>
        </div>
        <Link to="/libraries">
          <Button>
            <LibraryIcon className="h-4 w-4" />
            Manage Libraries
          </Button>
        </Link>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <Card>
          <CardHeader>
            <CardDescription>Research Libraries</CardDescription>
            <CardTitle className="text-3xl font-semibold">
              {loading ? "—" : libraries.length}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader>
            <CardDescription>Indexed Papers</CardDescription>
            <CardTitle className="text-3xl font-semibold">
              {loading ? "—" : totalDocuments}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <div>
            <CardTitle>Recent Libraries</CardTitle>
            <CardDescription>
              Your most recently created research collections.
            </CardDescription>
          </div>
          <Badge variant="indigo">M1 Foundation</Badge>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="text-sm text-slate-500 py-6">Loading libraries...</p>
          ) : libraries.length === 0 ? (
            <div className="text-center py-10 space-y-3">
              <FolderOpen className="h-8 w-8 text-slate-400 mx-auto" />
              <div className="space-y-1">
                <p className="text-sm font-medium text-slate-900">
                  No research libraries yet
                </p>
                <p className="text-sm text-slate-500">
                  Create your first library to organize papers by topic or review.
                </p>
              </div>
              <Link to="/libraries" className="inline-block">
                <Button variant="outline" size="sm">
                  Create a library
                </Button>
              </Link>
            </div>
          ) : (
            <ul className="divide-y divide-slate-200">
              {libraries.slice(0, 5).map((lib) => (
                <li
                  key={lib.id}
                  className="py-3.5 flex items-center justify-between gap-4"
                >
                  <div className="min-w-0">
                    <Link
                      to={`/libraries/${lib.id}`}
                      className="text-sm font-medium text-slate-900 hover:text-indigo-600"
                    >
                      {lib.name}
                    </Link>
                    {lib.description && (
                      <p className="text-xs text-slate-500 truncate mt-0.5">
                        {lib.description}
                      </p>
                    )}
                  </div>
                  <div className="flex items-center gap-3 shrink-0">
                    <Badge>{lib.document_count} papers</Badge>
                    <Link
                      to={`/libraries/${lib.id}`}
                      className="text-slate-400 hover:text-indigo-600"
                      aria-label={`Open ${lib.name}`}
                    >
                      <ArrowRight className="h-4 w-4" />
                    </Link>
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
