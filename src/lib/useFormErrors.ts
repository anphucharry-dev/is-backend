import { useCallback, useRef, useState } from 'react'
import { extractValidationErrors, messageOf } from '../api/client'

export function useFormErrors(options?: { aliases?: Record<string, string>; knownFields?: readonly string[] }) {
  const optionsRef = useRef(options)
  optionsRef.current = options

  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [unmappedErrors, setUnmappedErrors] = useState<string[]>([])
  const [generalError, setGeneralError] = useState<string | null>(null)

  const clearAll = useCallback(() => {
    setFieldErrors({})
    setUnmappedErrors([])
    setGeneralError(null)
  }, [])

  const clearField = useCallback((field: string) => {
    setFieldErrors((prev) => {
      if (!(field in prev)) return prev
      const next = { ...prev }
      delete next[field]
      return next
    })
  }, [])

  const applyError = useCallback((error: unknown) => {
    const parsed = extractValidationErrors(error, optionsRef.current)
    setFieldErrors(parsed.fieldErrors)
    setUnmappedErrors(parsed.unmappedMessages)
    const hasDetails = Object.keys(parsed.fieldErrors).length > 0 || parsed.unmappedMessages.length > 0
    setGeneralError(hasDetails ? null : messageOf(error))
  }, [])

  return { fieldErrors, unmappedErrors, generalError, clearAll, clearField, applyError }
}
