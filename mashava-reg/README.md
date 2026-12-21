# Mashava Ultra — Assemblies of God Zimbabwe

The event registration system, built to
`Mashava-Ultra-REG-Specification.docx` v2.0. **Mashava Ultra** is the
organiser and administration portal; members never see the name, only the
church's.

```
aogzim.org.zw          the church website     (light)
events.aogzim.org.zw   this application       (dark)
api.aogzim.org.zw      one Django backend serving both
```

It is a **separate deployment, not a separate organisation.** The split exists
because the specification asks for a dark operations environment and the
website is a light brochure site — two token sets in one Tailwind config would
fight, and every organiser page load would ship the whole church site.

But it is the same church, so the identity carries across without exception:

| | Shared with aogzim.org.zw |
| --- | --- |
| Emblem | `public/img/logo.png`, the same file |
| Wordmark | "Assemblies **of** God", the same orange-white-orange split |
| Typefaces | Inter for text, Saira for headings — the same two, the same weights |
| Accent | Orange, rationed the same way |

`components/Brand.tsx` is that lockup, and it is what every header, the sign-in
screen, the footer and the app icon use. Someone arriving from the website
should recognise where they are before reading a word.

## Running it

```bash
npm install
npm run dev            # http://localhost:5174
```

The dev server proxies `/api` to `http://127.0.0.1:8000`, so run the Django
project alongside it and no CORS configuration is needed locally:

```bash
cd ../aogzim_backend
python manage.py runserver
```

You will need an account with a role — the portal refuses a sign-in from an
account holding none, because signing someone in to a set of empty screens
reads as a broken system rather than a missing role:

```bash
python manage.py seed_rbac --grant-superusers
python manage.py createsuperuser
```

With `EMAIL_ENABLED=False` (the default in development) the 2FA code is
printed to the Django console rather than emailed. Look for
`Your sign-in code is 123456` in the `runserver` output.

## The three zones

One application, two audiences, and the split is deliberate:

| Route | Who | Shape |
| --- | --- | --- |
| `/` | both | The front door: register, or manage |
| `/events`, `/events/:slug` | members, no account | Mobile-first, public, cacheable |
| `/events/:slug/register` | members | The registration form |
| `/status` | members | "Am I registered?", by phone number, and pay what is owed |
| `/pay/return` | members | Where Paynow sends them back to |
| `/manage/*` | organisers, signed in | Desktop-first, permission-gated |

Section 4.1 says members need no organiser account, so putting the whole
application behind sign-in would lock out the people it is mostly for.

## It is an installable app

`vite-plugin-pwa` generates the manifest and service worker. Three decisions
in `vite.config.ts` are worth knowing before changing them.

**Updates are prompted, never automatic.** An organiser part-way through
entering a family's details must not have the page reload underneath them.
`UpdateBanner` offers the reload and they take it when they are ready. The
worker also re-checks hourly, because this is a page someone leaves open all
day and browsers only check on navigation.

**Only public event data is cached.** This is a security decision, not a
performance one. The portal runs on shared registration-desk machines, and a
cached response from an authenticated endpoint sits in the browser under a URL
with no memory of whose token fetched it — so the next organiser could be
served the last one's data. Public event listings carry nothing private and are
exactly what is worth having when the venue's signal drops.

**`/api` is excluded from the navigation fallback.** Without that denylist the
worker answers every API call with `index.html` and nothing parses.

Testing the PWA needs a build, since the worker does not exist in dev:

```bash
npm run build -- --mode preview   # same-origin /api, so the local Django works
npm run preview                    # http://localhost:4174
```

## How it is put together

```
src/
  index.css               the design system — every token, defined once
  lib/api.ts              the only fetch. Attaches the token, throws ApiError
  lib/auth.tsx            who is signed in, and what the server says they may do
  lib/events.ts           typed event data and its query hooks
  lib/connectivity.ts     whether the API is actually reachable
  lib/datetime.ts         local time in, UTC out
  lib/registrations.ts    registering, and looking a registration up
  lib/payments.ts         paying, and finding out what happened
  lib/people.ts           organisers, roles and event assignment
  components/ui.tsx       Field, Button, Switch, Tabs, Sheet, Pill, Notice…
  components/Brand.tsx    the church lockup, shared with the website
  components/AppShell     the organiser frame: sidebar, or a bottom tab bar
  components/PublicShell  the member frame
  components/DynamicField one administrator-defined question, rendered
  components/StatusPills  registration status and payment status, together
  components/PayButton    hands off to Paynow, and says so before it does
  components/charts.tsx   the chart primitives, drawn by hand in SVG
  components/pwa.tsx      update banner, offline banner, install button
  pages/public/           browse, view, register, confirm, check status
  pages/manage/           the organiser screens
  pages/manage/panels/    details, categories, pricing, questions, organisers
```

## Responsiveness

The layout changes shape rather than shrinking:

