import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useRecipes } from '../api/blog'
import { ALL_TAG, filterTags, type Recipe } from '../lib/recipePost'
import './Blog.css'
import { RecipeIngredientsModal } from './RecipeIngredientsModal'

/** Home section "HÔM NAY ĂN CHAY GÌ?": recipe posts from the blog API with a one-tap "Mua nguyên liệu".
 * Ported from the teammate's origin/frontend-fix 70a9789. Hidden when there are no recipe posts. */
export function TodayVeganRecipes() {
  const recipes = useRecipes()
  const [activeTag, setActiveTag] = useState(ALL_TAG)
  const [modalBlog, setModalBlog] = useState<Recipe | null>(null)

  const all = useMemo(() => recipes.data ?? [], [recipes.data])
  const tags = useMemo(() => filterTags(all), [all])
  const filteredBlogs = useMemo(
    () => (activeTag === ALL_TAG ? all : all.filter((blog) => blog.tags.includes(activeTag))),
    [all, activeTag],
  )

  if (!recipes.isSuccess || all.length === 0) return null

  return (
    <section className="bhx-recipes" aria-labelledby="bhx-recipes-title">
      <div className="bhx-recipes-head">
        <div className="bhx-recipes-titles">
          <h2 id="bhx-recipes-title">HÔM NAY ĂN CHAY GÌ?</h2>
          <p>Công thức dễ nấu cho người mới · Mua đủ nguyên liệu chỉ 1 chạm</p>
        </div>

        <div className="bhx-recipes-tabs" role="tablist" aria-label="Lọc món chay theo nhóm">
          {tags.map((tag) => (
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
          <article key={blog.slug} className="bhx-recipe-card">
            <Link to={`/blog/${blog.slug}`} className="bhx-recipe-media">
              {blog.cover && <img src={blog.cover} alt={blog.title} loading="lazy" />}
              <div className="bhx-recipe-overlay">
                <span className="bhx-recipe-name">{blog.title}</span>
              </div>
            </Link>
            <button type="button" className="bhx-recipe-buy" onClick={() => setModalBlog(blog)}>
              MUA NGUYÊN LIỆU
            </button>
          </article>
        ))}
      </div>

      <RecipeIngredientsModal blog={modalBlog} onClose={() => setModalBlog(null)} />
    </section>
  )
}
