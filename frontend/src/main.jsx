import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { ServiceStatus } from './pages/ServiceStatus'
import './styles/index.css'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<ServiceStatus />} />
        <Route path="*" element={
          <main className="mx-auto max-w-3xl px-5 py-12">
            <h1 className="text-3xl font-semibold">Page unavailable</h1>
            <Link className="mt-4 inline-block text-blue-700 underline" to="/">Return to service status</Link>
          </main>
        } />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
)
