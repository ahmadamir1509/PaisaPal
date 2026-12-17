import Icon from '../components/Icon.jsx'
import Logo, { LogoMark } from '../components/Logo.jsx'
import { PaletteButton } from '../components/PaletteDock.jsx'

const POINTS = [
  ['chat', 'Record expenses in plain language'],
  ['wallet', 'Budgets with 75%, 90% and 100% alerts'],
  ['brain', 'Goals and preferences that persist across sessions'],
]

/** Split layout for login/register: the form on the left, what PaisaPal does on the right. */
export default function AuthLayout({ title, subtitle, children }) {
  return (
    <div className="grid min-h-screen gap-6 p-4 sm:p-6 lg:grid-cols-2">
      <div className="card flex flex-col sm:px-12 sm:py-8">
        <div className="flex items-center justify-between">
          <Logo />
          <PaletteButton />
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <h1 className="font-display text-3xl font-extrabold tracking-tight text-ink">{title}</h1>
          <p className="mt-2 text-base text-body">{subtitle}</p>
          <div className="mt-8">{children}</div>
        </div>
      </div>

      <div className="hidden flex-col justify-center px-10 lg:flex xl:px-16">
        <span className="mb-8 w-fit rounded-[2rem] p-5 neu"><LogoMark className="h-20 w-20" /></span>
        <h2 className="max-w-md text-balance font-display text-5xl font-extrabold leading-[1.05] tracking-tight text-ink">
          Every rupee, remembered.
        </h2>
        <ul className="mt-10 max-w-md space-y-5 text-base text-ink">
          {POINTS.map(([icon, text]) => (
            <li key={icon} className="flex items-center gap-4">
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-brand neu-sm"><Icon name={icon} /></span>
              {text}
            </li>
          ))}
        </ul>
        <p className="mt-10 text-sm text-mute">Your financial records stay in a local database on this computer.</p>
      </div>
    </div>
  )
}
