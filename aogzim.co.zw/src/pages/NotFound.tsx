import { Link } from 'react-router-dom'
import ArrowBadge from '../components/ArrowBadge'
import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import { usePageMeta } from '../hooks/usePageMeta'

export default function NotFound() {
  usePageMeta({
    title: '404 Page Not Found - Assemblies of God Church Zimbabwe',
    description: 'The page you are looking for does not exist.',
  })

  return (
    <>
      <PageHeader
        title="Page Not Found"
        crumbs={[{ label: 'Home', to: '/' }]}
        current="404 Error" />

      <Reveal delay="0.1s" className="bs-container-xxl py-12">
        <div className="bs-container text-center">
          <div className="-mx-3 flex flex-wrap justify-center">
            <div className="w-full px-3 lg:w-1/2">
              <i className="bi bi-exclamation-triangle display-1 text-primary" />
              <h2 className="display-1">404</h2>
              <h2 className="h1 mb-6">Page Not Found</h2>
              <p className="mb-6">
                We're sorry, the page you have looked for does not exist in our
                website! Maybe go to our home page or try to use a search?
              </p>
              <Link className="btn btn-outline-primary py-2 px-4" to="/">
                Go Back To Home
                <ArrowBadge variant="primary" />
              </Link>
            </div>
          </div>
        </div>
      </Reveal>
    </>
  )
}
