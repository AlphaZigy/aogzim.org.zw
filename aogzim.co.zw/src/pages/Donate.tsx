import { Fragment } from 'react'
import ArrowBadge from '../components/ArrowBadge'
import PageHeader from '../components/PageHeader'
import Reveal from '../components/Reveal'
import { usePageMeta } from '../hooks/usePageMeta'

const AMOUNTS = ['$10', '$20', '$30']

export default function Donate() {
  usePageMeta({
    title: 'Donate - Assemblies of God Church Zimbabwe',
    description:
      "Support the work of Assemblies of God Church Zimbabwe with an online gift.",
  })

  return (
    <>
      <PageHeader
        title="Donate"
        crumbs={[{ label: 'Home', to: '/' }, { label: 'Pages' }]}
        current="Donate" />

      <div className="w-full px-3 py-12">
        <div className="bs-container">
          <div className="-mx-6 -mt-12 flex flex-wrap items-center">
            <Reveal
              animation="fadeIn"
              delay="0.1s"
              className="mt-12 w-full px-6 lg:w-1/2">
              <div className="mb-4 inline-block rounded-[50rem] bg-secondary px-4 py-1 text-primary">
                Donate Now
              </div>
              <h2 className="display-6 mb-12">
                Thanks For The Results Achieved With You
              </h2>
              <p className="mb-0">
                Tempor erat elitr rebum at clita. Diam dolor diam ipsum sit.
                Aliqu diam amet diam et eos. Clita erat ipsum et lorem et sit,
                sed stet lorem sit clita duo justo magna dolore erat amet
              </p>
            </Reveal>

            <Reveal
              animation="fadeIn"
              delay="0.5s"
              className="mt-12 w-full px-6 lg:w-1/2">
              <div className="h-full bg-secondary p-12">
                <form onSubmit={(event) => event.preventDefault()}>
                  <div className="-mx-2 -mt-4 flex flex-wrap">
                    <div className="mt-4 w-full px-2">
                      <div className="form-floating">
                        <input
                          type="text"
                          className="form-control border-0 bg-light"
                          id="donate-page-name"
                          placeholder="Your Name" />
                        <label htmlFor="donate-page-name">Your Name</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <div className="form-floating">
                        <input
                          type="email"
                          className="form-control border-0 bg-light"
                          id="donate-page-email"
                          placeholder="Your Email" />
                        <label htmlFor="donate-page-email">Your Email</label>
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <div className="btn-group">
                        {AMOUNTS.map((amount, index) => (
                          <Fragment key={amount}>
                            <input
                              type="radio"
                              className="btn-check"
                              name="donation"
                              id={`donate-amount-${index}`}
                              defaultChecked={index === 0} />
                            <label
                              className="btn btn-light py-4"
                              htmlFor={`donate-amount-${index}`}>
                              {amount}
                            </label>
                          </Fragment>
                        ))}
                      </div>
                    </div>
                    <div className="mt-4 w-full px-2">
                      <button
                        type="submit"
                        className="btn btn-primary h-[60px] px-12">
                        Donate Now
                        <ArrowBadge />
                      </button>
                    </div>
                  </div>
                </form>
              </div>
            </Reveal>
          </div>
        </div>
      </div>
    </>
  )
}
