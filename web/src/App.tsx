import { useEffect, useLayoutEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { cancelRenewal, createCheckout, demoMode, saveAccount } from './api'
import { useAccountSession } from './useAccountSession'
import {
  countLabel,
  detectLocale,
  formatDigestHour,
  formatNumber,
  formatShortDate,
  greetingKey,
  hourInTimeZone,
  languageNames,
  planTitle,
  resolveLocale,
  t,
  type Locale,
  type MessageKey,
} from './i18n'
import type { AccountData, PlanOption, Tab } from './types'
import { WorkspaceView } from './Workspace'
import { w } from './workspace-copy'
import { Icon, type IconName } from './Icon'

function Logo() {
  return <div className="brand-mark" aria-hidden="true"><Icon name="leaf" size={22} /></div>
}

function UsageRow({ label, used, limit, locale }: { label: string; used: number; limit: number | null; locale: Locale }) {
  const percent = limit == null ? 0 : Math.min(100, Math.round((used / Math.max(limit, 1)) * 100))
  const values = { used: formatNumber(locale, used), limit: limit == null ? t(locale, 'usage.unlimited') : formatNumber(locale, limit) }
  return <div className="usage-row">
    <div className="usage-content">
      <div className="usage-copy"><strong>{label}</strong><span>{t(locale, 'usage.usedOf', values)}</span></div>
      {limit != null && <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={limit} aria-valuenow={Math.min(used, limit)} aria-label={t(locale, 'usage.ariaUsedOf', { label, ...values })}>
        <span style={{ width: String(percent) + '%' }} />
      </div>}
    </div>
  </div>
}

function currentPlanName(data: AccountData, locale: Locale): string {
  if (data.plan.tier === 'unlimited') return t(locale, 'plan.unlimitedPlan')
  return data.plan.tier === 'family' ? t(locale, 'plan.familyPlan') : t(locale, 'plan.freePlan')
}

function SectionLabel({ children }: { children: ReactNode }) {
  return <h2 className="section-label">{children}</h2>
}

function OpenRow({ icon, title, detail, action, onClick, disabled = false }: { icon: IconName; title: string; detail?: string; action?: string; onClick?: () => void; disabled?: boolean }) {
  return <button className="open-row" onClick={onClick} type="button" disabled={disabled}>
    <span className="icon-disc"><Icon name={icon} /></span>
    <span className="row-copy"><strong>{title}</strong>{(detail || action) && <span className="row-meta">{detail && <small>{detail}</small>}{action && <span className="row-action">{action}</span>}</span>}</span>
    <Icon name="arrow" size={20} />
  </button>
}

function Header({ data, locale, tab, select }: { data: AccountData; locale: Locale; tab: Tab; select: (tab: Tab) => void }) {
  const initials = data.user.name.split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase()
  return <header className="brand-header"><div className="brand-bar">
    <div className="brand"><Logo /><span>{t(locale, 'brand.name')}</span></div>
    <BottomNav tab={tab} locale={locale} select={select} hostedFeaturesEnabled={data.hostedFeaturesEnabled} />
    <button type="button" className="avatar" onClick={() => select('account')} aria-label={`${initials} · ${t(locale, 'account.title')} · ${data.user.name}`}>{initials}</button>
  </div></header>
}

type QuickAccess = 'pantry' | 'photo' | 'cook' | 'plan' | 'shopping' | 'favorites' | 'prefs' | 'stats' | 'household'

function HomeView({ data, locale, selectTab, openFeature }: { data: AccountData; locale: Locale; selectTab: (tab: Tab) => void; openFeature: (destination?: QuickAccess) => void }) {
  const firstName = data.user.name.split(' ')[0]
  const greeting = t(locale, greetingKey(hourInTimeZone(data.user.timeZone)), { name: firstName })
  const reset = formatShortDate(locale, new Date(data.plan.periodEnd), data.user.timeZone)
  const shortcuts = [
    { command: 'pantry', icon: 'pantry', label: t(locale, 'shortcut.pantry'), detail: w(locale, 'pantryShortcut') },
    { command: 'photo', icon: 'receipt', label: w(locale, 'photo'), detail: w(locale, 'photoShortcut') },
    { command: 'cook', icon: 'recipes', label: t(locale, 'shortcut.cook'), detail: w(locale, 'cookShortcut') },
    { command: 'shopping', icon: 'shopping', label: t(locale, 'shortcut.shopping'), detail: w(locale, 'shoppingShortcut') },
  ] as const
  return <main className="page home-page">
    <section className="hero-copy"><h1 tabIndex={-1}>{greeting}</h1><p>{w(locale, 'subtitle')}</p></section>
    <div className="home-layout"><section className="home-tools" aria-labelledby="quick-access-title">
    <h2 id="quick-access-title" className="section-label">{t(locale, 'home.quickAccess')}</h2>
    <div className="quick-grid">{shortcuts.map(shortcut => <button key={shortcut.command} type="button" className={`quick-card quick-${shortcut.command}`} onClick={() => openFeature(shortcut.command)}>
      <span className="icon-disc"><Icon name={shortcut.icon} /></span><strong>{shortcut.label}</strong><small>{shortcut.detail}</small><Icon name="arrow" size={18} />
    </button>)}</div>
    <div className="open-list home-secondary">
      <OpenRow icon="calendar" title={t(locale, 'shortcut.plan')} onClick={() => openFeature('plan')} />
      <OpenRow icon="bookmark" title={t(locale, 'shortcut.favorites')} onClick={() => openFeature('favorites')} />
      <OpenRow icon="sliders" title={t(locale, 'shortcut.preferences')} onClick={() => openFeature('prefs')} />
      <OpenRow icon="chart" title={t(locale, 'shortcut.stats')} onClick={() => openFeature('stats')} />
    </div></section>
    {data.hostedFeaturesEnabled && <aside className="home-overview" aria-label={w(locale, 'overview')}>
    <SectionLabel>{w(locale, 'overview')}</SectionLabel>
    <button type="button" className="plan-band" onClick={() => selectTab('plans')}><span className="plan-dot"><Icon name="leaf" /></span><span className="plan-band-copy"><strong>{currentPlanName(data, locale)}</strong><span>{t(locale, 'home.viewPlans')}</span></span><Icon name="arrow" /></button>
    <section className="usage-list">
      <UsageRow label={t(locale, 'usage.receipts')} used={data.quota.receiptsUsed} limit={data.quota.receiptsLimit} locale={locale} />
      <UsageRow label={t(locale, 'usage.actions')} used={data.quota.actionsUsed} limit={data.quota.actionsLimit} locale={locale} />
      <p className="reset-copy"><Icon name="refresh" size={18} /> {t(locale, 'usage.resets', { date: reset })}</p>
    </section>
    <section className="content-section"><SectionLabel>{t(locale, 'home.myHousehold')}</SectionLabel><OpenRow icon="household" title={data.household.name} detail={countLabel(locale, data.household.members, 'count.member.one', 'count.member.many')} action={t(locale, 'home.manage')} onClick={() => openFeature('household')} /></section>
    </aside>}</div>
  </main>
}

function PlanFeatures({ plan, locale }: { plan: PlanOption; locale: Locale }) {
  return <ul className="plan-features">
    <li><Icon name="receipt" size={19} />{countLabel(locale, plan.receipts, 'count.receipt.one', 'count.receipt.many')}</li>
    <li><Icon name="sparkle" size={19} />{countLabel(locale, plan.actions, 'count.action.one', 'count.action.many')}</li>
    {plan.seats != null && <li><Icon name="household" size={19} />{countLabel(locale, plan.seats, 'count.member.one', 'count.member.many')}</li>}
  </ul>
}

function PlansView({ data, locale, checkout, manage, busy }: { data: AccountData; locale: Locale; checkout: (sku: string) => void; manage: () => void; busy: boolean }) {
  const free = data.plans.find(plan => plan.code === 'free')!
  const family = data.plans.find(plan => plan.code === 'family_monthly')!
  const topups = data.plans.filter(plan => plan.kind === 'topup')
  const familyActive = data.plan.tier === 'family'
  const unlimitedActive = data.plan.tier === 'unlimited'
  return <main className="page plans-page">
    <section className="page-heading"><h1 tabIndex={-1}>{t(locale, 'plan.choose')}</h1><p>{t(locale, 'plan.subtitle')}</p></section>
    <div className="plan-comparison">
    <section className="plan-option">
      <div className="plan-option-head"><span className="icon-disc"><Icon name="leaf" /></span><div><div className="plan-title-row"><h2>{planTitle(locale, free.code, free.title)}</h2><span className="plan-badge">{familyActive || unlimitedActive ? t(locale, 'plan.included') : t(locale, 'plan.current')}</span></div><p>{t(locale, 'plan.freePrice')}</p></div></div>
      <PlanFeatures plan={free} locale={locale} />
    </section>
    <section className="plan-option featured">
      <div className="plan-option-head"><span className="icon-disc"><Icon name="household" /></span><div><h2>{planTitle(locale, family.code, family.title)}</h2><p>{t(locale, 'plan.familyPrice', { stars: formatNumber(locale, family.stars) })}</p></div></div>
      <PlanFeatures plan={family} locale={locale} />
      <p className="cycle-note">{t(locale, 'plan.billingCycle')}</p>
      <button className="button primary compact" disabled={busy || unlimitedActive || (!familyActive && !data.billingEnabled)} onClick={familyActive ? manage : () => checkout(family.code)}>{unlimitedActive ? t(locale, 'plan.included') : familyActive ? t(locale, 'plan.manage') : t(locale, 'plan.upgrade')}</button>
    </section>
    </div>
    {!unlimitedActive && <section className="topups"><h2>{t(locale, 'plan.needMore')}</h2>{topups.map(plan => <OpenRow key={plan.code} icon={plan.receipts ? 'receipt' : 'sparkle'} title={planTitle(locale, plan.code, plan.title)} detail={t(locale, 'plan.stars', { count: formatNumber(locale, plan.stars) })} disabled={busy || !data.billingEnabled} onClick={() => checkout(plan.code)} />)}</section>}
    {unlimitedActive && <p className="notice">{t(locale, 'plan.unlimitedManaged')}</p>}
    {!data.billingEnabled && <p className="notice">{t(locale, 'plan.paymentsUnavailable')}</p>}
  </main>
}

const commonZones = ['America/New_York', 'America/Chicago', 'America/Denver', 'America/Los_Angeles', 'Europe/London', 'Europe/Paris', 'Asia/Shanghai']

function AccountView({ data, locale, update, selectTab }: {
  data: AccountData
  locale: Locale
  update: ReturnType<typeof useAccountSession>['update']
  selectTab: (tab: Tab) => void
}) {
  const savedForm = { householdName: data.household.name, digestHour: data.user.digestHour, timeZone: data.user.timeZone, language: data.user.language, provider: data.user.provider }
  type Settings = typeof savedForm
  const [draft, setDraft] = useState<Partial<Settings>>({})
  const form = { ...savedForm, ...draft }
  const [status, setStatus] = useState<MessageKey | null>(null)
  const saving = status === 'account.saving'
  const dirty = (Object.keys(draft) as (keyof Settings)[]).some(key => draft[key] !== savedForm[key])
  const initials = data.user.name.split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase()
  const zones = useMemo(() => Array.from(new Set([data.user.timeZone, ...commonZones])), [data.user.timeZone])
  function edit<K extends keyof Settings>(field: K, value: Settings[K]) {
    setDraft(current => {
      const next = { ...current }
      if (value === savedForm[field]) delete next[field]
      else next[field] = value
      return next
    })
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving || !dirty) return
    const submitted = { ...form, householdName: form.householdName.trim() }
    setStatus('account.saving')
    try {
      const { householdName, ...preferences } = submitted
      await update(version => saveAccount(version, submitted), current => ({
        ...current,
        user: { ...current.user, ...preferences },
        household: { ...current.household, name: householdName },
      }))
      setDraft({})
      setStatus('account.saved')
    } catch {
      setStatus('error.save')
    }
  }
  return <main className="page account-page">
    <section className="page-heading"><h1 tabIndex={-1}>{t(locale, 'account.title')}</h1><p>{t(locale, 'account.subtitle')}</p></section>
    <div className="profile-row"><div className="avatar large" aria-hidden="true">{initials}</div><div><strong>{data.user.name}</strong><span>{data.user.role === 'owner' ? t(locale, 'account.owner') : t(locale, 'account.member')}</span></div></div>
    <form onSubmit={submit} onChange={() => setStatus(null)} aria-busy={saving}>
      <fieldset disabled={saving}><legend>{t(locale, 'account.household')}</legend><label>{t(locale, 'account.householdName')}<input required pattern=".*\S.*" value={form.householdName} disabled={data.user.role !== 'owner'} maxLength={80} onChange={event => edit('householdName', event.target.value)} /></label>{data.hostedFeaturesEnabled && <p className="field-note">{t(locale, 'account.seatsUsed', { used: formatNumber(locale, data.household.members), limit: formatNumber(locale, data.household.seatCap) })}</p>}</fieldset>
      <fieldset disabled={saving}><legend>{t(locale, 'account.dailyDigest')}</legend><div className="form-fields"><label>{t(locale, 'account.deliveryTime')}<select value={form.digestHour} onChange={event => edit('digestHour', Number(event.target.value))}>{Array.from({ length: 24 }, (_, hour) => <option key={hour} value={hour}>{formatDigestHour(locale, hour)}</option>)}</select></label><label>{t(locale, 'account.timeZone')}<select value={form.timeZone} onChange={event => edit('timeZone', event.target.value)}>{zones.map(zone => <option key={zone}>{zone}</option>)}</select></label></div></fieldset>
      <fieldset disabled={saving}><legend>{t(locale, 'account.preferences')}</legend><div className="form-fields">
        <label>{t(locale, 'account.language')}<select value={form.language} onChange={event => edit('language', event.target.value)}>{Object.entries(languageNames).map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select></label>
        <label>{t(locale, 'account.provider')}
          <select required value={data.availableProviders.includes(form.provider) ? form.provider : ''} onChange={event => edit('provider', event.target.value)}>
            <option disabled value="">{w(locale, 'choose')}</option>
            {data.availableProviders.map(provider => <option key={provider} value={provider}>{provider === 'openai' ? 'OpenAI' : provider === 'deepseek' ? 'DeepSeek' : provider[0].toUpperCase() + provider.slice(1)}</option>)}
          </select>
        </label>
      </div></fieldset>
      <div className="form-actions"><p role={status === 'error.save' ? 'alert' : 'status'} className={`save-status${status === 'error.save' ? ' save-error' : ''}`}>{status ? t(locale, status) : w(locale, dirty ? 'unsavedChanges' : 'allSaved')}</p><button className="button primary" type="submit" disabled={saving || !dirty}>{t(locale, saving ? 'account.saving' : 'account.save')}</button><button className="button secondary" type="button" disabled={saving || !dirty} onClick={() => { setDraft({}); setStatus(null) }}>{w(locale, 'discardChanges')}</button></div>
    </form>
    {data.hostedFeaturesEnabled && <button className="subscription-row" onClick={() => selectTab('plans')}><span className="row-copy"><strong>{t(locale, 'account.subscription')}</strong><span className="row-meta"><span>{currentPlanName(data, locale)}</span><b>{t(locale, 'home.viewPlans')}</b></span></span><Icon name="arrow" size={20} /></button>}
  </main>
}

function BottomNav({ tab, locale, select, hostedFeaturesEnabled }: { tab: Tab; locale: Locale; select: (tab: Tab) => void; hostedFeaturesEnabled: boolean }) {
  const navRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const nav = navRef.current
    if (!nav) return
    // Reserve the actual height when translated labels or enlarged text add a row.
    const observer = new ResizeObserver(() => {
      document.documentElement.style.setProperty('--bottom-nav-height', `${nav.getBoundingClientRect().height}px`)
    })
    observer.observe(nav)
    return () => {
      observer.disconnect()
      document.documentElement.style.removeProperty('--bottom-nav-height')
    }
  }, [])
  return <nav ref={navRef} className="bottom-nav" aria-label={t(locale, 'nav.primary')}><button type="button" className={tab === 'home' ? 'active' : ''} aria-current={tab === 'home' ? 'page' : undefined} onClick={() => select('home')}><Icon name="home" /><span>{t(locale, 'nav.home')}</span></button><button type="button" className={tab === 'kitchen' ? 'active' : ''} aria-current={tab === 'kitchen' ? 'page' : undefined} onClick={() => select('kitchen')}><Icon name="pantry" /><span>{w(locale, 'kitchen')}</span></button>{hostedFeaturesEnabled && <button type="button" className={tab === 'plans' ? 'active' : ''} aria-current={tab === 'plans' ? 'page' : undefined} onClick={() => select('plans')}><Icon name="plan" /><span>{t(locale, 'nav.plans')}</span></button>}<button type="button" className={tab === 'account' ? 'active' : ''} aria-current={tab === 'account' ? 'page' : undefined} onClick={() => select('account')}><Icon name="account" /><span>{t(locale, 'nav.account')}</span></button></nav>
}

