import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  BLOG_FILTER_TAGS,
  VEGETARIAN_BLOGS,
  type BlogTag,
  type VegetarianBlog,
} from '../constants/vegetarianBlogs'
import { RecipeIngredientsModal } from './RecipeIngredientsModal'

export function TodayVeganRecipes() {
  const [activeTag, setActiveTag] = useState<BlogTag>('Tất cả')
  const [modalBlog, setModalBlog] = useState<VegetarianBlog | null>(null)

  const filteredBlogs = useMemo(() => {
    if (activeTag === 'Tất cả') return VEGETARIAN_BLOGS
    return VEGETARIAN_BLOGS.filter((blog) => blog.tags.includes(activeTag))
  }, [activeTag])

  return (
    <section className="bhx-recipes" aria-labelledby="bhx-recipes-title">
      <div className="bhx-recipes-head">
        <div className="bhx-recipes-titles">
          <h2 id="bhx-recipes-title">HÔM NAY ĂN CHAY GÌ?</h2>
          <p>Công thức dễ nấu cho người mới · Mua đủ nguyên liệu chỉ 1 chạm</p>
        </div>

        <div className="bhx-recipes-tabs" role="tablist" aria-label="Lọc món chay theo nhóm">
          {BLOG_FILTER_TAGS.map((tag) => (
            <button
              key={tag}
              type="button"
              role="tab"
              aria-selected={activeTag === tag}
              className={`bhx-tab-btn${activeTag === tag ? ' is-active' : ''}`}
              onClick={() => setActiveTag(tag)}
            >
              {tag}
            </button>
          ))}
        </div>
      </div>

      <div className="bhx-recipes-grid">
        {filteredBlogs.map((blog) => (
          <article key={blog.id} className="bhx-recipe-card">
            <Link to={`/blog/${blog.slug}`} className="bhx-recipe-media">
              <img src={blog.coverImage} alt={blog.title} loading="lazy" />
              <div className="bhx-recipe-overlay">
                <span className="bhx-recipe-name">{blog.title}</span>
              </div>
            </Link>
            <button
              type="button"
              className="bhx-recipe-buy"
              onClick={() => setModalBlog(blog)}
            >
              MUA NGUYÊN LIỆU
            </button>
          </article>
        ))}
      </div>

      <RecipeIngredientsModal blog={modalBlog} onClose={() => setModalBlog(null)} />
    </section>
  )
}
