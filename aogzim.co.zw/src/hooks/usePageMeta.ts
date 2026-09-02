import { useEffect } from 'react'

type PageMeta = {
  title: string
  description?: string
  keywords?: string
}

function setMetaTag(name: string, content: string) {
  let tag = document.head.querySelector<HTMLMetaElement>(`meta[name="${name}"]`)

  if (!tag) {
    tag = document.createElement('meta')
    tag.name = name
    document.head.appendChild(tag)
  }

  tag.content = content
}

/** Keeps the per-page <title> and meta tags of the original static pages. */
export function usePageMeta({ title, description, keywords }: PageMeta) {
  useEffect(() => {
    document.title = title
    if (description) setMetaTag('description', description)
    if (keywords) setMetaTag('keywords', keywords)
  }, [title, description, keywords])
}