function ManageSheet({ data, locale, busy, error, close, cancel }: {
  data: AccountData; locale: Locale; busy: boolean; error: MessageKey | null; close: () => void; cancel: () => void
}) {
  const until = formatShortDate(locale, new Date(data.plan.periodEnd), data.user.timeZone)
  const dialogRef = useRef<HTMLDialogElement>(null)
  useLayoutEffect(() => {
    const dialog = dialogRef.current!
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
    dialog.showModal()
    return () => {
      dialog.close()
      opener?.focus({ preventScroll: true })
    }
  }, [])
  return <dialog ref={dialogRef} className="sheet" aria-labelledby="manage-title"
    onCancel={event => { event.preventDefault(); close() }}
    onClick={event => {
      if (event.target !== event.currentTarget) return
      const box = event.currentTarget.getBoundingClientRect()
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) close()
    }}>
    <button className="sheet-close" type="button" onClick={close} aria-label={t(locale, 'common.close')}><Icon name="close" /></button>
    <div className="sheet-handle" aria-hidden="true" />
    <h2 id="manage-title">{t(locale, 'manage.title')}</h2>
    <div className="active-status"><span><Icon name="check" size={17} /></span><div><strong>{t(locale, 'manage.activeUntil', { date: until })}</strong><p>{t(locale, data.plan.renews ? 'manage.renews' : 'manage.cancelled')}</p></div></div>
    {error && <p className="workspace-error" role="alert">{t(locale, error)}</p>}
    <button className="button primary" type="button" onClick={close}>{t(locale, data.plan.renews ? 'manage.keep' : 'common.close')}</button>
    {data.plan.renews && data.plan.canManage && <>
      <button className="cancel-button" type="button" disabled={busy || !data.billingEnabled} onClick={cancel}>{busy ? w(locale, 'working') : t(locale, 'manage.cancel')}</button>
      {!data.billingEnabled && <p className="notice">{t(locale, 'manage.unavailable')}</p>}
    </>}
  </dialog>
}

