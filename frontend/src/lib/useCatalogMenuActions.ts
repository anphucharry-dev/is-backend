import { useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { avoidItemsQuery } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'
import type { DietSelection } from '../constants/catalogMenu'
import { planDietSelection } from './dietSelection'

/** Shared handlers for CategoryMenu selections. */
export function useCatalogMenuActions(onAfterSelect?: () => void) {
  const navigate = useNavigate()
  const queries = useQueryClient()
  const { setDiet, avoid, setAvoid } = usePrefs()

  // The diet and avoid list are applied here, then the search page opens once at a clean URL:
  // nothing is left in ?che-do= / ?tranh= for the search page to apply again (that loop kept pulling users back to /tim-kiem).
  const handleSelectDiet = useCallback(
    async (selection: DietSelection) => {
      const items = await queries.ensureQueryData(avoidItemsQuery).catch(() => [])
      const plan = planDietSelection(selection, avoid, items)
      setDiet(plan.diet)
      setAvoid(plan.avoid)
      navigate(plan.to)
      onAfterSelect?.()
    },
    [avoid, navigate, onAfterSelect, queries, setAvoid, setDiet],
  )

  const handleSelectCategory = useCallback(
    (categoryId: number | null) => {
      navigate(categoryId !== null ? `/tim-kiem?danh-muc=${categoryId}` : '/tim-kiem')
      onAfterSelect?.()
    },
    [navigate, onAfterSelect],
  )

  const handleSelectBestSeller = useCallback(() => {
    navigate('/tim-kiem?sap-xep=best_selling')
    onAfterSelect?.()
  }, [navigate, onAfterSelect])

  return { handleSelectDiet, handleSelectCategory, handleSelectBestSeller }
}
