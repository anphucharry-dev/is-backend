import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAvoidItems } from '../api/hooks'
import { usePrefs } from '../auth/Prefs'
import type { DietSelection } from '../constants/catalogMenu'
import { fold } from '../lib/format'

const FIVE_PUNGENT_NAMES = ['Hành', 'Tỏi', 'Hẹ', 'Kiệu']

function matchAvoidIds(items: { avoid_item_id: number; item_name: string }[] | undefined, names: string[]): number[] {
  if (!items) return []
  const wanted = names.map(fold)
  return items.filter((item) => wanted.includes(fold(item.item_name))).map((item) => item.avoid_item_id)
}

/** Shared handlers for CategoryMenu selections. */
export function useCatalogMenuActions(onAfterSelect?: () => void) {
  const navigate = useNavigate()
  const { setDiet, avoid, setAvoid } = usePrefs()
  const avoidItems = useAvoidItems()

  const handleSelectDiet = useCallback(
    ({ dietType, noFivePungent }: DietSelection) => {
      const fivePungentIds = matchAvoidIds(avoidItems.data, FIVE_PUNGENT_NAMES)
      const eggIds = matchAvoidIds(avoidItems.data, ['Trứng'])
      const dairyIds = matchAvoidIds(avoidItems.data, ['Sữa'])

      if (dietType === 'VEGAN') {
        setDiet('VEGAN')
        if (noFivePungent === true) {
          if (avoidItems.data) {
            setAvoid(Array.from(new Set([...avoid, ...fivePungentIds])))
            navigate('/tim-kiem?che-do=VEGAN')
          } else {
            navigate('/tim-kiem?che-do=VEGAN&tranh=H%C3%A0nh,T%E1%BB%8Fi,H%E1%BA%B9,Ki%E1%BB%87u')
          }
        } else {
          if (fivePungentIds.length > 0) {
            setAvoid(avoid.filter((id) => !fivePungentIds.includes(id)))
          }
          navigate('/tim-kiem?che-do=VEGAN')
        }
      } else {
        setDiet('NON_VEGAN')
        const removeIds = new Set<number>()
        const addIds: number[] = []
        if (dietType === 'LACTO') {
          dairyIds.forEach((id) => removeIds.add(id))
          addIds.push(...eggIds)
        } else if (dietType === 'OVO') {
          eggIds.forEach((id) => removeIds.add(id))
          addIds.push(...dairyIds)
        } else {
          eggIds.forEach((id) => removeIds.add(id))
          dairyIds.forEach((id) => removeIds.add(id))
        }
        if (avoidItems.data) {
          setAvoid(Array.from(new Set([...avoid.filter((id) => !removeIds.has(id)), ...addIds])))
        }
        navigate('/tim-kiem?che-do=NON_VEGAN')
      }

      onAfterSelect?.()
    },
    [avoid, avoidItems.data, navigate, onAfterSelect, setAvoid, setDiet],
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
