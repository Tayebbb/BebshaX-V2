import type { ReactNode } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppProviders } from './context'
import { AboutPage, LandingPage, StudiesPage } from './pages'
import { useI18n } from './hooks'
import { AppShell } from './components/shell'
import { ApiInspector, IntegrationStatus, RequestFailure, RequireSession } from './components/integration'
import { SessionProvider } from './session/provider'
import type { AppRuntime } from './session/runtime'
import { RunPage } from './run-pages'
import { apiError } from './api/errors'
import { ComponentGallery } from './pages/component-gallery'
import { ToastProvider } from './components/core'

function Protected({ children }: { children: ReactNode }) {
  return <AppShell><RequireSession>{children}</RequireSession></AppShell>
}

function ConfigurationError() {
  const { t } = useI18n()
  return <main className="min-h-svh bg-bg p-6 text-ink"><p role="alert">{t('auth.configuration')}</p></main>
}

export default function App({ runtime }: { runtime?: AppRuntime }) {
  const inspect = import.meta.env.DEV && new URLSearchParams(location.search).get('apiInspector') === '1'
  return (
    <AppProviders>
      <ToastProvider>
      {runtime ? <SessionProvider runtime={runtime}><BrowserRouter>
        <IntegrationStatus />
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/about" element={<AboutPage />} />
          {import.meta.env.DEV && <Route path="/_gallery" element={<Protected><ComponentGallery /></Protected>} />}
          <Route path="/studies" element={<Protected><StudiesPage /></Protected>} />
          <Route path="/studies/:id/plan/:runId" element={<Protected><RunPage surface="plan" /></Protected>} />
          <Route path="/runs/:runId" element={<Protected><RunPage /></Protected>} />
          <Route path="/runs/:runId/evidence" element={<Protected><RunPage surface="evidence" /></Protected>} />
          <Route path="/runs/:runId/brief" element={<Protected><RunPage surface="brief" /></Protected>} />
          <Route path="*" element={<Protected><RequestFailure error={apiError('NOT_FOUND', 'Page unavailable.')} /></Protected>} />
        </Routes>
        {inspect && <ApiInspector />}
      </BrowserRouter></SessionProvider> : <ConfigurationError />}
      </ToastProvider>
    </AppProviders>
  )
}
