import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Loading, LoadError } from '../../components/FormStatus'
import PageHeader from '../../components/PageHeader'
import Reveal from '../../components/Reveal'
import SectionHeading from '../../components/SectionHeading'
import { useApi } from '../../hooks/useApi'
import { usePageMeta } from '../../hooks/usePageMeta'
import type { HymnSummary } from '../../lib/types'

const COLLECTIONS = [
  { id: 'all', label: 'All' },
  { id: 'aog-hymnal', label: 'Hymns' },
  { id: 'mission-songs', label: 'Mission songs' },
]

/**
 * Folds accents so a query typed on a plain phone keyboard still matches the
 * accented titles — the same courtesy the app's own search extends.
 */
function fold(text: string) {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
}

export default function Corrections() {
  usePageMeta({
    title: 'Correct a Hymn - Assemblies of God Church Zimbabwe',
    description:
      'Browse the AOG Zimbabwe hymnal and help us fix the words. Open a hymn, correct the verse that is wrong, and send it to us.',
  })

  const { data, loading, error, retry } = useApi<HymnSummary[]>('/hymnal/hymns/')
  const [query, setQuery] = useState('')
  const [collection, setCollection] = useState('all')

  const results = useMemo(() => {
    if (!data) return []
    const needle = fold(query.trim())
    return data
      .filter((hymn) => collection === 'all' || hymn.collection === collection)
      .filter(
        (hymn) =>
          !needle ||
          hymn.number.startsWith(needle) ||
          fold(hymn.title).includes(needle),
      )
  }, [data, query, collection])

  return (
    <>
      <PageHeader
        title="Correct a Hymn"
        crumbs={[
          { label: 'Home', to: '/' },
          { label: 'AOG Hymns', to: '/hymnal' },
        ]}
        current="Corrections" />

      <div className="bs-container-xxl py-12">
        <div className="bs-container">
          <SectionHeading
            badge="Help Us Get It Right"
            title="Find the Hymn You Want to Fix"
            maxWidth={620}>
            <p>
              Every hymn here was typed out of the printed book, so some words came
              through wrong. Open the one you know, click the verse that needs
              fixing, and send us the correct wording. A person checks every
              suggestion before anything changes.
            </p>
          </SectionHeading>

          {/* Search */}
          <Reveal delay="0.1s" className="mx-auto mb-12" style={{ maxWidth: '700px' }}>
            <div className="form-floating mb-4">
              <input
                id="hymn-search"
                type="search"
                className="form-control bg-light"
                placeholder="Search"
                value={query}
                onChange={(event) => setQuery(event.target.value)} />
              <label htmlFor="hymn-search">Search by number or title</label>
            </div>
            <div className="flex flex-wrap justify-center gap-2">
              {COLLECTIONS.map((option) => (
                <button
                  key={option.id}
                  type="button"
                  onClick={() => setCollection(option.id)}
                  aria-pressed={collection === option.id}
                  className={`btn px-4 ${
                    collection === option.id ? 'btn-primary' : 'btn-outline-primary'
                  }`}>
                  {option.label}
                </button>
              ))}
            </div>
          </Reveal>

          {loading && <Loading label="Loading the hymnal…" />}
          {error && <LoadError message={error.message} onRetry={retry} />}

          {data && (
            <>
              <p className="mb-6 text-center">
                {results.length === 0
                  ? 'No hymn matches that.'
                  : `${results.length} of ${data.length} hymns`}
              </p>

              <div className="-mx-3 -mt-6 flex flex-wrap">
                {results.map((hymn) => (
                  <div
                    key={hymn.id}
                    className="mt-6 w-full px-3 md:w-1/2 lg:w-1/3">
                    <Link
                      to={`/hymnal/corrections/${hymn.collection}/${hymn.number}`}
                      className="flex h-full items-center rounded-[6px] bg-light p-4 no-underline transition-all duration-500 hover:bg-secondary">
                      <span className="btn-lg-square mr-4 shrink-0 rounded-[6px] bg-primary font-heading text-[1.25rem] font-bold text-white">
                        {hymn.number}
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate font-heading font-semibold text-dark">
                          {hymn.title}
                        </span>
                        <small>
                          {hymn.verse_count}{' '}
                          {hymn.verse_count === 1 ? 'verse' : 'verses'}
                          {hymn.collection === 'mission-songs' && ' · mission song'}
                        </small>
                      </span>
                    </Link>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </>
  )
}
