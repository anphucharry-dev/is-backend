import { Banknote, FileCheck, History, KeyRound, LayoutDashboard, ListChecks, Menu, MessageSquareWarning, PackageSearch, PackageX, Store, X, type LucideIcon } from 'lucide-react'
import { useRef, useState, type KeyboardEvent } from 'react'
import { Link, Navigate, NavLink, Outlet } from 'react-router-dom'
import { useStaffBadges, useStaffMe } from '../api/staff'
import { useAuth } from '../auth/AuthContext'
import { Badge } from '../components/Badge'
import { NoPermission } from '../components/NoPermission'
import { Empty, ErrorState, Loading } from '../components/States'
import { ADMIN_HOME, badgeCount, landing, mayOpen, visibleMenu, type AdminIcon } from '../lib/adminMenu'
import { roleName } from '../lib/labels'
import { Overview } from './Overview'

const ICONS: Record<AdminIcon, LucideIcon> = { overview: LayoutDashboard, application: FileCheck, version: PackageSearch, complaint: MessageSquareWarning, measure: PackageX, money: Banknote, seller: Store, permission: KeyRound, criteria: ListChecks, audit: History }

/** /admin: the start page, else the first page this person may open. */
export function AdminHome() {
  const to = landing(useStaffMe().data?.permissions ?? [])
  if (to === null) return <Empty title="Tài khoản của bạn chưa được giao việc nào">Hãy nhờ quản trị viên cấp vai trò cho bạn, rồi mở lại trang này.</Empty>
  return to === ADMIN_HOME ? <Overview /> : <Navigate to={to} replace />
}

/** Around the routes of one page: without its permission the page is not mounted, so it asks the server for nothing. */
export function AdminPage({ path }: { path: string }) {
  return mayOpen(path, useStaffMe().data?.permissions ?? []) ? <Outlet /> : <NoPermission />
}

export const AdminNotFound = () => (
  <div className="state">
    <h1>Không tìm thấy trang này</h1>
    <p>Trang này không có trong khu quản trị.</p>
    <Link className="btn btn-ghost" to={ADMIN_HOME}>Về trang đầu khu quản trị</Link>
  </div>
)

/** Below 1024 px it is closed until the button in the bar opens it. */
function AdminMenu({ permissions, open, onClose }: { permissions: string[]; open: boolean; onClose: () => void }) {
  const badges = useStaffBadges()
  const groups = visibleMenu(permissions)
  if (groups.length === 0) return null
  return (
    <nav className={open ? 'admin-nav open' : 'admin-nav'} id="admin-menu" aria-label="Khu quản trị">
      <div>
        {groups.map((g) => (
          <div key={g.group} className="admin-group">
            {/* A group of one page with the same name needs no heading of its own. */}
            {(g.pages.length > 1 || g.pages[0].label !== g.group) && <h2>{g.group}</h2>}
            <ul>
              {g.pages.map((p) => {
                const Icon = ICONS[p.icon]
                return (
                  <li key={p.path}>
                    <NavLink to={p.path} end={p.path === ADMIN_HOME} onClick={onClose}>
                      <Icon size={20} aria-hidden /><span>{p.label}</span><Badge count={badgeCount(p, badges.data)} what={p.what ?? ''} />
                    </NavLink>
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  )
}

/** Same layout system as the other channels; grey accent. The pages mount once it is known what this person may do. */
export function AdminLayout() {
  const me = useStaffMe()
  const { logoutStaff } = useAuth()
  const [open, setOpen] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const escape = (e: KeyboardEvent) => { if (e.key === 'Escape' && open) { setOpen(false); button.current?.focus() } }
  return (
    <div className="admin" onKeyDown={escape}>
      <div className="admin-bar">
        {me.data && visibleMenu(me.data.permissions).length > 0 && (
          <button ref={button} type="button" className="btn btn-ghost admin-menu-btn" aria-expanded={open} aria-controls="admin-menu" onClick={() => setOpen(!open)}>
            {open ? <X size={20} aria-hidden /> : <Menu size={20} aria-hidden />} Menu
          </button>
        )}
        <div className="admin-who">
          <b className="admin-where">Khu quản trị{me.data && ' · '}</b>
          {me.data && <span className="seller-state">{me.data.full_name}{me.data.roles.length > 0 && ` (${me.data.roles.map(roleName).join(', ')})`}</span>}
        </div>
        <button type="button" className="btn btn-ghost" onClick={logoutStaff}>
          Đăng xuất
        </button>
      </div>
      {me.data ? (
        <div className="admin-body">
          <AdminMenu permissions={me.data.permissions} open={open} onClose={() => setOpen(false)} />
          <div className="admin-main"><Outlet /></div>
        </div>
      ) : me.isError ? <ErrorState error={me.error} retry={() => me.refetch()} /> : <Loading />}
    </div>
  )
}
