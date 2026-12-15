import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './AuthContext'

/** Pages that need a buyer token send visitors to the login page and bring them back afterwards. */
export function RequireBuyer() {
  const { buyerToken } = useAuth()
  const location = useLocation()
  if (!buyerToken) return <Navigate to="/dang-nhap" replace state={{ from: location.pathname + location.search }} />
  return <Outlet />
}
