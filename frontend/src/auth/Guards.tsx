import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from './AuthContext'

/** Seller pages need the seller token, which only the shop's own password can open. */
export function RequireSeller() {
  const { sellerToken } = useAuth()
  const location = useLocation()
  if (!sellerToken) return <Navigate to="/kenh-nguoi-ban" replace state={{ from: location.pathname + location.search }} />
  return <Outlet />
}

/** Moderator pages need the staff token; the login page opens on its staff tab. */
export function RequireStaff() {
  const { staffToken } = useAuth()
  const location = useLocation()
  if (!staffToken) return <Navigate to="/dang-nhap" replace state={{ staff: true, from: location.pathname + location.search }} />
  return <Outlet />
}

/** Pages that need a buyer token send visitors to the login page and bring them back afterwards. */
export function RequireBuyer() {
  const { buyerToken } = useAuth()
  const location = useLocation()
  if (!buyerToken) return <Navigate to="/dang-nhap" replace state={{ from: location.pathname + location.search }} />
  return <Outlet />
}
