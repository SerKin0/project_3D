import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { AuthProvider, useAuth } from './context/AuthContext'
import { ToastProvider } from './components/ui/Toast'
import { AppLayout } from './components/layout/AppLayout'
import { Landing } from './pages/Landing/Landing'
import { Login } from './pages/Login/Login'
import { NewOrder } from './pages/NewOrder/NewOrder'
import { Orders } from './pages/Orders/Orders'
import { OrderDetail } from './pages/OrderDetail/OrderDetail'
import { Profile } from './pages/Profile/Profile'
import { Admin } from './pages/Admin/Admin'
import { Modelers } from './pages/Modelers/Modelers'
import { Workshop } from './pages/Workshop/Workshop'
import { WorkshopMaterials } from './pages/Workshop/WorkshopMaterials'
import { MyPrinters } from './pages/Printers/MyPrinters'
import { NotFound } from './pages/NotFound'

function FullPageLoader() {
  return (
    <div className="full-loader">
      <span className="spinner spinner-lg" />
      <span>Загружаем сервис…</span>
    </div>
  )
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth()
  const location = useLocation()
  if (loading) return <FullPageLoader />
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  return <>{children}</>
}

function RequireAdmin({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth()
  const location = useLocation()
  if (loading) return <FullPageLoader />
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  if (me.user.role !== 'admin' && !me.user.roles?.includes('admin')) {
    return <Navigate to="/" replace />
  }
  return <>{children}</>
}

function RequireWorkshop({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth()
  const location = useLocation()
  if (loading) return <FullPageLoader />
  if (!me) return <Navigate to="/login" state={{ from: location.pathname }} replace />
  const isWorkshop =
    me.user.role === 'admin' ||
    me.user.role === 'printer' ||
    me.user.roles?.includes('admin') ||
    me.user.roles?.includes('printer')
  if (!isWorkshop) return <Navigate to="/" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<AppLayout />}>
              <Route index element={<Landing />} />
              <Route path="modelers" element={<Modelers />} />
              <Route
                path="order/new"
                element={
                  <RequireAuth>
                    <NewOrder />
                  </RequireAuth>
                }
              />
              <Route
                path="orders"
                element={
                  <RequireAuth>
                    <Orders />
                  </RequireAuth>
                }
              />
              <Route
                path="orders/:id"
                element={
                  <RequireAuth>
                    <OrderDetail />
                  </RequireAuth>
                }
              />
              <Route
                path="workshop"
                element={
                  <RequireWorkshop>
                    <Workshop />
                  </RequireWorkshop>
                }
              />
              <Route
                path="workshop/materials"
                element={
                  <RequireWorkshop>
                    <WorkshopMaterials />
                  </RequireWorkshop>
                }
              />
              <Route
                path="printers"
                element={
                  <RequireAuth>
                    <MyPrinters />
                  </RequireAuth>
                }
              />
              <Route
                path="profile"
                element={
                  <RequireAuth>
                    <Profile />
                  </RequireAuth>
                }
              />
              <Route
                path="admin"
                element={
                  <RequireAdmin>
                    <Admin />
                  </RequireAdmin>
                }
              />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </AuthProvider>
      </ToastProvider>
    </BrowserRouter>
  )
}
