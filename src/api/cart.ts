import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toast'
import { api, messageOf } from './client'
import { useCart } from './hooks'

/** Quantity of one product in the cart and a way to change it (0 removes the line). Sends guests to the login page. */
export function useCartLine(productId: number) {
  const { buyerToken } = useAuth()
  const cart = useCart()
  const queries = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()
  const quantity = cart.data?.shops.flatMap((s) => s.lines).find((l) => l.product_id === productId)?.quantity ?? 0
  const mutation = useMutation({
    mutationFn: (next: number) =>
      next > 0
        ? api(`/buyers/me/cart/items/${productId}`, { method: 'PUT', token: buyerToken, json: { quantity: next } })
        : api(`/buyers/me/cart/items/${productId}`, { method: 'DELETE', token: buyerToken }),
    onSuccess: () => queries.invalidateQueries({ queryKey: ['cart'] }),
    onError: (error) => toast(messageOf(error), 'error'),
  })
  function set(next: number) {
    if (!buyerToken) return navigate('/dang-nhap', { state: { from: location.pathname + location.search } })
    mutation.mutate(next)
  }
  return { quantity, set, pending: mutation.isPending }
}
