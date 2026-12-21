import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import About from './pages/About'
import Contact from './pages/Contact'
import Donate from './pages/Donate'
import Executive from './pages/Executive'
import Home from './pages/Home'
import Ministries from './pages/Ministries'
import NotFound from './pages/NotFound'
import Sitemap from './pages/Sitemap'
import EventsRedirect from './pages/events/EventsRedirect'
import Corrections from './pages/hymnal/Corrections'
import HymnCorrect from './pages/hymnal/HymnCorrect'
import HymnalHome from './pages/hymnal/HymnalHome'
import TesterSignup from './pages/hymnal/TesterSignup'

/** Old static file names keep working so existing links and bookmarks resolve. */
const LEGACY_REDIRECTS: Record<string, string> = {
  '/index.html': '/',
  '/about.html': '/about',
  '/ministries.html': '/ministries',
  '/service.html': '/ministries',
  '/executive.html': '/executive',
  '/contact.html': '/contact',
  '/donate.html': '/donate',
  '/sitemap.html': '/sitemap',
  '/404.html': '/404',
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Home />} />
          <Route path="/about" element={<About />} />
          <Route path="/ministries" element={<Ministries />} />
          <Route path="/executive" element={<Executive />} />
          <Route path="/contact" element={<Contact />} />
          <Route path="/donate" element={<Donate />} />
          <Route path="/sitemap" element={<Sitemap />} />

          {/* The hymnal app */}
          <Route path="/hymnal" element={<HymnalHome />} />
          <Route path="/hymnal/testers" element={<TesterSignup />} />
          <Route path="/hymnal/corrections" element={<Corrections />} />
          <Route
            path="/hymnal/corrections/:collection/:number"
            element={<HymnCorrect />} />

          {/* Events live on their own deployment now. Anything under
              /events is forwarded there with its path intact, so an old
              bookmark or a printed URL still reaches the right page. */}
          <Route path="/events/*" element={<EventsRedirect />} />

          {Object.entries(LEGACY_REDIRECTS).map(([from, to]) => (
            <Route key={from} path={from} element={<Navigate to={to} replace />} />
          ))}

          <Route path="/404" element={<NotFound />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
