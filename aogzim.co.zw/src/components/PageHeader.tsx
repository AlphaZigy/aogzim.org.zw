import { Link } from 'react-router-dom'
import Reveal from './Reveal'

export type Crumb = {
  label: string
  to?: string
}

type PageHeaderProps = {
  title: string
  crumbs: Crumb[]
  /** The final, non-linked crumb. */
  current: string
}

export default function PageHeader({ title, crumbs, current }: PageHeaderProps) {
  return (
    <Reveal animation="fadeIn" delay="0.1s" className="page-header mb-12 w-full px-3">
      <div className="bs-container text-center">
        <h1 className="display-4 animated slideInDown mb-6 text-white">
          {title}
        </h1>
        <nav aria-label="breadcrumb">
          <ol className="breadcrumb mb-0 justify-center">
            {crumbs.map((crumb) => (
              <li key={crumb.label} className="breadcrumb-item">
                {crumb.to ? (
                  <Link className="text-white hover:text-white" to={crumb.to}>
                    {crumb.label}
                  </Link>
                ) : (
                  <a className="text-white hover:text-white" href="#">
                    {crumb.label}
                  </a>
                )}
              </li>
            ))}
            <li className="breadcrumb-item text-primary" aria-current="page">
              {current}
            </li>
          </ol>
        </nav>
      </div>
    </Reveal>
  )
}
