import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppProviders } from './context'
import { AboutPage, LandingPage, RunPlaceholderPage, StudiesPage } from './pages'

export default function App() {
  return (
    <AppProviders>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/studies" element={<StudiesPage />} />
          <Route path="/runs/:runId" element={<RunPlaceholderPage />} />
          <Route path="/runs/:runId/evidence" element={<RunPlaceholderPage />} />
        </Routes>
      </BrowserRouter>
    </AppProviders>
  )
}
