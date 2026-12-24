import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { TokenOut } from '../api/types'

const BUYER_KEY = 'sanchay.buyer'
const SELLER_KEY = 'sanchay.seller'
const STAFF_KEY = 'sanchay.staff'
const KIND_KEY = 'sanchay.kind'

type Auth = {
  buyerToken: string | null
  /** Kept apart from the buyer token: a seller session is only ever opened by asking the shop's own password. */
  sellerToken: string | null
  kind: string | null
  loginSeller: (email: string, password: string) => Promise<void>
  logoutSeller: () => void
  loginBuyer: (email: string, password: string) => Promise<void>
  /** Moderator session for /admin; kept apart from the buyer and seller tokens. */
  staffToken: string | null
  loginStaff: (email: string, password: string) => Promise<void>
  /** Signing out on purpose: the next person does not land on this person's page. */
  logoutStaff: () => void
  /** The staff session ended by signing out, so there is no page to come back to. */
  staffLeft: boolean
  logout: () => void
  /** The session of this kind ended because its token was refused (not by signing out); the sign-in pages say so. */
  expired: 'BUYER' | 'SELLER' | 'STAFF' | null
}

const Ctx = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [buyerToken, setBuyerToken] = useState<string | null>(() => localStorage.getItem(BUYER_KEY))
  const [sellerToken, setSellerToken] = useState<string | null>(() => localStorage.getItem(SELLER_KEY))
  const [staffToken, setStaffToken] = useState<string | null>(() => localStorage.getItem(STAFF_KEY))
  const [kind, setKind] = useState<string | null>(() => localStorage.getItem(KIND_KEY) ?? (localStorage.getItem(SELLER_KEY) ? 'SELLER' : null))
  const [staffLeft, setStaffLeft] = useState(false)
  const [expiredKind, setExpiredKind] = useState<Auth['expired']>(null)
  const queries = useQueryClient()

  const logout = useCallback(() => {
    localStorage.removeItem(BUYER_KEY)
    setBuyerToken(null)
    queries.removeQueries({ queryKey: ['me'] })
    queries.removeQueries({ queryKey: ['cart'] })
  }, [queries])

  const logoutSeller = useCallback(() => {
    localStorage.removeItem(SELLER_KEY)
    if (localStorage.getItem(KIND_KEY) === 'SELLER') {
      localStorage.removeItem(KIND_KEY)
      setKind(null)
    }
    setSellerToken(null)
    queries.removeQueries({ queryKey: ['seller'] })
  }, [queries])

  const endStaff = useCallback((onPurpose: boolean) => {
    setStaffLeft(onPurpose)
    localStorage.removeItem(STAFF_KEY)
    setStaffToken(null)
    queries.removeQueries({ queryKey: ['staff'] })
  }, [queries])
  const logoutStaff = useCallback(() => endStaff(true), [endStaff])

  useEffect(() => {
    // The event names the token that was refused, so an expired seller session never signs the buyer out.
    const expired = (e: Event) => {
      const token = (e as CustomEvent<string>).detail
      if (token && token === localStorage.getItem(SELLER_KEY)) { logoutSeller(); setExpiredKind('SELLER') }
      else if (token && token === localStorage.getItem(STAFF_KEY)) { endStaff(false); setExpiredKind('STAFF') }
      else if (token && token === localStorage.getItem(BUYER_KEY)) { logout(); setExpiredKind('BUYER') }
    }
    window.addEventListener('auth:expired', expired)
    return () => window.removeEventListener('auth:expired', expired)
  }, [logout, logoutSeller, endStaff])

  const value = useMemo<Auth>(
    () => ({
      buyerToken,
      sellerToken,
      staffToken,
      kind,
      expired: expiredKind,
      logout,
      logoutSeller,
      logoutStaff,
      staffLeft,
      async loginSeller(email, password) {
        const out = await api<TokenOut>('/auth/seller/login', { method: 'POST', json: { email, password } })
        const resolvedKind = (out as TokenOut & { kind?: string }).kind ?? 'SELLER'
        localStorage.setItem(SELLER_KEY, out.access_token)
        localStorage.setItem(KIND_KEY, resolvedKind)
        setSellerToken(out.access_token)
        setExpiredKind(null)
        setKind(resolvedKind)
      },
      async loginBuyer(email, password) {
        const out = await api<TokenOut>('/auth/buyer/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(BUYER_KEY, out.access_token)
        localStorage.setItem(KIND_KEY, 'BUYER')
        setBuyerToken(out.access_token)
        setExpiredKind(null)
        setKind('BUYER')
      },
      async loginStaff(email, password) {
        const out = await api<TokenOut>('/auth/staff/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(STAFF_KEY, out.access_token)
        localStorage.setItem(KIND_KEY, 'STAFF')
        setStaffToken(out.access_token)
        setExpiredKind(null)
        setKind('STAFF')
      },
    }),
    [buyerToken, sellerToken, staffToken, staffLeft, kind, expiredKind, logout, logoutSeller, logoutStaff],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): Auth {
  const value = useContext(Ctx)
  if (!value) throw new Error('AuthProvider is missing')
  return value
}
