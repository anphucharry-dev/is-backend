import { useQuery } from '@tanstack/react-query'
import { parseRecipe, type Recipe, type RecipeIngredient } from '../lib/recipePost'
import { api } from './client'
import type { BlogPostOut, BlogPostPageOut, CatalogItem, CatalogPage } from './types'

/** Published recipe posts, newest first (the demo loader publishes recipe 01 last, so it leads). */
export function useRecipes() {
  return useQuery({
    queryKey: ['blog', 'RECIPE'],
    queryFn: async () => {
      const page = await api<BlogPostPageOut>('/blog/posts', { query: { category: 'RECIPE', page_size: 50 } })
      return page.items.map(parseRecipe)
    },
    staleTime: 5 * 60 * 1000,
  })
}

/** One published post by slug, read as a recipe (or as plain paragraphs for an ordinary post). */
export function useRecipe(slug: string | undefined) {
  return useQuery({
    queryKey: ['blog', 'post', slug],
    queryFn: async () => parseRecipe(await api<BlogPostOut>(`/blog/posts/${encodeURIComponent(slug ?? '')}`)),
    enabled: !!slug,
    retry: false,
  })
}

export interface IngredientRow {
  ingredient: RecipeIngredient
  /** The product on sale with this barcode; undefined means "Mua ngoài" (not sold on Sàn Chay right now). */
  product: CatalogItem | undefined
}

/** Each on-platform ingredient matched to the product on sale with the same barcode. */
export function useRecipeProducts(recipe: Recipe | null | undefined) {
  return useQuery({
    queryKey: ['blog', 'products', recipe?.slug, recipe?.onPlatform.map((i) => i.barcode).join(',')],
    queryFn: () =>
      Promise.all(
        (recipe?.onPlatform ?? []).map(async (ingredient): Promise<IngredientRow> => {
          const page = await api<CatalogPage>('/products/search', { query: { barcode: ingredient.barcode, page_size: 1 } })
          return { ingredient, product: page.items[0] }
        }),
      ),
    enabled: !!recipe && recipe.onPlatform.length > 0,
    staleTime: 60 * 1000,
  })
}
