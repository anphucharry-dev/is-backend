import type { components } from './schema'

type S = components['schemas']
export type CatalogItem = S['CatalogItem']
export type CatalogDetail = S['CatalogDetail']
export type CatalogPage = S['CatalogPage']
export type ImageSearchOut = S['ImageSearchOut']
export type ReviewPage = S['ReviewPage']
export type CategoryOut = S['CategoryOut']
export type AvoidItemOut = S['AvoidItemOut']
export type CartOut = S['CartOut']
export type AddressOut = S['AddressOut']
export type BuyerOut = S['BuyerOut']
export type TokenOut = S['TokenOut']

export type Diet = '' | 'NON_VEGAN' | 'VEGAN'
export type AvoidStatus = 'PRESENT' | 'MAY_CONTAIN' | 'ABSENT' | 'UNKNOWN'
