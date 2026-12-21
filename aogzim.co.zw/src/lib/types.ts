export type Verse = {
  ordinal: number
  kind: 'verse' | 'chorus'
  label: string
  body: string
}

export type HymnSummary = {
  id: string
  collection: string
  number: string
  number_sort: number
  title: string
  language: string
  verse_count: number
}

export type HymnDetail = {
  id: string
  collection: string
  number: string
  title: string
  language: string
  verses: Verse[]
}

export type CorrectionKind =
  | 'typo'
  | 'wrong_word'
  | 'missing_line'
  | 'missing_verse'
  | 'other'

export type TesterSignupResult = {
  full_name: string
  email: string
  is_gmail: boolean
  warning: string | null
}
