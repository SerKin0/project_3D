import { NavLink, Link } from 'react-router-dom'
import { useAuth, initials } from '../../context/AuthContext'
import { rolesLabel } from '../../data/labels'
import {
  CubeIcon,
  HomeIcon,
  ListIcon,
  PlusIcon,
  ShieldIcon,
  UserIcon,
  ArrowRightIcon,
  PaintIcon,
  PrinterIcon,
} from '../ui/icons'

export function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { me, loading } = useAuth()

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `sidebar-link${isActive ? ' is-active' : ''}`

  const roles = me?.user.roles ?? (me ? [me.user.role] : [])
  const isAdmin = roles.includes('admin') || me?.user.role === 'admin'
  const isPrinter = roles.includes('printer') || me?.user.role === 'printer'
  const canWorkshop = isAdmin || isPrinter
  const workshopReason = isPrinter ? 'вы печатник' : 'вы администратор'

  return (
    <aside className={`sidebar${open ? ' is-open' : ''}`}>
      <Link to="/" className="brand" onClick={onClose}>
        <span className="brand-mark">
          <CubeIcon size={22} />
        </span>
        <span className="brand-text">
          <strong>3D-печать</strong>
          <small>ННГУ · РФФ</small>
        </span>
      </Link>

      <nav className="sidebar-nav">
        <NavLink to="/" end className={linkClass} onClick={onClose}>
          <HomeIcon size={19} />
          <span>Главная</span>
        </NavLink>
        <NavLink to="/order/new" className={linkClass} onClick={onClose}>
          <PlusIcon size={19} />
          <span>Новый заказ</span>
        </NavLink>
        <NavLink to="/orders" className={linkClass} onClick={onClose}>
          <ListIcon size={19} />
          <span>Мои заявки</span>
        </NavLink>
        {canWorkshop ? (
          <>
            <NavLink to="/workshop" end className={linkClass} onClick={onClose}>
              <PrinterIcon size={19} />
              <span>Мастерская</span>
              <small className="sidebar-link-why">{workshopReason}</small>
            </NavLink>
            <NavLink to="/workshop/materials" className={linkClass} onClick={onClose}>
              <PaintIcon size={19} />
              <span>Мои пластики</span>
              <small className="sidebar-link-why">{workshopReason}</small>
            </NavLink>
            <NavLink to="/printers" className={linkClass} onClick={onClose}>
              <PrinterIcon size={19} />
              <span>Мои принтеры</span>
              <small className="sidebar-link-why">{workshopReason}</small>
            </NavLink>
          </>
        ) : null}
        <NavLink to="/modelers" className={linkClass} onClick={onClose}>
          <UserIcon size={19} />
          <span>Моделисты</span>
        </NavLink>
        {isAdmin ? (
          <NavLink to="/admin" className={linkClass} onClick={onClose}>
            <ShieldIcon size={19} />
            <span>Админка</span>
            <small className="sidebar-link-why">вы администратор</small>
          </NavLink>
        ) : null}
      </nav>

      <div className="sidebar-spacer" />

      {loading ? (
        <div className="sidebar-guest">
          <strong>Загружаем профиль…</strong>
          <span className="spinner" />
        </div>
      ) : me ? (
        <Link to="/profile" className="sidebar-wallet" onClick={onClose}>
          <div className="sidebar-user">
            <span className="avatar avatar-sm">{initials(me.user.full_name)}</span>
            <span className="sidebar-user-text">
              <strong>{me.user.full_name || 'Пользователь'}</strong>
              <small>{rolesLabel(roles, me.user.role)}</small>
            </span>
            <ArrowRightIcon size={16} />
          </div>
        </Link>
      ) : (
        <div className="sidebar-guest">
          <strong>Войдите, чтобы заказать печать</strong>
          <p>Войдите по почте и паролю или через Google и Telegram.</p>
          <Link to="/login" className="btn btn-primary btn-sm btn-block" onClick={onClose}>
            Войти
          </Link>
        </div>
      )}

      <div className="sidebar-footer">
        <span>Прототип · v0.2</span>
        <a href="/api/docs" target="_blank" rel="noreferrer">
          API
        </a>
      </div>
    </aside>
  )
}
