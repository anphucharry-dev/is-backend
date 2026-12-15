import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { TokenOut } from '../api/types'

const BUYER_KEY = 'sanchay.buyer'
const SELLER_KEY = 'sanchay.seller'
const STAFF_KEY = 'sanchay.staff'

type Auth = {
  buyerToken: string | null
  /** Kept apart from the buyer token: a seller session is only ever opened by asking the shop's own password. */
  sellerToken: string | null
  loginSeller: (email: string, password: string) => Promise<void>
  logoutSeller: () => void
  loginBuyer: (email: string, password: string) => Promise<void>
  /** Moderator session for /admin; kept apart from the buyer and seller tokens. */
  staffToken: string | null
  loginStaff: (email: string, password: string) => Promise<void>
  logoutStaff: () => void
  logout: () => void
}

const Ctx = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [buyerToken, setBuyerToken] = useState<string | null>(() => localStorage.getItem(BUYER_KEY))
  const [sellerToken, setSellerToken] = useState<string | null>(() => localStorage.getItem(SELLER_KEY))
  const [staffToken, setStaffToken] = useState<string | null>(() => localStorage.getItem(STAFF_KEY))
  const queries = useQueryClient()

  const logout = useCallback(() => {
    localStorage.removeItem(BUYER_KEY)
    setBuyerToken(null)
    queries.removeQueries({ queryKey: ['me'] })
    queries.removeQueries({ queryKey: ['cart'] })
  }, [queries])

  const logoutSeller = useCallback(() => {
    localStorage.removeItem(SELLER_KEY)
    setSellerToken(null)
    queries.removeQueries({ queryKey: ['seller'] })
  }, [queries])

  const logoutStaff = useCallback(() => {
    localStorage.removeItem(STAFF_KEY)
    setStaffToken(null)
    queries.removeQueries({ queryKey: ['staff'] })
  }, [queries])

  useEffect(() => {
    // The event names the token that was refused, so an expired seller session never signs the buyer out.
    const expired = (e: Event) => {
      const token = (e as CustomEvent<string>).detail
      if (token && token === localStorage.getItem(SELLER_KEY)) logoutSeller()
      else if (token && token === localStorage.getItem(STAFF_KEY)) logoutStaff()
      else if (token && token === localStorage.getItem(BUYER_KEY)) logout()
    }
    window.addEventListener('auth:expired', expired)
    return () => window.removeEventListener('auth:expired', expired)
  }, [logout, logoutSeller, logoutStaff])

  const value = useMemo<Auth>(
    () => ({
      buyerToken,
      sellerToken,
      staffToken,
      logout,
      logoutSeller,
      logoutStaff,
      async loginSeller(email, password) {
        const out = await api<TokenOut>('/auth/seller/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(SELLER_KEY, out.access_token)
        setSellerToken(out.access_token)
      },
      async loginBuyer(email, password) {
        const out = await api<TokenOut>('/auth/buyer/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(BUYER_KEY, out.access_token)
        setBuyerToken(out.access_token)
      },
      async loginStaff(email, password) {
        const out = await api<TokenOut>('/auth/staff/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(STAFF_KEY, out.access_token)
        setStaffToken(out.access_token)
      },
    }),
    [buyerToken, sellerToken, staffToken, logout, logoutSeller, logoutStaff],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): Auth {
  const value = useContext(Ctx)
  if (!value) throw new Error('AuthProvider is missing')
  return value
}
