import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { createRuntime, type AppRuntime } from './session/runtime'

async function start() {
  let runtime: AppRuntime | undefined
  try { runtime = await createRuntime() }
  catch (error) { console.error('Application configuration could not be loaded', error) }
  createRoot(document.getElementById('root')!).render(
    <StrictMode><App runtime={runtime} /></StrictMode>,
  )
}
void start()
