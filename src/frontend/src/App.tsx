import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import AppLayout from "@/components/layout/AppLayout";

const DashboardPage = lazy(() => import("@/pages/DashboardPage"));
const RoleSelectPage = lazy(() => import("@/pages/RoleSelectPage"));
const AnalysisCreatePage = lazy(() => import("@/pages/AnalysisCreatePage"));
const AnalysisRunPage = lazy(() => import("@/pages/AnalysisRunPage"));
const AnalysisResultPage = lazy(() => import("@/pages/AnalysisResultPageClean"));
const ComparisonPage = lazy(() => import("@/pages/ComparisonPage"));
const SimulationPage = lazy(() => import("@/pages/SimulationPageClean"));
const HistoryPage = lazy(() => import("@/pages/HistoryPage"));
const SettingsPage = lazy(() => import("@/pages/SettingsPage"));
const UploadPage = lazy(() => import("@/pages/UploadWorkbenchPageClean"));
const ReportPage = lazy(() => import("@/pages/ReportPage"));

export default function App() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-950 text-sm text-slate-200">
          页面加载中...
        </div>
      }
    >
      <Routes>
        <Route element={<AppLayout />} path="/">
          <Route element={<Navigate replace to="/dashboard" />} index />
          <Route element={<DashboardPage />} path="dashboard" />
          <Route element={<RoleSelectPage />} path="role-select" />
          <Route element={<Navigate replace to="/role-select" />} path="roles" />
          <Route element={<AnalysisCreatePage />} path="analysis" />
          <Route element={<AnalysisCreatePage />} path="analysis/question" />
          <Route element={<AnalysisCreatePage />} path="analysis/options" />
          <Route element={<AnalysisRunPage />} path="analysis/run" />
          <Route element={<AnalysisResultPage />} path="analysis/result" />
          <Route element={<AnalysisCreatePage />} path="analysis/:code" />
          <Route element={<ComparisonPage />} path="comparison" />
          <Route element={<SimulationPage />} path="simulation" />
          <Route element={<HistoryPage />} path="history" />
          <Route element={<SettingsPage />} path="settings" />
          <Route element={<UploadPage />} path="upload" />
          <Route element={<ReportPage />} path="report" />
          <Route element={<Navigate replace to="/dashboard" />} path="*" />
        </Route>
      </Routes>
    </Suspense>
  );
}
