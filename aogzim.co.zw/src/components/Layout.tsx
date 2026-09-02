import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import BackToTop from './BackToTop'
import Footer from './Footer'
import Navbar from './Navbar'
import Spinner from './Spinner'

/** Jump back to the top whenever a new page is opened. */
function ScrollToTop() {
  const { pathname } = useLocation()

  useEffect(() => {
    window.scrollTo({ top: 0 })
  }, [pathname])

  return null
}

export default function Layout() {
  return (
    <>
      <Spinner />
      <ScrollToTop />
      <Navbar />
      <Outlet />
      <Footer />
      <BackToTop />
    </>
  )
}
