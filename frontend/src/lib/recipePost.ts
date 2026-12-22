import type { BlogPostOut } from '../api/types'

/** A product the recipe uses that may be sold on Sàn Chay, found by its barcode in the catalog. */
export interface RecipeIngredient {
  productName: string
  quantity: string
  barcode: string
  /** How many to put in the cart by default. */
  buy: number
}

/** A blog post read back into recipe parts. blog_post has no columns for these, so the demo loader
 * (scripts/load_demo_data.py, recipe_markdown) writes them as fixed Markdown lines in `content`. */
export interface Recipe {
  slug: string
  title: string
  summary: string
  cover: string | null
  subtitle: string
  cookTime: string
  difficulty: string
  servings: string
  tags: string[]
  whyBeginner: string
  note: string
  onPlatform: RecipeIngredient[]
  fresh: string[]
  prep: string[]
  steps: { title: string; detail: string }[]
  tips: string[]
  result: string
  storage: string
  source: { name: string; url: string } | null
  /** False for an ordinary post: show `paragraphs` instead of the recipe layout. */
  isRecipe: boolean
  paragraphs: string[]
}

const KNOWN_TAGS = ['Dễ cho người mới', 'Món nước', 'Món khô', 'Nhanh gọn']
const ALL = 'Tất cả'
const INGREDIENT = /^- (.+?) — (.+) \(mã vạch (\d{8,14}), mua (\d+)\)$/
const SOURCE = /^\[(.+)\]\((https?:\/\/[^)\s]+)\)$/

const paragraphsOf = (lines: string[]) =>
  lines.join('\n').split(/\n{2,}/).map((p) => p.trim()).filter(Boolean)
const itemsOf = (lines: string[]) =>
  lines.map((l) => l.match(/^(?:- |\d+\. )(.*)$/)?.[1]?.trim()).filter((x): x is string => !!x)

export function parseRecipe(post: BlogPostOut): Recipe {
  const lines = post.content.replace(/\r\n?/g, '\n').split('\n')
  const head: string[] = []
  const sections = new Map<string, string[]>()
  let current: string[] = head
  for (const line of lines) {
    const h2 = line.match(/^## (.+)$/)
    if (h2) {
      current = []
      sections.set(h2[1].trim(), current)
    } else current.push(line)
  }
  const text = (name: string) => paragraphsOf(sections.get(name) ?? []).join('\n\n')
  const list = (name: string) => itemsOf(sections.get(name) ?? [])

  const facts = new Map<string, string>()
  for (const line of head) {
    const m = line.match(/^- ([^:]+): (.*)$/)
    if (m) facts.set(m[1].trim(), m[2].trim())
  }
  const subtitle = head.find((l) => /^_.+_$/.test(l.trim()))?.trim().slice(1, -1) ?? ''

  const onPlatform = (sections.get('Nguyên liệu có trên Sàn Chay') ?? []).flatMap((l) => {
    const m = l.trim().match(INGREDIENT)
    return m ? [{ productName: m[1], quantity: m[2], barcode: m[3], buy: Number(m[4]) }] : []
  })

  const steps: Recipe['steps'] = []
  for (const line of sections.get('Các bước chế biến') ?? []) {
    const h3 = line.match(/^### (.+)$/)
    if (h3) steps.push({ title: h3[1].trim(), detail: '' })
    else if (steps.length && line.trim()) {
      const last = steps[steps.length - 1]
      last.detail = last.detail ? `${last.detail}\n${line.trim()}` : line.trim()
    }
  }

  const sourceLine = (sections.get('Nguồn tham khảo') ?? []).map((l) => l.trim()).find((l) => SOURCE.test(l))
  const source = sourceLine ? { name: sourceLine.match(SOURCE)![1], url: sourceLine.match(SOURCE)![2] } : null
  const isRecipe = onPlatform.length > 0 || steps.length > 0

  return {
    slug: post.slug,
    title: post.title,
    summary: post.summary ?? '',
    cover: post.cover_image_url,
    subtitle,
    cookTime: facts.get('Thời gian') ?? '',
    difficulty: facts.get('Độ khó') ?? '',
    servings: facts.get('Khẩu phần') ?? '',
    tags: (facts.get('Nhãn') ?? '').split(';').map((t) => t.trim()).filter(Boolean),
    whyBeginner: text('Vì sao hợp với người mới ăn chay?'),
    note: text('Lưu ý'),
    onPlatform,
    fresh: list('Nguyên liệu tươi'),
    prep: list('Sơ chế'),
    steps,
    tips: list('Mẹo nhỏ'),
    result: text('Thành phẩm'),
    storage: text('Bảo quản'),
    source,
    isRecipe,
    paragraphs: isRecipe ? [] : paragraphsOf(lines),
  }
}

/** Filter buttons: "Tất cả", the usual groups in their usual order, then any other tag the posts use. */
export function filterTags(recipes: Recipe[]): string[] {
  const used = new Set(recipes.flatMap((r) => r.tags))
  const extra = [...used].filter((t) => !KNOWN_TAGS.includes(t))
  return [ALL, ...KNOWN_TAGS.filter((t) => used.has(t)), ...extra]
}

export const ALL_TAG = ALL
