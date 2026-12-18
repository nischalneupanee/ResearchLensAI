import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { ComparisonsPage } from "@/features/comparison/ComparisonsPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { DocumentDetailPage } from "@/features/documents/DocumentDetailPage";
import { LibrariesPage } from "@/features/libraries/LibrariesPage";
import { LibraryDetailPage } from "@/features/libraries/LibraryDetailPage";
import { LiteratureReviewsPage } from "@/features/literature-review/LiteratureReviewsPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/libraries" element={<LibrariesPage />} />
          <Route path="/libraries/:libraryId" element={<LibraryDetailPage />} />
          <Route path="/documents/:documentId" element={<DocumentDetailPage />} />
          <Route path="/comparisons" element={<ComparisonsPage />} />
          <Route path="/literature-reviews" element={<LiteratureReviewsPage />} />
        </Route>
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
