import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Header } from './Header'
import { Sidebar } from './Sidebar'

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const location = useLocation()

  useEffect(() => {
    setSidebarOpen(false)
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior })
  }, [location.pathname])

  return (
    <div className="app-shell">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      {sidebarOpen ? (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Закрыть меню"
          onClick={() => setSidebarOpen(false)}
        />
      ) : null}

      <div className="app-main">
        <Header onMenu={() => setSidebarOpen(true)} />
        <main className="page-wrap">
          <Outlet />
        </main>
        <footer className="app-footer">
          <span>3D-печать ННГУ · Радиофизический факультет</span>
          <span>Внутренний сервис · 2026</span>
        </footer>
      </div>
    </div>
  )
}
