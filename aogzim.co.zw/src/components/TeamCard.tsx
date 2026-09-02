import { Fragment } from 'react'

const SOCIALS = [
  { icon: 'fab fa-facebook-f', label: 'Facebook' },
  { icon: 'fab fa-twitter', label: 'Twitter' },
  { icon: 'fab fa-instagram', label: 'Instagram' },
]

type TeamCardProps = {
  name: string
  role: string
  image: string
  /** Show the social row (home / about) instead of a biography (leadership). */
  social?: boolean
  bio?: string
}

export default function TeamCard({
  name,
  role,
  image,
  social = false,
  bio,
}: TeamCardProps) {
  return (
    <div className="team-item relative overflow-hidden rounded-[6px]">
      <div className="overflow-hidden">
        <img className="w-full" src={image} alt={name} />
      </div>
      <div className="team-text bg-light p-6 text-center">
        <h5>{name}</h5>
        <p className="text-primary">{role}</p>
        {social && (
          <div className="team-social text-center">
            {SOCIALS.map((item, index) => (
              /* the space keeps the inline spacing of the original markup */
              <Fragment key={item.label}>
                {index > 0 && ' '}
                <a
                  className="btn btn-square"
                  href=""
                  aria-label={`${name} on ${item.label}`}>
                  <i className={item.icon} />
                </a>
              </Fragment>
            ))}
          </div>
        )}
        {bio && <p className="text-[0.875em] text-muted">{bio}</p>}
      </div>
    </div>
  )
}
