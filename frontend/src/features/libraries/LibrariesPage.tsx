import { useEffect, useState, type FormEvent } from "react";
import { FolderPlus, Library as LibraryIcon, Trash2 } from "lucide-react";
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
import { Input } from "@/components/ui/input";

export function LibrariesPage() {
  const [libraries, setLibraries] = useState<Library[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  const loadLibraries = async () => {
    setLoading(true);
    setError(null);
    try {
      setLibraries(await api.listLibraries());
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Failed to load libraries."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadLibraries();
  }, []);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setError(null);
    setCreating(true);
    try {
      const created = await api.createLibrary({
        name: name.trim(),
        description: description.trim() || undefined,
      });
      setLibraries((prev) => [created, ...prev]);
      setName("");
      setDescription("");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not create library."
      );
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: string, libName: string) => {
    setError(null);
    try {
      await api.deleteLibrary(id);
      setLibraries((prev) => prev.filter((l) => l.id !== id));
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : `Failed to delete "${libName}".`
      );
    }
  };

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Research Libraries
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Create and organize private collections for your academic papers.
        </p>
      </div>

      {error && <Alert variant="error">{error}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FolderPlus className="h-4 w-4 text-indigo-600" />
            New Research Library
          </CardTitle>
          <CardDescription>
            Group papers by research question, literature review, or project.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={handleCreate}
            className="grid grid-cols-1 md:grid-cols-3 gap-3"
          >
            <Input
              placeholder="Library name (e.g., RAG Evaluation)"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Input
              placeholder="Optional description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <Button type="submit" disabled={creating}>
              {creating ? "Creating..." : "Create Library"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {loading ? (
        <p className="text-sm text-slate-500">Loading libraries...</p>
      ) : libraries.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center space-y-2">
            <LibraryIcon className="h-8 w-8 text-slate-400 mx-auto" />
            <p className="text-sm font-medium text-slate-900">
              No libraries created yet
            </p>
            <p className="text-sm text-slate-500">
              Use the form above to create your first research library.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {libraries.map((lib) => (
            <Card key={lib.id} className="flex flex-col justify-between">
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <Link
                    to={`/libraries/${lib.id}`}
                    className="text-base font-semibold text-slate-900 hover:text-indigo-600"
                  >
                    {lib.name}
                  </Link>
                  <Badge>{lib.document_count} papers</Badge>
                </div>
                <CardDescription>
                  {lib.description || "No description provided."}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex items-center justify-between pt-0">
                <Link to={`/libraries/${lib.id}`}>
                  <Button variant="outline" size="sm">
                    Open Library
                  </Button>
                </Link>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Delete ${lib.name}`}
                  onClick={() => handleDelete(lib.id, lib.name)}
                >
                  <Trash2 className="h-4 w-4 text-slate-500 hover:text-rose-600" />
                </Button>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