export function App() {
  const [initialLocale] = useState<Locale>(() => detectLocale())
  const [tab, setTab] = useState<Tab>('home')
  const [error, setError] = useState<MessageKey | null>(null)
  const [busy, setBusy] = useState(false)
  const [manage, setManage] = useState(false)
  const [workspaceEntry, setWorkspaceEntry] = useState({ command: 'pantry', nonce: 0 })
  const lastTab = useRef(tab)
  const appRef = useRef<HTMLDivElement>(null)
  const { data, status, refresh, observeWorkspace, update } = useAccountSession(() => {
    setManage(false)
    setError(null)
    setWorkspaceEntry(previous => ({ command: 'pantry', nonce: previous.nonce + 1 }))
  }, failed => {
    setError(current => {
      if (failed) return current ?? 'error.loadAccount'
      return current === 'error.loadAccount' ? null : current
    })
  })
  const locale = data ? resolveLocale(data.user.language) : initialLocale
  useEffect(() => {
    if (lastTab.current === tab) return
    lastTab.current = tab
    window.scrollTo(0, 0)
    appRef.current?.querySelector<HTMLElement>('main h1')?.focus({ preventScroll: true })
  }, [tab])
  useEffect(() => {
    document.documentElement.lang = locale
    document.title = t(locale, 'brand.name')
  }, [locale])
  function openFeature(destination?: QuickAccess) {
    setWorkspaceEntry(previous => ({ command: destination === 'plan' ? 'plan_current' : destination ?? 'pantry', nonce: previous.nonce + 1 }))
    setTab('kitchen')
  }
  async function checkout(sku: string) {
    if (!data || busy) return
    setBusy(true)
    setError(null)
    try {
      const telegram = window.Telegram?.WebApp
      if (!demoMode && !telegram) { setError('error.checkoutHost'); return }
      const url = await update(
        version => createCheckout(version, sku),
        demoMode && sku === 'family_monthly' ? current => ({
          ...current, household: { ...current.household, seatCap: 10 },
          plan: { ...current.plan, tier: 'family', renews: true },
          quota: { ...current.quota, receiptsLimit: 100, actionsLimit: 300 },
        }) : undefined,
      )
      if (!url) return
      if (telegram && !demoMode) {
        telegram.openInvoice(url, status => {
          if (status === 'paid') window.setTimeout(() => void refresh(), 900)
          if (status === 'failed') setError('error.checkout')
        })
      }
    } catch {
      setError('error.checkout')
    } finally {
      setBusy(false)
    }
  }
  async function cancel() {
    if (!data || busy) return
    setError(null)
    setBusy(true)
    try {
      await update(cancelRenewal, current => ({ ...current, plan: { ...current.plan, renews: false } }))
      setManage(false)
    } catch {
      setError('error.cancel')
    } finally {
      setBusy(false)
    }
  }
  function closeManage() { setManage(false); setError(null) }
  if (status === 'onboarding') return <div className="app"><WorkspaceView data={null} locale={locale} entry={{ command: 'start', nonce: 0 }} onWorkspace={observeWorkspace} /></div>
  if (status === 'failed') return <main className="fatal-state"><Logo /><h1>{t(locale, 'error.loadAccount')}</h1><button className="button primary" onClick={() => void refresh(true)}>{w(locale, 'refresh')}</button></main>
  if (!data) return <main className="loading-state"><Logo /><span role="status">{t(locale, 'loading.preparing')}</span><div className="loading-track" aria-hidden="true" /></main>
  return <div ref={appRef} className={busy ? 'app busy' : 'app'}>
    <Header data={data} locale={locale} tab={tab} select={setTab} />
    {error && !manage && <div className="error-toast" role="alert"><span>{t(locale, error)}</span><button type="button" onClick={() => setError(null)} aria-label={t(locale, 'common.close')}><Icon name="close" size={18} /></button></div>}
    {tab === 'home' && <HomeView data={data} locale={locale} selectTab={setTab} openFeature={openFeature} />}
    {tab === 'plans' && data.hostedFeaturesEnabled && <PlansView data={data} locale={locale} checkout={checkout} manage={() => { setError(null); setManage(true) }} busy={busy} />}
    {tab === 'account' && <AccountView key={data.membershipVersion} data={data} locale={locale} update={update} selectTab={setTab} />}
    {tab === 'kitchen' && <WorkspaceView data={data} locale={locale} entry={workspaceEntry} onWorkspace={observeWorkspace} />}
    {manage && <ManageSheet data={data} locale={locale} busy={busy} error={error} close={closeManage} cancel={cancel} />}
  </div>
}
