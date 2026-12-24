import type { VersionValues } from './VersionForm'

/** The form as the API wants it: an empty optional field is null. */
export const cleanVersion = (v: VersionValues) => ({
  ...v,
  brand: v.brand.trim() || null,
  barcode: v.barcode.trim() || null,
  warnings_text: v.warnings_text.trim() || null,
})