| | phone | tablet | laptop and up |
| --- | --- | --- | --- |
| Organiser navigation | bottom tab bar | bottom tab bar | sidebar |
| Event list | cards | table | table |
| Pricing | one card per period | grid | grid |
| Dialogs | bottom sheet | centred dialog | centred dialog |
| Save actions | sticky bar above the tabs | sticky | inline |
| Registration list | cards | cards | table |
| Payments | cards | cards | table |

A bottom tab bar rather than a hamburger because on a phone held one-handed at
a registration desk, the top of the screen is the hardest place to reach.

Content is capped at `max-w-6xl` so a dashboard does not stretch across a large
monitor, and anything genuinely wide scrolls inside its own box — the page
itself never scrolls sideways.

## The charts

Drawn by hand in SVG. Not to save the hundred kilobytes a charting library
costs an organiser on a venue's connection — though it does — but because
every library ships opinions about grid weight, tick density and default
palettes, and section 3 of the specification is that this system has its own.

**The colours were computed, not chosen.** Each was run through the
data-visualisation validator against the plot surface: lightness band, chroma
floor, colour-vision-deficiency separation, normal-vision separation, and
contrast. The tokens in `index.css` are what passed.

Two of those results are worth knowing before changing anything:

**The plot area is darker than the card, deliberately.** On the card's own
`#264454` no blue can clear 3:1 contrast while staying inside the dark-mode
lightness band — the surface is itself a mid-blue. Recessing the plot well to
`#1d3543` gives the marks the room they need.

**Nominal categories get one colour.** Regions, assemblies and categories are
drawn in a single hue; a darker-where-bigger ramp would encode the bar's
length twice and say nothing the bar has not already said. The stepped ramp is
for things with a real order — shirt sizes, pricing periods.

Every figure carries a table view, because an organiser reading numbers off a
chart wants the numbers and a treasurer will not accept a picture.

## The registration form

`RegisterPage` composes itself from the event. The core fields are fixed; the
rest come from `event.custom_fields` and are rendered by `DynamicField`, one
component per answer type. Adding a question is an administrator filling in a
form — never an edit here.

Two details that look small and are not:

**Answers nest, errors do not.** The API reports a bad answer as
`attendees.0.t-shirt-size`, because on its side answers are a flat map per
attendee. `formErrors` remaps that onto the form's own
`attendees.0.answers.t-shirt-size`, or the message would have nowhere to
appear and the submission would seem to fail silently.

**A choice group is not a `<label>`.** `Field` wraps its child in one, which is
right for a single input and wrong for a row of buttons — the label's text
becomes every button's accessible name and a tap anywhere activates the first.
Groups use `FieldGroup` and `aria-labelledby` instead.

## Three rules

Worth knowing before changing anything.

**Colours come from `index.css` and nowhere else.** Section 3.2 of the
specification defines the tokens; a colour written into a component is how a
design system becomes eight slightly different blues. Orange in particular is
rationed — primary actions, active states, brand identity, and money. Section
3: "orange is a signal, not a background".

**The permission list is for rendering, not for security.** `can('payments.view')`
decides whether to show a link. The server decides whether to answer. Section
11.1 puts it more bluntly: hiding revenue in React is not security.

**A dynamic value goes in orange.** `<PageTitle dynamic={event.name}>Enrolling for</PageTitle>`
renders ENROLLING FOR **HARARE 2026** — which is why changing the event
requires no design change.

## Building

```bash
npm run build          # tsc -b && vite build, output in dist/
npm run lint           # oxlint
```

`VITE_API_URL` is baked in at build time from `.env.production`, so a change
to the API's address means a rebuild, not a config edit on the server.

Deployment — the subdomain, the `.htaccess` for SPA routing, and the CORS
entry it needs on the API — is in `../aogzim_backend/DEPLOY.md`, section 6b.

## Where this is in the plan

The specification defines seven phases.

**Phase 1 — Foundation.** Done. The data model, roles and permissions with
event scoping, organiser sign-in with email 2FA, and this design system.

**Phase 2 — Event management.** Done. Creating and editing events, the two
independent switches, categories, the pricing-period grid and the dynamic form
builder — each gated by its own permission and audited.

**Phase 3 — Registration.** Done. The public form with several attendees under
one contact, the administrator-defined questions rendered at runtime, the
duplicate warning, the confirmation, the phone-number status check, and the
organiser's registration list.

**Phase 4 — Payments.** Done. Paynow for online payment, the organiser cash
desk, refunds, and reconciliation. The interface never decides a payment
succeeded — it asks the server, which asks the gateway.

**Phase 5 — Administration and analytics.** Done. Everything that used to
need the Django admin now lives in the portal: creating and editing events,
categories, pricing, questions, organisers, and the people who hold accounts —
each behind its own permission and each audited. Plus the event dashboard.

**Phases 6–7** follow: exportable reports, QR check-in and forecasting.

The sections in the navigation that say "arrives in phase N" are honest: the
data model and permissions behind each are already in place, and the screens
are not.
