/**
 * Routing, and the gate in front of it.
 *
 * Three zones, and the split is the point:
 *
 *   /               what is on — the events themselves, no account
 *   /events…        one event, and registering for it
 *   /join/:token    a staff member accepting their invitation
 *   /manage…        staff, signed in, permission-gated
 *
 * `RequireAuth` stands in front of `/manage` only. Section 4.1 says members
 * need no organiser account, so putting the whole application behind sign-in
 * would lock out the people it is mostly for.
 *
 * The organiser screens are also a separate download — see `lazy` below.
 */

import { Suspense, lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'

import EventPage from './pages/public/EventPage'
import Home from './pages/Home'
import PaymentReturn from './pages/public/PaymentReturn'
import RegisterPage from './pages/public/RegisterPage'
import SignIn from './pages/SignIn'
import StatusCheck from './pages/public/StatusCheck'
import { AuthProvider, useAuth } from './lib/auth'
import { Spinner } from './components/ui'
import { UpdateBanner } from './components/pwa'

/*
  The organiser side is fetched separately.

  Most people who open this are members, on a phone, on a connection at a
  venue — and they never see a pricing grid or a payments table. Shipping
  those to them costs a third of the bundle for screens they will not open.
  Anyone signing in pays for it once, on a screen where a moment's wait is
  expected anyway.
*/
const AppShell = lazy(() => import('./components/AppShell'))
const Guarded = lazy(() =>
  import('./components/AppShell').then((module) => ({ default: module.Guarded })),
)
const Dashboard = lazy(() => import('./pages/Dashboard'))
const EventsList = lazy(() => import('./pages/manage/EventsList'))
const NewEvent = lazy(() => import('./pages/manage/NewEvent'))
const EventHome = lazy(() => import('./pages/manage/EventHome'))
const EventEditor = lazy(() => import('./pages/manage/EventEditor'))
const DeskRegister = lazy(() => import('./pages/manage/DeskRegister'))
const Registrations = lazy(() => import('./pages/manage/Registrations'))
const RegistrationsPicker = lazy(() =>
  import('./pages/manage/Registrations').then((module) => ({
    default: module.RegistrationsPicker,
  })),
)
const Payments = lazy(() => import('./pages/manage/Payments'))
const Analytics = lazy(() => import('./pages/manage/Analytics'))
const People = lazy(() => import('./pages/manage/People'))
const Ministries = lazy(() => import('./pages/manage/Ministries'))
const Contacts = lazy(() => import('./pages/manage/Contacts'))
// Opened once per staff member, ever: not worth a byte of the members' bundle.
const Join = lazy(() => import('./pages/Join'))
const Profile = lazy(() => import('./pages/manage/Profile'))
const PaymentsPicker = lazy(() =>
  import('./pages/manage/Payments').then((module) => ({ default: module.PaymentsPicker })),
)
// The camera library is only fetched by someone opening the gate.
const CheckIn = lazy(() => import('./pages/manage/CheckIn'))
const CheckInPicker = lazy(() =>
  import('./pages/manage/CheckIn').then((module) => ({ default: module.CheckInPicker })),
)
const Attendance = lazy(() => import('./pages/manage/Attendance'))
const Books = lazy(() => import('./pages/manage/books/Books'))
const BooksPicker = lazy(() =>
  import('./pages/manage/books/Books').then((module) => ({ default: module.BooksPicker })),
)
const Badges = lazy(() => import('./pages/manage/Badges'))
const Logistics = lazy(() => import('./pages/manage/logistics/Logistics'))
const Programme = lazy(() => import('./pages/manage/programme/Programme'))

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Suspense fallback={<Loading label="Loading" />}>
          <Routes>
            {/* --- public ---------------------------------------------- */}
            {/* Not lazy: this is the first paint for almost everyone. */}
            <Route path="/" element={<Home />} />

            {/*
              The website redirects aogzim.org.zw/events/* to this deployment
              path-for-path, so /events has to keep answering even though the
              listing it used to show now lives at the root.
            */}
            <Route path="/events" element={<Navigate to="/" replace />} />
            <Route path="/events/:slug" element={<EventPage />} />
            <Route path="/events/:slug/register" element={<RegisterPage />} />
            <Route path="/status" element={<StatusCheck />} />
            <Route path="/pay/return" element={<PaymentReturn />} />

            <Route path="/join/:token" element={<Join />} />

            <Route
              path="/sign-in"
              element={
                <SignedOutOnly>
                  <SignIn />
                </SignedOutOnly>
              }
            />

            {/* --- organiser -------------------------------------------- */}
            <Route
              path="/manage"
              element={
                <RequireAuth>
                  <AppShell />
                </RequireAuth>
              }
            >
              <Route index element={<Dashboard />} />
              <Route
                path="events"
                element={
                  <Guarded permission="events.view">
                    <EventsList />
                  </Guarded>
                }
              />
              <Route
                path="events/new"
                element={
                  <Guarded permission="events.create">
                    <NewEvent />
                  </Guarded>
                }
              />
              <Route
                path="events/:id"
                element={
                  <Guarded permission="events.view">
                    <EventHome />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/settings"
                element={
                  <Guarded permission="events.view">
                    <EventEditor />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/register"
                element={
                  <Guarded permission="registrations.create">
                    <DeskRegister />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/registrations"
                element={
                  <Guarded permission="registrations.view">
                    <Registrations />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/payments"
                element={
                  <Guarded permission="payments.view">
                    <Payments />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/dashboard"
                element={
                  <Guarded permission="reports.view">
                    <Analytics />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/check-in"
                element={
                  <Guarded permission="checkin.scan">
                    <CheckIn />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/attendance"
                element={
                  <Guarded permission="checkin.view">
                    <Attendance />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/badges"
                element={
                  <Guarded permission="registrations.view">
                    <Badges />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/books"
                element={
                  <Guarded permission="finance.view">
                    <Books />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/logistics"
                element={
                  <Guarded permission="logistics.view">
                    <Logistics />
                  </Guarded>
                }
              />
              <Route
                path="events/:id/programme"
                element={
                  <Guarded permission="programme.view">
                    <Programme />
                  </Guarded>
                }
              />
              <Route
                path="books"
                element={
                  <Guarded permission="finance.view">
                    <BooksPicker />
                  </Guarded>
                }
              />
              <Route
                path="check-in"
                element={
                  <Guarded permission="checkin.scan">
                    <CheckInPicker />
                  </Guarded>
                }
              />
              <Route
                path="registrations"
                element={
                  <Guarded permission="registrations.view">
                    <RegistrationsPicker />
                  </Guarded>
                }
              />
              <Route
                path="payments"
                element={
                  <Guarded permission="payments.view">
                    <PaymentsPicker />
                  </Guarded>
                }
              />
              <Route
                path="people"
                element={
                  <Guarded permission="users.view">
                    <People />
                  </Guarded>
                }
              />
              <Route
                path="contacts"
                element={
                  <Guarded permission="directory.view">
                    <Contacts />
                  </Guarded>
                }
              />
              <Route
                path="ministries"
                element={
                  <Guarded permission="org.manage">
                    <Ministries />
                  </Guarded>
                }
              />
              {/* Not guarded: everybody signed in has an account, and the one
                  screen that tells them what their role permits must not
                  itself require a permission. */}
              <Route path="profile" element={<Profile />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>

        <UpdateBanner />
      </AuthProvider>
    </BrowserRouter>
  )
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  const location = useLocation()

  if (!ready) return <Loading label="Checking your session" />
  if (!user) {
    // Remembering where they were going means a bookmarked event editor still
    // opens on that event after signing in.
    return <Navigate to="/sign-in" replace state={{ from: location.pathname }} />
  }
  return <>{children}</>
}

function SignedOutOnly({ children }: { children: ReactNode }) {
  const { user, ready } = useAuth()
  if (!ready) return <Loading label="Checking your session" />
  if (user) return <Navigate to="/manage" replace />
  return <>{children}</>
}

function Loading({ label }: { label: string }) {
  return (
    <div className="flex min-h-[100svh] items-center justify-center">
      <Spinner label={label} />
    </div>
  )
}
