import { Cookie, CupSoda, Droplet, Leaf, Package, Soup, Sprout, type LucideProps } from 'lucide-react'

const ICONS: [RegExp, typeof Leaf][] = [
  [/gia vị|nước chấm/i, Droplet],
  [/ăn liền/i, Soup],
  [/đồ hộp/i, Package],
  [/đạm|khô/i, Sprout],
  [/uống/i, CupSoda],
  [/bánh|vặt/i, Cookie],
]

export function CategoryIcon({ name, ...props }: { name: string } & LucideProps) {
  const Icon = ICONS.find(([re]) => re.test(name))?.[1] ?? Leaf
  return <Icon aria-hidden {...props} />
}
