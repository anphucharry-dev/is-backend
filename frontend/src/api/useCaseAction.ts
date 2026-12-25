import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useToast } from '../components/Toast'
import { useSingle } from '../lib/useSingle'
import { messageOf } from './client'
import { useStaffApi } from './staff'

/** One POST about a case or its money, sent once however often the button is pressed. What shows it is read again after
 *  success and after a conflict. The message is a toast as well: the card may leave the list with the answer. */
export function useCaseAction(done: string | ((answer: Record<string, unknown>) => string), after?: () => void) {
  const call = useStaffApi()
  const queries = useQueryClient()
  const toast = useToast()
  const refresh = () => Promise.all(['complaint', 'complaints', 'refund-board', 'payment-board', 'measures'].map((k) => queries.invalidateQueries({ queryKey: ['staff', k] })))
  const action = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: object }) => call<Record<string, unknown>>(path, { method: 'POST', json: body }),
    onSuccess: async (answer) => { await refresh(); toast(typeof done === 'string' ? done : done(answer)); after?.() },
    onError: async (e) => { toast(messageOf(e), 'error'); await refresh() },
  })
  return { isPending: action.isPending, error: action.isError ? messageOf(action.error) : null, reset: action.reset, mutate: useSingle(action.mutate) }
}
