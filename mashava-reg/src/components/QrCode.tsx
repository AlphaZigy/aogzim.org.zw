/**
 * A QR code for a registration reference.
 *
 * Drawn as SVG rather than a picture, so it is sharp at any size and prints
 * cleanly on a badge. Always dark on white with a quiet margin, whatever the
 * page's theme — a scanner needs the contrast, and a dark-mode QR code is a
 * QR code that fails at the gate.
 *
 * The code holds only the reference. Nothing personal is in it: the gate
 * looks the reference up and shows the name, so a code on its own tells a
 * stranger nothing.
 */

import { useEffect, useState } from 'react'

/**
 * A member's pass for the gate: the code to scan, or why there is none yet.
 *
 * Only a confirmed registration gets a code. Showing one for an unpaid place
 * would invite an argument at the gate, where the scan would say stop.
 */
export function GatePass({
  reference,
  name,
  status,
}: {
  reference: string
  name: string
  status: 'pending' | 'confirmed' | 'cancelled'
}) {
  if (status === 'cancelled') return null
  if (status !== 'confirmed') {
    return (
      <p className="text-[0.8125rem] text-muted">
        The gate code appears here once payment is recorded.
      </p>
    )
  }
  return (
    <div className="flex items-center gap-3">
      <QrCode value={reference} size={112} label={`Gate code for ${name}`} />
      <p className="text-[0.8125rem] text-muted">
        Show this at the gate — on the screen, or printed. A screenshot works
        without signal.
      </p>
    </div>
  )
}

export function QrCode({
  value,
  size = 160,
  label,
}: {
  value: string
  size?: number
  /** Read to screen readers in place of the image. */
  label?: string
}) {
  const [svg, setSvg] = useState('')

  useEffect(() => {
    let current = true
    // Fetched on first use, not with the page: most members load the site to
    // register, before they have a code to show.
    import('qrcode')
      .then(({ default: QRCode }) =>
        QRCode.toString(value, {
      type: 'svg',
      errorCorrectionLevel: 'M',
      margin: 2,
      color: { dark: '#000000', light: '#ffffff' },
        }),
      )
      .then((markup) => {
        if (current) setSvg(markup)
      })
      .catch(() => {
        if (current) setSvg('')
      })
    return () => {
      current = false
    }
  }, [value])

  return (
    <div
      role="img"
      aria-label={label ?? `QR code for ${value}`}
      className="shrink-0 overflow-hidden rounded-md bg-white [&>svg]:h-full [&>svg]:w-full"
      style={{ width: size, height: size }}
      // The markup is produced by the qrcode library from our own reference
      // string; it contains no user-supplied HTML.
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  )
}
