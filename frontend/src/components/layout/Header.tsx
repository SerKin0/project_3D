import { Link } from 'react-router-dom'
import { useAuth, initials } from '../../context/AuthContext'
import { rolesLabel } from '../../data/labels'
import { MenuIcon, PlusIcon } from '../ui/icons'

export function Header({ onMenu }: { onMenu: () => void }) {
  const { me, loading } = useAuth()

  const roles = me?.user.roles ?? []

  return (
    <header className="topbar">
      <button type="button" className="icon-btn mobile-menu" onClick={onMenu} aria-label="Меню">
        <MenuIcon size={21} />
      </button>

      <div className="topbar-title">
        <span>3D-печать ННГУ</span>
        <span className="topbar-sub">· заявки и мастерская</span>
      </div>

      <div className="topbar-actions">
        <Link to={me ? '/order/new' : '/login'} className="btn btn-primary btn-sm topbar-cta">
          <PlusIcon size={16} />
          Сделать заказ
        </Link>
        {loading ? (
          <span className="topbar-loading">
            <span className="spinner" />
          </span>
        ) : me ? (
          <Link to="/profile" className="user-chip" title="Профиль">
            <span className="avatar avatar-sm">{initials(me.user.full_name)}</span>
            <span className="user-chip-text">
              <strong>{me.user.full_name.split(' ')[0] || 'Профиль'}</strong>
              <small>{rolesLabel(roles, me.user.role)}</small>
            </span>
          </Link>
        ) : (
          <Link to="/login" className="btn btn-ghost btn-sm">
            Войти
          </Link>
        )}
      </div>
    </header>
  )
}
