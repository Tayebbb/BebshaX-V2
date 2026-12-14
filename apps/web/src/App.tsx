import { RouterProvider, type createBrowserRouter } from 'react-router-dom'
import { AppProviders } from './context'
import { useI18n } from './hooks'
import { SessionProvider } from './session/provider'
import type { AppRuntime } from './session/runtime'
import { ToastProvider } from './components/core/toast-provider'
import './pages/study.css'

function ConfigurationError() {
  const { t } = useI18n()
  return <main className="min-h-svh bg-bg p-6 text-ink"><p role="alert">{t('auth.configuration')}</p></main>
}

export default function App({ runtime, router }: { runtime?: AppRuntime; router?: ReturnType<typeof createBrowserRouter> }) {
  return (
    <AppProviders>
      <ToastProvider>
      {runtime && router ? <SessionProvider runtime={runtime}><RouterProvider router={router} /></SessionProvider> : <ConfigurationError />}
      </ToastProvider>
    </AppProviders>
  )
}
