type ArrowBadgeProps = {
  /** "white" = white circle with an orange arrow, "primary" = the inverse. */
  variant?: 'white' | 'primary'
}

/** The small circled arrow that trails every call-to-action in the template. */
export default function ArrowBadge({ variant = 'white' }: ArrowBadgeProps) {
  const colors =
    variant === 'white' ? 'bg-white text-primary' : 'bg-primary text-white'

  return (
    <>
      {/* the markup this replaces had a text space before the badge */}
      {' '}
      <div className={`btn-sm-square inline-flex rounded-full ml-2 ${colors}`}>
        <i className="fa fa-arrow-right" />
      </div>
    </>
  )
}
