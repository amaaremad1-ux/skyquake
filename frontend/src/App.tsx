import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './context/AuthContext'
import { AppShell } from './components/AppShell'
import { Loading } from './components/ui'
import { DashboardPage } from './pages/DashboardPage'
import { EarthPage } from './pages/EarthPage'
import { MeteorCenterPage } from './pages/MeteorCenterPage'
import { MapPage } from './pages/MapPage'
import { EventsPage } from './pages/EventsPage'
import { EventDetailPage } from './pages/EventDetailPage'
import { SignalPage } from './pages/SignalPage'
import { SensorsPage } from './pages/SensorsPage'
import { FusionPage } from './pages/FusionPage'
import { LabsPage } from './pages/LabsPage'
import { LabDetailPage } from './pages/LabDetailPage'
import { PipelinesPage } from './pages/PipelinesPage'
import { BenchmarksPage } from './pages/BenchmarksPage'
import { BenchmarkDetailPage } from './pages/BenchmarkDetailPage'
import { MonitoringPage } from './pages/MonitoringPage'
import { CompetitorsPage } from './pages/CompetitorsPage'
import { DatasetsPage } from './pages/DatasetsPage'
import { ConnectorsPage } from './pages/ConnectorsPage'
import { ResearchPage } from './pages/ResearchPage'
import { ReportsPage } from './pages/ReportsPage'
import { SystemPage } from './pages/SystemPage'

function ProtectedLayout() {
  const { loading } = useAuth()
  if (loading) {
    return (
      <div className="auth-loading">
        <Loading label="Starting local session…" />
      </div>
    )
  }
  // Authentication is bypassed: the backend resolves every session to the
  // local administrator, so the shell is always available without a login.
  return (
    <AppShell>
      <Outlet />
    </AppShell>
  )
}

function NotFound() {
  return (
    <div className="empty-state" style={{ padding: 60 }}>
      <h3>Page not found</h3>
      <p>The requested route does not exist in SKYQUAKE X.</p>
      <a className="btn btn-secondary btn-md" href="/">Return to dashboard</a>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route element={<ProtectedLayout />}>
            <Route path="/" element={<DashboardPage />} />
            <Route path="/earth" element={<EarthPage />} />
            <Route path="/simulation" element={<MeteorCenterPage />} />
            <Route path="/map" element={<MapPage />} />
            <Route path="/events" element={<EventsPage />} />
            <Route path="/events/:id" element={<EventDetailPage />} />
            <Route path="/signals" element={<SignalPage />} />
            <Route path="/sensors" element={<SensorsPage />} />
            <Route path="/fusion" element={<FusionPage />} />
            <Route path="/labs" element={<LabsPage />} />
            <Route path="/labs/:labKey" element={<LabDetailPage />} />
            <Route path="/pipelines" element={<PipelinesPage />} />
            <Route path="/benchmark" element={<BenchmarksPage />} />
            <Route path="/benchmark/:id" element={<BenchmarkDetailPage />} />
            <Route path="/monitoring" element={<MonitoringPage />} />
            <Route path="/competitors" element={<CompetitorsPage />} />
            <Route path="/datasets" element={<DatasetsPage />} />
            <Route path="/connectors" element={<ConnectorsPage />} />
            <Route path="/research" element={<ResearchPage />} />
            <Route path="/reports" element={<ReportsPage />} />
            <Route path="/system" element={<SystemPage />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
