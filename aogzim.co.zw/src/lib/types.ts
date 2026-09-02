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

export type EventSummary = {
  slug: string
  title: string
  subtitle: string
  venue: string
  starts_on: string | null
  ends_on: string | null
  status: 'open' | 'closed'
  registration_open: boolean
  closed_reason: string
  banner_image: string | null
}

export type EventDetail = EventSummary & {
  description: string
  fee_note: string
  asks: {
    accommodation: boolean
    travel_dates: boolean
    dietary: boolean
    medical: boolean
    emergency_contact: boolean
  }
}

export type RegistrationStatus = {
  reference: string
  full_name: string
  event: string
  event_slug: string
  status: 'pending' | 'confirmed' | 'checked_in' | 'cancelled'
  status_display: string
  created_at: string
}

export type TesterSignupResult = {
  full_name: string
  email: string
  is_gmail: boolean
  warning: string | null
}
