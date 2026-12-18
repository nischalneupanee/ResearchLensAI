import {
  BookOpen,
  FileSpreadsheet,
  LayoutDashboard,
  Library as LibraryIcon,
  LogOut,
  ScrollText,
} from "lucide-react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/AuthContext";
import { cn } from "@/lib/utils";

export function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const navLinkClass = ({ isActive }: { isActive: boolean }) =>
    cn(
      "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
      isActive
        ? "bg-indigo-50 text-indigo-700"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    );

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-slate-50">
      <aside className="w-full md:w-64 border-b md:border-b-0 md:border-r border-slate-200 bg-white flex flex-col">
        <div className="h-14 px-5 flex items-center gap-2.5 border-b border-slate-200">
          <div className="h-8 w-8 rounded-md bg-indigo-600 text-white flex items-center justify-center">
            <BookOpen className="h-4 w-4" />
          </div>
          <Link to="/" className="font-semibold text-slate-900 tracking-tight">
            ResearchLens AI
          </Link>
        </div>

        <nav className="flex-1 p-3 space-y-1" aria-label="Primary Navigation">
          <NavLink to="/" end className={navLinkClass}>
            <LayoutDashboard className="h-4 w-4" />
            Dashboard
          </NavLink>
          <NavLink to="/libraries" className={navLinkClass}>
            <LibraryIcon className="h-4 w-4" />
            Research Libraries
          </NavLink>
          <NavLink to="/comparisons" className={navLinkClass}>
            <FileSpreadsheet className="h-4 w-4" />
            Paper Comparison
          </NavLink>
          <NavLink to="/literature-reviews" className={navLinkClass}>
            <ScrollText className="h-4 w-4" />
            Literature Review Studio
          </NavLink>
        </nav>

        <div className="p-4 border-t border-slate-200 space-y-3">
          <div className="text-xs">
            <p className="font-medium text-slate-900 truncate">
              {user?.full_name || "Researcher"}
            </p>
            <p className="text-slate-500 truncate">{user?.email}</p>
          </div>
          <Button
            variant="outline"
            size="sm"
            className="w-full justify-start"
            onClick={handleLogout}
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </Button>
        </div>
      </aside>

      <main className="flex-1 min-w-0">
        <div className="max-w-6xl mx-auto px-4 sm:px-8 py-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
