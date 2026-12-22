import { BookOpen, ChefHat, Clock, ShoppingBag, Users } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useRecipes } from '../api/blog'
import '../components/Blog.css'
import { RecipeIngredientsModal } from '../components/RecipeIngredientsModal'
import { Empty, ErrorState, Loading } from '../components/States'
import { ALL_TAG, filterTags, type Recipe } from '../lib/recipePost'

/** /blog: every published recipe post. Ported from the teammate's origin/frontend-fix 70a9789. */
export function BlogList() {
  const recipes = useRecipes()
  const [activeTag, setActiveTag] = useState(ALL_TAG)
  const [modalBlog, setModalBlog] = useState<Recipe | null>(null)

  const all = useMemo(() => recipes.data ?? [], [recipes.data])
  const tags = useMemo(() => filterTags(all), [all])
  const filteredBlogs = useMemo(
    () => (activeTag === ALL_TAG ? all : all.filter((blog) => blog.tags.includes(activeTag))),
    [all, activeTag],
  )

  return (
    <div className="blog-page">
      <div className="blog-hero">
        <div className="blog-hero-badge">
          <BookOpen size={16} aria-hidden />
          <span>Bếp Sàn Chay</span>
        </div>
        <h1>Công thức món chay &amp; Mua nguyên liệu 1 chạm</h1>
        <p>
          {all.length > 0 ? `${all.length} công thức chay dễ nấu tại nhà.` : 'Công thức chay dễ nấu tại nhà.'} Chọn món bạn
          thích, xem hướng dẫn từng bước hoặc bấm <strong>Mua nguyên liệu</strong> để thêm đủ gia vị, đồ khô có trên Sàn Chay
          vào giỏ chỉ trong 1 lần chạm.
        </p>

        {all.length > 0 && (
          <div className="blog-filters" role="tablist" aria-label="Lọc công thức theo nhóm món">
            {tags.map((tag) => (
              <button
                key={tag}
                type="button"
                role="tab"
                aria-selected={activeTag === tag}
                className={`blog-filter-btn${activeTag === tag ? ' is-active' : ''}`}
                onClick={() => setActiveTag(tag)}
              >
                {tag}
              </button>
            ))}
          </div>
        )}
      </div>

      {recipes.isLoading && <Loading label="Đang tải công thức…" />}
      {recipes.isError && <ErrorState error={recipes.error} retry={() => recipes.refetch()} />}
      {recipes.isSuccess && all.length === 0 && <Empty title="Chưa có công thức nào">Bài viết mới sẽ hiện ở đây khi được xuất bản.</Empty>}

      <div className="blog-grid">
        {filteredBlogs.map((blog) => (
          <article key={blog.slug} className="blog-card">
            <Link to={`/blog/${blog.slug}`} className="blog-card-cover-link">
              <div className="blog-card-cover">
                {blog.cover && <img src={blog.cover} alt={blog.title} loading="lazy" />}
                {blog.difficulty && <span className="blog-card-diff">{blog.difficulty}</span>}
              </div>
            </Link>

            <div className="blog-card-body">
              <div className="blog-card-meta">
                {blog.cookTime && (
                  <span>
                    <Clock size={14} aria-hidden /> {blog.cookTime}
                  </span>
                )}
                {blog.difficulty && (
                  <span>
                    <ChefHat size={14} aria-hidden /> {blog.difficulty}
                  </span>
                )}
                {blog.servings && (
                  <span>
                    <Users size={14} aria-hidden /> {blog.servings}
                  </span>
                )}
              </div>

              <h2 className="blog-card-title">
                <Link to={`/blog/${blog.slug}`}>{blog.title}</Link>
              </h2>
              {blog.subtitle && <p className="blog-card-subtitle">{blog.subtitle}</p>}
              <p className="blog-card-summary">{blog.summary}</p>

              <div className="blog-card-tags">
                {blog.tags.map((t) => (
                  <span key={t} className="blog-tag-pill">
                    {t}
                  </span>
                ))}
                {blog.onPlatform.length > 0 && (
                  <span className="blog-tag-pill blog-tag-pill--count">{blog.onPlatform.length} nguyên liệu trên sàn</span>
                )}
              </div>

              <div className="blog-card-actions">
                <Link to={`/blog/${blog.slug}`} className="blog-btn-outline">
                  Xem công thức
                </Link>
                {blog.onPlatform.length > 0 && (
                  <button type="button" className="blog-btn-primary" onClick={() => setModalBlog(blog)}>
                    <ShoppingBag size={16} aria-hidden />
                    <span>Mua nguyên liệu</span>
                  </button>
                )}
              </div>
            </div>
          </article>
        ))}
      </div>

      <RecipeIngredientsModal blog={modalBlog} onClose={() => setModalBlog(null)} />
    </div>
  )
}
