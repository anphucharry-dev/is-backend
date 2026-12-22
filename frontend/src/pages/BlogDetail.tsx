import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  CheckCircle2,
  ChefHat,
  Clock,
  ExternalLink,
  Lightbulb,
  ShoppingBag,
  Sparkles,
  Users,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useRecipe, useRecipeProducts } from '../api/blog'
import { ApiError } from '../api/client'
import '../components/Blog.css'
import { RecipeIngredientsModal } from '../components/RecipeIngredientsModal'
import { ErrorState, Loading } from '../components/States'

function NotFoundPost() {
  return (
    <div className="blog-page">
      <div className="state">
        <h1>Không tìm thấy công thức</h1>
        <p className="muted">Bài viết này không tồn tại hoặc đường dẫn đã thay đổi.</p>
        <Link to="/blog" className="btn btn-primary">
          Quay lại Công thức chay
        </Link>
      </div>
    </div>
  )
}

/** /blog/:slug, one published post from the blog API. Ported from the teammate's origin/frontend-fix 70a9789. */
export function BlogDetail() {
  const { slug } = useParams<{ slug: string }>()
  const post = useRecipe(slug)
  const blog = post.data
  const products = useRecipeProducts(blog)
  const [modalOpen, setModalOpen] = useState(false)

  if (post.isLoading) return <Loading label="Đang tải công thức…" />
  if (post.isError) {
    if (post.error instanceof ApiError && post.error.status === 404) return <NotFoundPost />
    return <ErrorState error={post.error} retry={() => post.refetch()} />
  }
  if (!blog) return <NotFoundPost />

  const onSale = new Set((products.data ?? []).filter((row) => row.product).map((row) => row.ingredient.barcode))
  const buyLabel = `Mua nguyên liệu món này (${products.isSuccess ? onSale.size : blog.onPlatform.length} món trên sàn)`

  return (
    <div className="blog-page">
      <nav className="crumbs" aria-label="Đường dẫn">
        <Link to="/">Trang chủ</Link>
        <span aria-hidden>/</span>
        <Link to="/blog">Công thức chay</Link>
        <span aria-hidden>/</span>
        <span aria-current="page">{blog.title}</span>
      </nav>

      <article className="blog-detail">
        <div className="blog-detail-hero">
          {blog.cover && (
            <div className="blog-detail-cover">
              <img src={blog.cover} alt={blog.title} />
            </div>
          )}

          <div className="blog-detail-intro">
            {blog.tags.length > 0 && (
              <div className="blog-card-tags">
                {blog.tags.map((t) => (
                  <span key={t} className="blog-tag-pill">
                    {t}
                  </span>
                ))}
              </div>
            )}

            <h1>{blog.title}</h1>
            {blog.subtitle && <p className="blog-detail-subtitle">{blog.subtitle}</p>}

            {blog.isRecipe && (
              <div className="blog-detail-stats">
                <div className="blog-stat">
                  <Clock size={16} aria-hidden />
                  <div>
                    <small>Thời gian</small>
                    <b>{blog.cookTime}</b>
                  </div>
                </div>
                <div className="blog-stat">
                  <ChefHat size={16} aria-hidden />
                  <div>
                    <small>Độ khó</small>
                    <b>{blog.difficulty}</b>
                  </div>
                </div>
                <div className="blog-stat">
                  <Users size={16} aria-hidden />
                  <div>
                    <small>Khẩu phần</small>
                    <b>{blog.servings}</b>
                  </div>
                </div>
              </div>
            )}

            <p className="blog-detail-summary">{blog.summary}</p>

            <div className="blog-detail-cta-row">
              {blog.onPlatform.length > 0 && (
                <button type="button" className="blog-btn-primary blog-btn-lg" onClick={() => setModalOpen(true)}>
                  <ShoppingBag size={18} aria-hidden />
                  <span>{buyLabel}</span>
                </button>
              )}
              <Link to="/blog" className="blog-btn-outline">
                <ArrowLeft size={16} aria-hidden />
                <span>Xem món khác</span>
              </Link>
            </div>
          </div>
        </div>

        {!blog.isRecipe && (
          <section className="blog-box">
            {blog.paragraphs.map((p, idx) => (
              <p key={idx}>{p}</p>
            ))}
          </section>
        )}

        {blog.whyBeginner && (
          <div className="blog-detail-why">
            <Sparkles size={18} aria-hidden />
            <div>
              <h2>Vì sao hợp với người mới ăn chay?</h2>
              <p>{blog.whyBeginner}</p>
            </div>
          </div>
        )}

        {blog.note && (
          <div className="blog-detail-note" role="note">
            <AlertTriangle size={18} aria-hidden />
            <p>{blog.note}</p>
          </div>
        )}

        {blog.isRecipe && (
          <>
            <div className="blog-detail-grid">
              <section className="blog-box">
                <div className="blog-box-head">
                  <h2>Nguyên liệu cần chuẩn bị</h2>
                  {blog.onPlatform.length > 0 && (
                    <button type="button" className="blog-inline-buy" onClick={() => setModalOpen(true)}>
                      <ShoppingBag size={14} aria-hidden /> Mua nhanh trên sàn
                    </button>
                  )}
                </div>

                {blog.onPlatform.length > 0 && (
                  <>
                    <h3 className="blog-subhead">Có trên Sàn Chay</h3>
                    <ul className="blog-ing-ul">
                      {blog.onPlatform.map((ing) => {
                        const outside = products.isSuccess && !onSale.has(ing.barcode)
                        return (
                          <li key={ing.barcode}>
                            {outside ? (
                              <span className="blog-bullet" aria-hidden />
                            ) : (
                              <CheckCircle2 size={16} className="blog-ico-green" aria-hidden />
                            )}
                            <span>
                              <strong>{ing.productName}</strong> — {ing.quantity}
                              {outside && <em> (Mua ngoài: Sàn Chay chưa bán)</em>}
                            </span>
                          </li>
                        )
                      })}
                    </ul>
                  </>
                )}

                {blog.fresh.length > 0 && (
                  <>
                    <h3 className="blog-subhead">Mua ngoài: nguyên liệu tươi bạn tự chuẩn bị thêm</h3>
                    <ul className="blog-ing-ul blog-ing-ul--fresh">
                      {blog.fresh.map((item) => (
                        <li key={item}>
                          <span className="blog-bullet" aria-hidden />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </section>

              <section className="blog-box">
                <h2>Sơ chế nguyên liệu</h2>
                <ul className="blog-prep-ul">
                  {blog.prep.map((step, idx) => (
                    <li key={idx}>
                      <span className="blog-prep-num">{idx + 1}</span>
                      <span>{step}</span>
                    </li>
                  ))}
                </ul>
              </section>
            </div>

            <section className="blog-box">
              <h2>Các bước chế biến</h2>
              <ol className="blog-steps-ol">
                {blog.steps.map((step, idx) => (
                  <li key={idx} className="blog-step-item">
                    <div className="blog-step-badge">Bước {idx + 1}</div>
                    <div className="blog-step-content">
                      <h3>{step.title}</h3>
                      <p>{step.detail}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </section>

            <div className="blog-detail-grid">
              <section className="blog-box">
                <h2 className="blog-h2-icon">
                  <Lightbulb size={18} aria-hidden /> Mẹo nhỏ
                </h2>
                <ul className="blog-tips-ul">
                  {blog.tips.map((tip, idx) => (
                    <li key={idx}>{tip}</li>
                  ))}
                </ul>
              </section>

              <section className="blog-box">
                <h2 className="blog-h2-icon">
                  <Archive size={18} aria-hidden /> Thành phẩm &amp; Bảo quản
                </h2>
                <p>
                  <strong>Thành phẩm:</strong> {blog.result}
                </p>
                <p>
                  <strong>Bảo quản:</strong> {blog.storage}
                </p>
                {blog.source && (
                  <p className="blog-source">
                    Nguồn tham khảo:{' '}
                    <a href={blog.source.url} target="_blank" rel="noopener noreferrer">
                      {blog.source.name} <ExternalLink size={13} aria-hidden />
                    </a>
                  </p>
                )}
              </section>
            </div>
          </>
        )}

        {blog.onPlatform.length > 0 && (
          <div className="blog-detail-bottom-cta">
            <div>
              <h3>Sẵn sàng vào bếp nấu {blog.title}?</h3>
              <p>Thêm ngay các nguyên liệu khô &amp; gia vị chay vào giỏ hàng chỉ với 1 chạm.</p>
            </div>
            <button type="button" className="blog-btn-primary blog-btn-lg" onClick={() => setModalOpen(true)}>
              <ShoppingBag size={18} aria-hidden />
              <span>Mua nguyên liệu món này</span>
            </button>
          </div>
        )}
      </article>

      <RecipeIngredientsModal blog={modalOpen ? blog : null} onClose={() => setModalOpen(false)} />
    </div>
  )
}
