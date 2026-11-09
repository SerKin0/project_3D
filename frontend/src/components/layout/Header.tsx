import { Link, useNavigate } from 'react-router-dom'
import { useAuth, initials } from '../../context/AuthContext'
import { roleLabel } from '../../data/labels'
import { useToast } from '../ui/Toast'
import { LogoutIcon, MenuIcon, PlusIcon } from '../ui/icons'

export function Header({ onMenu }: { onMenu: () => void }) {
  const { me, loading, logout } = useAuth()
  const navigate = useNavigate()
  const { push } = useToast()

  const handleLogout = async () => {
    await logout()
    push('Вы вышли из аккаунта', 'info')
    navigate('/login')
  }

  return (
    <header className="topbar">
      <button type="button" className="icon-btn mobile-menu" onClick={onMenu} aria-label="Меню">
        <MenuIcon size={21} />
      </button>

      <div className="topbar-title">
        <span className="live-dot" />
        <span>3D-печать ННГУ</span>
        <span className="topbar-sub">· заявки и очередь</span>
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
          <>
            <Link to="/profile" className="user-chip" title="Профиль">
              <span className="avatar avatar-sm">{initials(me.user.full_name)}</span>
              <span className="user-chip-text">
                <strong>{me.user.full_name.split(' ')[0] || 'Профиль'}</strong>
                <small>{roleLabel(me.user.role)}</small>
              </span>
            </Link>
            <button type="button" className="icon-btn" onClick={handleLogout} title="Выйти">
              <LogoutIcon size={19} />
            </button>
          </>
        ) : (
          <Link to="/login" className="btn btn-ghost btn-sm">
            Войти
          </Link>
        )}
      </div>
    </header>
  )
}
