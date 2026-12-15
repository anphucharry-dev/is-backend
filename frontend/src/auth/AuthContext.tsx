import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { TokenOut } from '../api/types'

const BUYER_KEY = 'sanchay.buyer'

type Auth = {
  buyerToken: string | null
  loginBuyer: (email: string, password: string) => Promise<void>
  /** Staff only sign in here; the staff area is not built yet, so nothing is kept. */
  checkStaff: (email: string, password: string) => Promise<void>
  logout: () => void
}

const Ctx = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [buyerToken, setBuyerToken] = useState<string | null>(() => localStorage.getItem(BUYER_KEY))
  const queries = useQueryClient()

  const logout = useCallback(() => {
    localStorage.removeItem(BUYER_KEY)
    setBuyerToken(null)
    queries.removeQueries({ queryKey: ['me'] })
    queries.removeQueries({ queryKey: ['cart'] })
  }, [queries])

  useEffect(() => {
    window.addEventListener('auth:expired', logout)
    return () => window.removeEventListener('auth:expired', logout)
  }, [logout])

  const value = useMemo<Auth>(
    () => ({
      buyerToken,
      logout,
      async loginBuyer(email, password) {
        const out = await api<TokenOut>('/auth/buyer/login', { method: 'POST', json: { email, password } })
        localStorage.setItem(BUYER_KEY, out.access_token)
        setBuyerToken(out.access_token)
      },
      async checkStaff(email, password) {
        await api<TokenOut>('/auth/staff/login', { method: 'POST', json: { email, password } })
      },
    }),
    [buyerToken, logout],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useAuth(): Auth {
  const value = useContext(Ctx)
  if (!value) throw new Error('AuthProvider is missing')
  return value
}
