import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { WorkspaceProvider } from './context/WorkspaceContext';
import { Layout } from './components/Layout';
import { AuthPage } from './pages/AuthPage';
import { DashboardPage } from './pages/DashboardPage';
import { KnowledgePage } from './pages/KnowledgePage';
import { KnowledgeDetailPage } from './pages/KnowledgeDetailPage';
import { DecisionsPage } from './pages/DecisionsPage';
import { DecisionDetailPage } from './pages/DecisionDetailPage';
import { AIAssistantPage } from './pages/AIAssistantPage';
import { ReviewsPage } from './pages/ReviewsPage';
import { WorkspacesPage } from './pages/WorkspacesPage';
import { TasksPage } from './pages/TasksPage';
import { TaskDetailPage } from './pages/TaskDetailPage';
import { ProjectsPage } from './pages/ProjectsPage';
import { ProjectDetailPage } from './pages/ProjectDetailPage';
import { ContradictionsPage } from './pages/ContradictionsPage';
import { KnowledgeGapsPage } from './pages/KnowledgeGapsPage';
import { GraphPage } from './pages/GraphPage';
import { SearchPage } from './pages/SearchPage';
import { LoadingSpinner } from './components/Loading';

function ProtectedRoute({ children }) {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <LoadingSpinner text="Checking authentication session..." />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <WorkspaceProvider>
          <Routes>
            <Route path="/login" element={<AuthPage />} />

            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <Layout />
                </ProtectedRoute>
              }
            >
              <Route index element={<DashboardPage />} />
              <Route path="knowledge" element={<KnowledgePage />} />
              <Route path="knowledge/:id" element={<KnowledgeDetailPage />} />
              <Route path="decisions" element={<DecisionsPage />} />
              <Route path="decisions/:id" element={<DecisionDetailPage />} />
              <Route path="ai" element={<AIAssistantPage />} />
              <Route path="reviews" element={<ReviewsPage />} />
              <Route path="tasks" element={<TasksPage />} />
              <Route path="tasks/:id" element={<TaskDetailPage />} />
              <Route path="projects" element={<ProjectsPage />} />
              <Route path="projects/:id" element={<ProjectDetailPage />} />
              <Route path="contradictions" element={<ContradictionsPage />} />
              <Route path="gaps" element={<KnowledgeGapsPage />} />
              <Route path="graph" element={<GraphPage />} />
              <Route path="search" element={<SearchPage />} />
              <Route path="workspaces" element={<WorkspacesPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </WorkspaceProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
