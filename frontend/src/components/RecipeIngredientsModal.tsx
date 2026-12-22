import { useQueryClient } from '@tanstack/react-query'
import { ChevronRight, Minus, Plus, Store, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useRecipeProducts } from '../api/blog'
import { api, messageOf } from '../api/client'
import { useCart } from '../api/hooks'
import { useAuth } from '../auth/AuthContext'
import { vnd } from '../lib/format'
import type { Recipe } from '../lib/recipePost'
import './Blog.css'
import { ProductImage } from './ProductCard'
import { useToast } from './Toast'

/** "Mua nguyên liệu": the recipe's products on sale (matched by barcode) go to the cart through
 * PUT /buyers/me/cart/items/{product_id}; the rest, and the fresh ingredients, are bought elsewhere ("Mua ngoài").
 * Ported from the teammate's origin/frontend-fix 70a9789, reading the recipe from the blog API. */
export function RecipeIngredientsModal({ blog, onClose }: { blog: Recipe | null; onClose: () => void }) {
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
    setQuantities(Object.fromEntries(blog.onPlatform.map((ing) => [ing.barcode, ing.buy])))
    if (dialogRef.current && !dialogRef.current.open) dialogRef.current.showModal()
  }, [blog])

  const productsQuery = useRecipeProducts(blog)
  const matchedRows = useMemo(() => productsQuery.data ?? [], [productsQuery.data])

  const selectedRows = useMemo(
    () => matchedRows.filter((row) => row.product && (quantities[row.ingredient.barcode] ?? 0) > 0),
    [matchedRows, quantities],
  )

  const totalAmount = useMemo(
    () => selectedRows.reduce((sum, row) => sum + (row.product?.current_price ?? 0) * (quantities[row.ingredient.barcode] ?? 0), 0),
    [selectedRows, quantities],
  )

  if (!blog) return null

  function close() {
    dialogRef.current?.close()
  }

  function setQty(barcode: string, next: number) {
    setQuantities((prev) => ({ ...prev, [barcode]: Math.max(0, Math.min(99, next)) }))
  }

  async function handleAddAllToCart() {
    if (!blog || selectedRows.length === 0 || submitting) return
    if (!buyerToken) {
      close()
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
        const addQty = quantities[row.ingredient.barcode] ?? 0
        if (addQty <= 0) continue
        qtyByProductId.set(row.product.product_id, (qtyByProductId.get(row.product.product_id) ?? 0) + addQty)
      }

      // One PUT per product, one after another: each sets the line to what is already there plus what this recipe adds.
      for (const [productId, addQty] of qtyByProductId) {
        const existing = existingLines.find((l) => l.product_id === productId)?.quantity ?? 0
        await api(`/buyers/me/cart/items/${productId}`, { method: 'PUT', token: buyerToken, json: { quantity: existing + addQty } })
      }

      await queryClient.invalidateQueries({ queryKey: ['cart'] })
      toast(`Đã thêm ${qtyByProductId.size} nguyên liệu món "${blog.title}" vào giỏ hàng.`)
      close()
      onClose()
    } catch (error) {
      await queryClient.invalidateQueries({ queryKey: ['cart'] })
      toast(messageOf(error), 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const outside = matchedRows.filter((row) => !row.product).length

  return (
    <dialog
      ref={dialogRef}
      className="dialog recipe-modal"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === dialogRef.current) close()
      }}
      aria-labelledby="recipe-modal-title"
    >
      <div className="recipe-modal-head">
        <h2 id="recipe-modal-title">Nguyên liệu món {blog.title}</h2>
        <button type="button" className="recipe-modal-close" aria-label="Đóng" onClick={close}>
          <X size={18} aria-hidden />
        </button>
      </div>

      <div className="recipe-modal-body">
        <Link
          to={`/blog/${blog.slug}`}
          className="recipe-guide-bar"
          onClick={() => {
            close()
            onClose()
          }}
        >
          {blog.cover && <img src={blog.cover} alt="" className="recipe-guide-thumb" />}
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
              {messageOf(productsQuery.error)}{' '}
              <button type="button" className="linklike" onClick={() => productsQuery.refetch()}>
                Thử lại
              </button>
            </div>
          )}

          {productsQuery.isSuccess && (
            <div className="recipe-prod-grid">
              {matchedRows.map(({ ingredient, product }) => {
                const qty = product ? (quantities[ingredient.barcode] ?? 0) : 0
                return (
                  <div
                    key={ingredient.barcode}
                    className={`recipe-prod-card${qty > 0 ? ' is-selected' : ''}${!product ? ' is-unavailable' : ''}`}
                  >
                    <div className="recipe-prod-img">
                      {product ? <ProductImage item={product} /> : <div className="recipe-ing-placeholder">Mua ngoài</div>}
                    </div>

                    <div className="recipe-prod-info">
                      <div className="recipe-prod-name">{product ? product.product_name : ingredient.productName}</div>
                      <div className="recipe-prod-need">Cần: {ingredient.quantity}</div>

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
                        <div className="recipe-ing-unavail-note">Mua ngoài: Sàn Chay chưa bán sản phẩm này</div>
                      )}
                    </div>

                    {product && (
                      <div className="recipe-prod-action">
                        {qty === 0 ? (
                          <button type="button" className="recipe-buy-btn" onClick={() => setQty(ingredient.barcode, 1)}>
                            MUA
                          </button>
                        ) : (
                          <div className="recipe-qty-stepper" role="group" aria-label={`Số lượng ${product.product_name}`}>
                            <button type="button" onClick={() => setQty(ingredient.barcode, qty - 1)} aria-label="Giảm số lượng">
                              <Minus size={14} aria-hidden />
                            </button>
                            <span>{qty}</span>
                            <button
                              type="button"
                              onClick={() => setQty(ingredient.barcode, qty + 1)}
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

        {(blog.fresh.length > 0 || outside > 0) && (
          <section className="recipe-fresh-box">
            <div className="recipe-fresh-box-head">
              <h3>Mua ngoài: nguyên liệu tươi bạn tự chuẩn bị thêm</h3>
            </div>
            <div className="recipe-fresh-scroll">
              {blog.fresh.map((item) => (
                <span key={item} className="recipe-fresh-chip">
                  {item}
                </span>
              ))}
            </div>
          </section>
        )}
      </div>

      <div className="recipe-modal-foot">
        <button
          type="button"
          className="recipe-modal-submit"
          disabled={selectedRows.length === 0 || submitting}
          onClick={handleAddAllToCart}
        >
          <span>{submitting ? 'ĐANG THÊM VÀO GIỎ…' : `THÊM VÀO GIỎ (${vnd(totalAmount)})`}</span>
        </button>
      </div>
    </dialog>
  )
}
