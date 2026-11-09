import { Link } from 'react-router-dom'
import { CubeIcon } from '../components/ui/icons'

export function NotFound() {
  return (
    <div className="page not-found">
      <span className="not-found-code">404</span>
      <span className="not-found-icon">
        <CubeIcon size={44} />
      </span>
      <h1>Такой страницы нет</h1>
      <p>Возможно, ссылка устарела или заявка была удалена.</p>
      <Link to="/" className="btn btn-primary">
        На главную
      </Link>
    </div>
  )
}
