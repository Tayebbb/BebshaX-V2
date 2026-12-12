import type { ReactNode } from 'react'
import { createBrowserRouter, createRoutesFromElements, Navigate, Outlet, Route, RouterProvider } from 'react-router-dom'
import { AppProviders } from './context'
import { AboutPage, LandingPage } from './pages'
import { useI18n } from './hooks'
import { AppShell } from './components/shell'
import { ApiInspector, IntegrationStatus, RequestFailure, RequireSession } from './components/integration'
import { SessionProvider } from './session/provider'
import type { AppRuntime } from './session/runtime'
import { RunPage } from './run-pages'
import { apiError } from './api/errors'
import { ComponentGallery } from './pages/component-gallery'
import { ToastProvider } from './components/core'
import { useSession } from './session/context'
import { StudiesPage } from './pages/studies'
import { StudyFormPage } from './pages/study-form'
import './pages/study.css'

function Protected({ children }: { children: ReactNode }) {
  return <AppShell><RequireSession>{children}</RequireSession></AppShell>
}

function ProtectedStudy({ children }: { children: ReactNode }) {
  const session = useSession()
  if (session.status === 'signed-out') return <Navigate to="/" replace />
  return <div className="study-root"><Protected>{children}</Protected></div>
}

function ConfigurationError() {
  const { t } = useI18n()
  return <main className="min-h-svh bg-bg p-6 text-ink"><p role="alert">{t('auth.configuration')}</p></main>
}

function RouteFrame() {
  const inspect = import.meta.env.DEV && new URLSearchParams(location.search).get('apiInspector') === '1'
  return <><IntegrationStatus /><Outlet />{inspect && <ApiInspector />}</>
}

let router: ReturnType<typeof createBrowserRouter> | undefined
function appRouter() {
  return router ??= createBrowserRouter(createRoutesFromElements(
    <Route element={<RouteFrame />}>
      <Route path="/" element={<LandingPage />} />
      <Route path="/about" element={<AboutPage />} />
      {import.meta.env.DEV && <Route path="/_gallery" element={<Protected><ComponentGallery /></Protected>} />}
      <Route path="/studies" element={<ProtectedStudy><StudiesPage /></ProtectedStudy>} />
      <Route path="/studies/new" element={<ProtectedStudy><StudyFormPage /></ProtectedStudy>} />
      <Route path="/studies/:id/edit" element={<ProtectedStudy><StudyFormPage edit /></ProtectedStudy>} />
      <Route path="/studies/:id/plan/:runId" lazy={async () => {
        const { StudyPlanPage } = await import('./pages/study-plan')
        return { Component: () => <ProtectedStudy><StudyPlanPage /></ProtectedStudy> }
      }} />
      <Route path="/runs/:runId" element={<Protected><RunPage /></Protected>} />
      <Route path="/runs/:runId/evidence" element={<Protected><RunPage surface="evidence" /></Protected>} />
      <Route path="/runs/:runId/brief" element={<Protected><RunPage surface="brief" /></Protected>} />
      <Route path="*" element={<Protected><RequestFailure error={apiError('NOT_FOUND', 'Page unavailable.')} /></Protected>} />
    </Route>,
  ))
}

export default function App({ runtime }: { runtime?: AppRuntime }) {
  return (
    <AppProviders>
      <ToastProvider>
      {runtime ? <SessionProvider runtime={runtime}><RouterProvider router={appRouter()} /></SessionProvider> : <ConfigurationError />}
      </ToastProvider>
    </AppProviders>
  )
}
