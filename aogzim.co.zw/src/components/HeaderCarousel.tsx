import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import ArrowBadge from './ArrowBadge'

type Slide = {
  image: string
  title: string
  text: string
  cta: { label: string; to: string }
}

const SLIDES: Slide[] = [
  {
    image: '/img/carousel-1.jpg',
    title: 'Welcome to Assemblies of God Church Zimbabwe',
    text: "Transforming lives through the power of God's love since 1959. Join our growing family of believers across Zimbabwe.",
    cta: { label: 'Learn More', to: '/about' },
  },
  {
    image: '/img/carousel-2.jpg',
    title: "Experience God's Love & Power",
    text: "Come and experience the transforming power of the Holy Spirit. All are welcome in God's house of prayer and worship.",
    cta: { label: 'Visit Us', to: '/contact' },
  },
]

const INTERVAL = 5000

export default function HeaderCarousel() {
  const [index, setIndex] = useState(0)

  const next = useCallback(
    () => setIndex((current) => (current + 1) % SLIDES.length),
    [],
  )
  const previous = useCallback(
    () => setIndex((current) => (current - 1 + SLIDES.length) % SLIDES.length),
    [],
  )

  useEffect(() => {
    const timer = window.setInterval(next, INTERVAL)
    return () => window.clearInterval(timer)
  }, [next, index])

  return (
    <div className="mb-12 w-full p-0">
      <div className="relative">
        <div className="relative w-full overflow-hidden">
          {SLIDES.map((slide, slideIndex) => (
            /*
             * Only the active slide sits in the flow, so the carousel takes the
             * height of the image on show — the rest are stacked on top of it
             * and slide in from the side, as the Bootstrap carousel did.
             */
            <div
              key={slide.image}
              className={`carousel-slide w-full transition-transform duration-[600ms] ease-in-out ${
                slideIndex === index ? 'relative' : 'absolute top-0 left-0'
              }`}
              style={{ transform: `translateX(${(slideIndex - index) * 100}%)` }}
              aria-hidden={slideIndex !== index}>
              {/* block, so the slide has no inline descender gap under the image */}
              <img className="block w-full" src={slide.image} alt="" />
              <div className="carousel-caption">
                <div className="bs-container">
                  <div className="-mx-3 flex flex-wrap justify-center">
                    <div className="w-full px-3 pt-12 lg:w-7/12">
                      <h2 className="display-4 animated slideInDown mb-4 text-white">
                        {slide.title}
                      </h2>
                      <p className="animated slideInDown mb-12 text-[1.25rem] text-white/50">
                        {slide.text}
                      </p>
                      <Link
                        className="btn btn-primary animated slideInDown py-2 px-4"
                        to={slide.cta.to}>
                        {slide.cta.label}
                        <ArrowBadge />
                      </Link>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>

        <button
          className="carousel-control-prev"
          type="button"
          onClick={previous}>
          <span className="carousel-control-prev-icon" aria-hidden="true" />
          <span className="sr-only">Previous</span>
        </button>
        <button className="carousel-control-next" type="button" onClick={next}>
          <span className="carousel-control-next-icon" aria-hidden="true" />
          <span className="sr-only">Next</span>
        </button>
      </div>
    </div>
  )
}
