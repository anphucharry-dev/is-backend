import { BookOpen, Clock, ChefHat, ShoppingBag, Users } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { RecipeIngredientsModal } from '../components/RecipeIngredientsModal'
import {
  BLOG_FILTER_TAGS,
  VEGETARIAN_BLOGS,
  type BlogTag,
  type VegetarianBlog,
} from '../constants/vegetarianBlogs'

export function BlogList() {
  const [activeTag, setActiveTag] = useState<BlogTag>('Tất cả')
  const [modalBlog, setModalBlog] = useState<VegetarianBlog | null>(null)

  const filteredBlogs = useMemo(() => {
    if (activeTag === 'Tất cả') return VEGETARIAN_BLOGS
    return VEGETARIAN_BLOGS.filter((blog) => blog.tags.includes(activeTag))
  }, [activeTag])

  return (
    <div className="blog-page">
      <div className="blog-hero">
        <div className="blog-hero-badge">
          <BookOpen size={16} aria-hidden />
          <span>Bếp Sàn Chay</span>
        </div>
        <h1>Công thức món chay &amp; Mua nguyên liệu 1 chạm</h1>
        <p>
          8 công thức chay dễ nấu tại nhà. Chọn món bạn thích, xem hướng dẫn từng bước hoặc bấm{' '}
          <strong>Mua nguyên liệu</strong> để thêm đủ gia vị, đồ khô có trên Sàn Chay vào giỏ chỉ
          trong 1 lần chạm.
        </p>

        <div className="blog-filters" role="tablist" aria-label="Lọc công thức theo nhóm món">
          {BLOG_FILTER_TAGS.map((tag) => (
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
      </div>

      <div className="blog-grid">
        {filteredBlogs.map((blog) => (
          <article key={blog.id} className="blog-card">
            <Link to={`/blog/${blog.slug}`} className="blog-card-cover-link">
              <div className="blog-card-cover">
                <img src={blog.coverImage} alt={blog.title} loading="lazy" />
                <span className="blog-card-diff">{blog.difficulty}</span>
              </div>
            </Link>

            <div className="blog-card-body">
              <div className="blog-card-meta">
                <span>
                  <Clock size={14} aria-hidden /> {blog.cookTime}
                </span>
                <span>
                  <ChefHat size={14} aria-hidden /> {blog.difficulty}
                </span>
                <span>
                  <Users size={14} aria-hidden /> {blog.servings}
                </span>
              </div>

              <h2 className="blog-card-title">
                <Link to={`/blog/${blog.slug}`}>{blog.title}</Link>
              </h2>
              <p className="blog-card-subtitle">{blog.subtitle}</p>
              <p className="blog-card-summary">{blog.summary}</p>

              <div className="blog-card-tags">
                {blog.tags.map((t) => (
                  <span key={t} className="blog-tag-pill">
                    {t}
                  </span>
                ))}
                <span className="blog-tag-pill blog-tag-pill--count">
                  {blog.onPlatformIngredients.length} nguyên liệu trên sàn
                </span>
              </div>

              <div className="blog-card-actions">
                <Link to={`/blog/${blog.slug}`} className="blog-btn-outline">
                  Xem công thức
                </Link>
                <button
                  type="button"
                  className="blog-btn-primary"
                  onClick={() => setModalBlog(blog)}
                >
                  <ShoppingBag size={16} aria-hidden />
                  <span>Mua nguyên liệu</span>
                </button>
              </div>
            </div>
          </article>
        ))}
      </div>

      <RecipeIngredientsModal blog={modalBlog} onClose={() => setModalBlog(null)} />
    </div>
  )
}
