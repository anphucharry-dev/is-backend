import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronRight, Minus, Plus, Store, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api, messageOf } from '../api/client'
import { useCart } from '../api/hooks'
import type { CatalogItem, CatalogPage } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import type { OnPlatformIngredient, VegetarianBlog } from '../constants/vegetarianBlogs'
import { fold, vnd } from '../lib/format'
import { ProductImage } from './ProductCard'
import { useToast } from './Toast'

function matchProduct(ing: OnPlatformIngredient, items: CatalogItem[]): CatalogItem | undefined {
  const target = fold(ing.productName)
  const exact = items.find((item) => fold(item.product_name) === target)
  if (exact) return exact
  return items.find((item) => {
    const name = fold(item.product_name)
    return name.includes(target) || target.includes(name)
  })
}

async function fetchCatalogForRecipes(ingredients: OnPlatformIngredient[]): Promise<CatalogItem[]> {
  const firstPage = await api<CatalogPage>('/products/search', { query: { page_size: 100 } })
  const byId = new Map<number, CatalogItem>()
  for (const item of firstPage.items) byId.set(item.product_id, item)

  const missing = ingredients.filter((ing) => !matchProduct(ing, [...byId.values()]))
  if (missing.length > 0 && firstPage.total > firstPage.items.length) {
    const extraPages = await Promise.all(
      missing.map((ing) =>
        api<CatalogPage>('/products/search', { query: { q: ing.productName, page_size: 10 } }).catch(() => null),
      ),
    )
    for (const page of extraPages) {
      if (!page) continue
      for (const item of page.items) byId.set(item.product_id, item)
    }
  }
  return [...byId.values()]
}

