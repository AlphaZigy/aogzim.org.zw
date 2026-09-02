import { useEffect, useState } from 'react'

/** Full-screen loader shown until the app has mounted. */
export default function Spinner() {
  const [show, setShow] = useState(true)

  useEffect(() => {
    const timer = window.setTimeout(() => setShow(false), 1)
    return () => window.clearTimeout(timer)
  }, [])

  return (
    <div
      className={`fixed top-1/2 left-1/2 z-[99999] flex h-screen w-full -translate-x-1/2 -translate-y-1/2 items-center justify-center bg-white ${
        show
          ? 'visible opacity-100 transition-[opacity,visibility] duration-500 ease-out'
          : 'invisible opacity-0 transition-[opacity,visibility] delay-500 duration-500 ease-out'
      }`}>
      <div className="spinner-grow text-primary" role="status" />
    </div>
  )
}