export function RecipeIngredientsModal({
  blog,
  onClose,
}: {
  blog: VegetarianBlog | null
  onClose: () => void
}) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const { buyerToken } = useAuth()
  const cart = useCart()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()

  const [quantities, setQuantities] = useState<Record<string, number>>({})
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!blog) return
    const initQty: Record<string, number> = {}
    for (const ing of blog.onPlatformIngredients) {
      initQty[ing.code] = ing.defaultQuantity
    }
    setQuantities(initQty)
    if (dialogRef.current && !dialogRef.current.open) {
      dialogRef.current.showModal()
    }
  }, [blog])

  const productsQuery = useQuery({
    queryKey: ['recipe-catalog-products', blog?.id],
    queryFn: () => fetchCatalogForRecipes(blog?.onPlatformIngredients ?? []),
    enabled: !!blog,
    staleTime: 5 * 60 * 1000,
  })

  const matchedRows = useMemo(() => {
    if (!blog) return []
    const catalog = productsQuery.data ?? []
    return blog.onPlatformIngredients.map((ing) => ({
      ingredient: ing,
      product: matchProduct(ing, catalog),
    }))
  }, [blog, productsQuery.data])

  const selectedRows = useMemo(
    () =>
      matchedRows.filter(
        (row) => row.product && (quantities[row.ingredient.code] ?? 0) > 0,
      ),
    [matchedRows, quantities],
  )

  const totalAmount = useMemo(
    () =>
      selectedRows.reduce((sum, row) => {
        const qty = quantities[row.ingredient.code] ?? 0
        return sum + (row.product?.current_price ?? 0) * qty
      }, 0),
    [selectedRows, quantities],
  )

  if (!blog) return null

  function setQty(code: string, next: number) {
    setQuantities((prev) => ({
      ...prev,
      [code]: Math.max(0, Math.min(99, next)),
    }))
  }

  async function handleAddAllToCart() {
    if (selectedRows.length === 0 || submitting) return
    if (!buyerToken) {
      dialogRef.current?.close()
      onClose()
      toast('Vui lòng đăng nhập để thêm nguyên liệu vào giỏ hàng', 'error')
      navigate('/dang-nhap', { state: { from: location.pathname + location.search } })
      return
    }

    setSubmitting(true)
    try {
      const existingLines = cart.data?.shops.flatMap((s) => s.lines) ?? []
      const qtyByProductId = new Map<number, number>()
      for (const row of selectedRows) {
        if (!row.product) continue
        const addQty = quantities[row.ingredient.code] ?? 0
        if (addQty <= 0) continue
        qtyByProductId.set(
          row.product.product_id,
          (qtyByProductId.get(row.product.product_id) ?? 0) + addQty,
        )
      }

      await Promise.all(
        [...qtyByProductId.entries()].map(([productId, addQty]) => {
          const existing = existingLines.find((l) => l.product_id === productId)?.quantity ?? 0
          return api(`/buyers/me/cart/items/${productId}`, {
            method: 'PUT',
            token: buyerToken,
            json: { quantity: existing + addQty },
          })
        }),
      )

      await queryClient.invalidateQueries({ queryKey: ['cart'] })
      toast(`Đã thêm ${qtyByProductId.size} nguyên liệu món "${blog?.title}" vào giỏ hàng!`)
      dialogRef.current?.close()
      onClose()
    } catch (error) {
      toast(messageOf(error), 'error')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="dialog recipe-modal"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialogRef.current) dialogRef.current?.close()
      }}
      aria-labelledby="recipe-modal-title"
    >
      <div className="recipe-modal-head">
        <h2 id="recipe-modal-title">Nguyên liệu món {blog.title}</h2>
        <button
          type="button"
          className="recipe-modal-close"
          aria-label="Đóng"
          onClick={() => dialogRef.current?.close()}
        >
          <X size={18} aria-hidden />
        </button>
      </div>

      <div className="recipe-modal-body">
        <Link
          to={`/blog/${blog.slug}`}
          className="recipe-guide-bar"
          onClick={() => {
            dialogRef.current?.close()
            onClose()
          }}
        >
          <img src={blog.coverImage} alt={blog.title} className="recipe-guide-thumb" />
          <span className="recipe-guide-text">Xem hướng dẫn chế biến</span>
          <ChevronRight size={18} className="recipe-guide-chevron" aria-hidden />
        </Link>

        <section className="recipe-modal-block">
          <div className="recipe-modal-block-head">
            <h3>Lựa chọn nguyên liệu có trên Sàn Chay</h3>
            <span className="recipe-modal-count">{selectedRows.length} đã chọn</span>
          </div>

          {productsQuery.isLoading && (
            <div className="recipe-modal-loading" role="status">
              <span className="spinner" aria-hidden />
              <span>Đang tải sản phẩm từ Sàn Chay…</span>
            </div>
          )}

          {productsQuery.isError && (
            <div className="state state-error" role="alert">
              {messageOf(productsQuery.error)}
            </div>
          )}

          {!productsQuery.isLoading && (
            <div className="recipe-prod-grid">
              {matchedRows.map(({ ingredient, product }) => {
                const qty = product ? (quantities[ingredient.code] ?? 0) : 0
                return (
                  <div
                    key={ingredient.code}
                    className={`recipe-prod-card${qty > 0 ? ' is-selected' : ''}${!product ? ' is-unavailable' : ''}`}
                  >
                    <div className="recipe-prod-img">
                      {product ? (
                        <ProductImage item={product} />
                      ) : (
                        <div className="recipe-ing-placeholder">Chưa mở bán</div>
                      )}
                    </div>

                    <div className="recipe-prod-info">
                      <div className="recipe-prod-name">
                        {product ? product.product_name : ingredient.productName}
                      </div>
                      <div className="recipe-prod-need">Cần: {ingredient.recipeQuantity}</div>

                      {product ? (
                        <>
                          <div className="recipe-prod-price">
                            <b>{vnd(product.current_price)}</b>
                            {product.pack_size && <span>/{product.pack_size}</span>}
                          </div>
                          <div className="recipe-prod-shop">
                            <Store size={11} aria-hidden />
                            <span>{product.shop.shop_name}</span>
                          </div>
                        </>
                      ) : (
                        <div className="recipe-ing-unavail-note">Chưa có trên sàn</div>
                      )}
                    </div>

                    {product && (
                      <div className="recipe-prod-action">
                        {qty === 0 ? (
                          <button
                            type="button"
                            className="recipe-buy-btn"
                            onClick={() => setQty(ingredient.code, 1)}
                          >
                            MUA
                          </button>
                        ) : (
                          <div
                            className="recipe-qty-stepper"
                            role="group"
                            aria-label={`Số lượng ${product.product_name}`}
                          >
                            <button
                              type="button"
                              onClick={() => setQty(ingredient.code, qty - 1)}
                              aria-label="Giảm số lượng"
                            >
                              <Minus size={14} aria-hidden />
                            </button>
                            <span>{qty}</span>
                            <button
                              type="button"
                              onClick={() => setQty(ingredient.code, qty + 1)}
                              disabled={qty >= 99}
                              aria-label="Tăng số lượng"
                            >
                              <Plus size={14} aria-hidden />
                            </button>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </section>

        <section className="recipe-fresh-box">
          <div className="recipe-fresh-box-head">
            <h3>Nguyên liệu tươi bạn tự chuẩn bị thêm</h3>
          </div>
          <div className="recipe-fresh-scroll">
            {blog.freshIngredients.map((item) => (
              <span key={item} className="recipe-fresh-chip">
                {item}
              </span>
            ))}
          </div>
        </section>
      </div>

      <div className="recipe-modal-foot">
        <button
          type="button"
          className="recipe-modal-submit"
          disabled={selectedRows.length === 0 || submitting}
          onClick={handleAddAllToCart}
        >
          <span>
            {submitting
              ? 'ĐANG THÊM VÀO GIỎ…'
              : `THÊM VÀO GIỎ (${vnd(totalAmount)})`}
          </span>
        </button>
      </div>
    </dialog>
  )
}
