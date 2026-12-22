import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, loadWorkspace, uploadReceipt, workspaceAction } from './api'
import type { Locale } from './i18n'
import { commandText, features, groups, isReceipt, limits, needsFoodId, type KitchenCommand } from './kitchen'
import { KitchenFields } from './KitchenFields'
import type { AccountData, WorkspaceCard, WorkspaceState } from './types'
import { w } from './workspace-copy'
import { Icon, type IconName } from './Icon'

const featureIcons: Record<KitchenCommand, IconName> = {
  pantry: 'pantry', photo: 'receipt', add: 'plus', list: 'list', correct: 'edit',
  ate: 'check', toss: 'close', delete: 'close', snooze: 'clock', stats: 'chart',
  cook: 'recipes', plan_current: 'calendar', plan: 'calendar', calendar: 'calendar',
  shopping: 'shopping', favorites: 'bookmark', history: 'clock', prefs: 'sliders',
  household: 'household', invite: 'household', join: 'household', leave: 'arrow', remove: 'close', bind: 'household',
  tz: 'clock', lang: 'account', digest_at: 'clock', llm: 'brain', quota: 'chart',
  buy: 'sparkle', billing: 'receipt', help: 'chat', start: 'leaf', text: 'chat',
}

function errorText(cause: unknown, locale: Locale): string {
  if (!(cause instanceof ApiError)) return w(locale, 'error')
  if (cause.status === 401 || cause.status === 403) return w(locale, 'access')
  if (cause.status === 413) return w(locale, 'receiptHint')
  if (cause.status >= 500) return w(locale, 'unavailable')
  return cause.message || w(locale, 'invalidRequest')
}

function safeUrl(raw: string): string | null {
  try {
    const url = new URL(raw)
    return url.protocol === 'https:' ? url.href : null
  } catch { return null }
}

function openLink(url: string) {
  const safe = safeUrl(url)
  if (!safe) return
  const parsed = new URL(safe)
  const telegram = window.Telegram?.WebApp
  if (telegram && parsed.hostname === 't.me' && (parsed.pathname.startsWith('/$') || parsed.pathname.startsWith('/invoice/'))) {
    telegram.openInvoice(safe)
  } else {
    window.open(safe, '_blank', 'noopener,noreferrer')
  }
}

function Card({ card, busy, locale, act, reply, setReply, latest = false }: { card: WorkspaceCard; busy: boolean; locale: Locale; act: (body: object) => void; reply: string; setReply: (value: string) => void; latest?: boolean }) {
  function download() {
    if (!card.document) return
    const bytes = Uint8Array.from(atob(card.document.data), char => char.charCodeAt(0))
    const url = URL.createObjectURL(new Blob([bytes], { type: 'text/calendar;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = card.document.name
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <article className={latest ? 'workspace-card latest-result' : 'workspace-card'}>
    <div className="workspace-card-label"><Icon name={latest ? 'receipt' : 'clock'} size={16} /><span>{w(locale, latest ? 'latestResult' : 'earlierResults')}</span></div>
    <div className="workspace-result-text">{card.text.split(/(https:\/\/[^\s<>]+)/g).map((part, index) => safeUrl(part) ? <a key={index} href={part} target="_blank" rel="noopener noreferrer">{part}</a> : part)}</div>
    {card.buttons.map((row, index) => <div className="workspace-button-row" key={index}>{row.map((button, i) => <button className="button secondary" key={i} type="button" disabled={busy || (!button.action && !safeUrl(button.url ?? ''))} onClick={() => button.action ? act({ kind: 'callback', cardId: card.id, action: button.action }) : openLink(button.url!)}>{button.text}</button>)}</div>)}
    {card.reply && <form onSubmit={event => { event.preventDefault(); act({ kind: 'reply', cardId: card.id, text: reply }) }}><label>{w(locale, 'reply')}<textarea required maxLength={limits.text} value={reply} onChange={event => setReply(event.target.value)} /></label><button className="button primary" disabled={busy || !reply.trim()}>{w(locale, 'run')}</button></form>}
    {card.document && <button type="button" className="button secondary" onClick={download}>{w(locale, 'download')}</button>}
  </article>
}

export function WorkspaceView({ data, locale, entry, onWorkspace }: {
  data: AccountData | null
  locale: Locale
  entry: { command: string; nonce: number }
  onWorkspace: (state: WorkspaceState | null, force?: boolean) => void
}) {
  const [state, setState] = useState<WorkspaceState | null>(null)
  const [selected, setSelected] = useState(entry.command)
  const [value, setValue] = useState('')
  const [extra, setExtra] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [confirmation, setConfirmation] = useState(false)
  const [showMore, setShowMore] = useState(false)
  const [replyDrafts, setReplyDrafts] = useState<Record<number, string>>({})
  const active = useRef(true)
  const inFlight = useRef(false)
  const latestRead = useRef(0)
  const lastWorkspace = useRef<string | null>(null)
  const resultsRef = useRef<HTMLElement>(null)
  const awaitingResult = useRef(false)
  const observe = useRef(onWorkspace)
  observe.current = onWorkspace
  const busy = sending || !!state?.busy
  const hasAccount = !!data
  const registered = state?.registered ?? hasAccount
  const actions = state?.availableActions ?? [hasAccount ? 'pantry' : 'start']
  const available = features.filter(item => actions.includes(item.command))
  const feature = available.find(item => item.command === selected) ?? available[0]
  const category = groups.find(group => group.key === feature.group)!
  const categoryFeatures = available.filter(item => item.group === feature.group)
  const extraFeatures = categoryFeatures.filter(item => item.extra)
  const cards = state?.cards.slice().reverse() ?? []

  function choose(command: string, reset = false) {
    if (command === selected && !reset) return
    const next = features.find(item => item.command === command)
    const advanced = !!next?.extra
    setShowMore(current => next?.group !== feature.group ? advanced : current || advanced)
    setSelected(command)
    setError(null)
    setValue('')
    setExtra('')
    setConfirmation(false)
    setFile(null)
  }

  useEffect(() => { choose(entry.command, true) }, [entry.command, entry.nonce])
  useEffect(() => {
    if (state && selected !== feature.command) choose(feature.command)
  }, [state, selected, feature.command])

  async function readWorkspace(manual = false) {
    if (inFlight.current) return true
    const request = ++latestRead.current
    try {
      const result = await loadWorkspace()
      if (!active.current || request !== latestRead.current) return true
      setState(result)
      setLoadError(null)
      const changed = lastWorkspace.current !== null && lastWorkspace.current !== result.id
      lastWorkspace.current = result.id
      if (changed) {
        choose(result.registered ? 'pantry' : 'start', true)
        setShowMore(false)
        setReplyDrafts({})
      }
      if (manual || changed) setError(null)
      observe.current(result, manual && !result.busy)
      if (result.registered === false) setSelected(current => current === 'join' ? current : 'start')
    } catch (cause) {
      if (!active.current || request !== latestRead.current) return true
      setLoadError(errorText(cause, locale))
      if (cause instanceof ApiError && [401, 403].includes(cause.status)) {
        setState(null)
        setReplyDrafts({})
        choose('start', true)
        observe.current(null)
        return false
      }
      return true
    }
    return true
  }

  useEffect(() => {
    active.current = true
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    async function poll() {
      const keepPolling = await readWorkspace()
      if (!stopped && keepPolling) timer = setTimeout(poll, 1500)
    }
    void poll()
    return () => { stopped = true; active.current = false; latestRead.current++; clearTimeout(timer) }
  }, [locale, hasAccount])

  useEffect(() => {
    if (!state || busy || !awaitingResult.current) return
    awaitingResult.current = false
    const results = resultsRef.current
    results?.focus({ preventScroll: true })
    const controls = results?.previousElementSibling
    if (results && controls && results.getBoundingClientRect().top > controls.getBoundingClientRect().top + 1) {
      results.scrollIntoView({ block: 'start' })
    }
  }, [state, busy])

  async function act(body: object, receipt?: File) {
    if (!state || busy || inFlight.current) return
    inFlight.current = true
    // The tab can unmount before the server acknowledges this submission.
    observe.current({ ...state, busy: true })
    // A poll started before this submission must not replace the new job's state.
    latestRead.current++
    setSending(true)
    setError(null)
    setConfirmation(false)
    try {
      const result = receipt ? await uploadReceipt(state.id, receipt) : await workspaceAction(state.id, body)
      if (!active.current) return
      setState(current => ({ ...current, ...result }))
      observe.current(result, !result.busy)
      awaitingResult.current = 'kind' in body && body.kind !== 'callback' && body.kind !== 'reply'
    } catch (cause) {
      if (!active.current) return
      setError(errorText(cause, locale))
      if (cause instanceof ApiError && cause.status === 401) {
        setState(null)
        observe.current(null)
      }
    } finally {
      inFlight.current = false
      if (active.current) setSending(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (selected !== feature.command) return
    const text = commandText(feature, value, extra)
    if (text === null) { setError(w(locale, 'invalidRequest')); return }
    if (feature.confirm && !confirmation) { setConfirmation(true); return }
    if (feature.kind === 'photo') {
      if (!isReceipt(file)) { setError(w(locale, 'receiptHint')); return }
      void act({ kind: 'photo' }, file)
    } else {
      void act({ kind: feature.kind ?? 'command', command: feature.command, text })
    }
  }

  async function refreshResults() {
    setRefreshing(true)
    try {
      await readWorkspace(true)
    } finally {
      if (active.current) setRefreshing(false)
    }
  }
  function renderCard(card: WorkspaceCard, latest = false) {
    return <Card key={card.id} card={card} locale={locale} busy={busy} latest={latest} act={body => void act(body)} reply={replyDrafts[card.id] ?? ''} setReply={reply => setReplyDrafts(current => ({ ...current, [card.id]: reply }))} />
  }
  return <main className="page workspace-page">
    <section className="page-heading"><h1 tabIndex={-1}>{w(locale, 'kitchen')}</h1><p>{w(locale, registered ? 'subtitle' : 'onboarding')}</p></section>
    <div className="workspace-categories" role="group" aria-label={w(locale, 'categories')}>
      {groups.filter(group => available.some(item => item.group === group.key)).map(group =>
        <button key={group.key} type="button" disabled={busy || !state} aria-pressed={feature.group === group.key}
          onClick={() => { if (feature.group !== group.key) choose(available.find(item => item.group === group.key)!.command) }}>
          <Icon name={group.icon} size={20} /><span>{w(locale, group.key)}</span>
        </button>,
      )}
    </div>
    <div className="workspace-layout">
      <section className="workspace-controls" aria-label={w(locale, 'kitchen')}>
        <div className="workspace-control-heading"><h2>{w(locale, category.key)}</h2><p>{w(locale, category.hint)}</p></div>
        <div className="workspace-feature-picker" role="group" aria-label={w(locale, 'feature')}>
          <div className="workspace-feature-grid">{categoryFeatures.filter(item => !item.extra).map(item => <button key={item.command} type="button" disabled={busy || !state} aria-pressed={feature.command === item.command} onClick={() => choose(item.command)}><Icon name={featureIcons[item.command]} size={20} /><span>{w(locale, item.command)}</span></button>)}</div>
          {extraFeatures.length > 0 && <><button className="disclosure-button" type="button" disabled={busy || !state} aria-expanded={showMore} aria-controls="more-kitchen-actions" onClick={() => setShowMore(current => !current)}><span>{w(locale, showMore ? 'fewerActions' : 'moreActions')}</span><Icon name="arrow" size={18} /></button><div id="more-kitchen-actions" className="workspace-feature-grid secondary-features" hidden={!showMore}>{extraFeatures.map(item => <button key={item.command} type="button" disabled={busy || !state} aria-pressed={feature.command === item.command} onClick={() => choose(item.command)}><Icon name={featureIcons[item.command]} size={18} /><span>{w(locale, item.command)}</span></button>)}</div></>}
        </div>
        {(feature.input || feature.kind === 'photo') && <div className="workspace-selected"><h3>{w(locale, feature.command)}</h3></div>}
        <form onSubmit={submit} onChange={() => { setConfirmation(false); setError(null) }}>
          <fieldset className="workspace-action" disabled={busy || !state || selected !== feature.command}>
            <legend>{w(locale, feature.command)}</legend>
            <div className="workspace-fields" key={feature.command}>
              <KitchenFields feature={feature} locale={locale} providers={data?.availableProviders ?? []}
                value={value} extra={extra} file={file} setValue={setValue} setExtra={setExtra} setFile={setFile} />
            </div>
            {needsFoodId(feature.input) && <div className="workspace-field-help"><p>{w(locale, 'foodIdHint')}</p><button type="button" className="disclosure-button" onClick={() => void act({ kind: 'command', command: 'pantry', text: '' })}>{w(locale, 'openPantry')}<Icon name="arrow" size={16} /></button></div>}
            {confirmation && selected === feature.command && <div className="workspace-confirm" role="alert"><strong>{w(locale, 'confirm')}</strong><p>{w(locale, 'confirmHint')}</p><p>{w(locale, feature.command)} {value} {extra}</p><button type="button" className="button secondary" onClick={() => setConfirmation(false)}>{w(locale, 'cancel')}</button></div>}
            <button className="button primary workspace-submit" type="submit"><Icon name={confirmation ? 'check' : featureIcons[feature.command]} size={20} /><span>{w(locale, !state ? 'connecting' : busy ? 'working' : confirmation ? 'confirmAction' : feature.command)}</span></button>
          </fieldset>
        </form>
        {error && <p className="workspace-error" role="alert">{error}</p>}
        <div className="workspace-operation" role="status">{busy && <><span className="spinner" aria-hidden="true" /><span>{w(locale, 'loading')}</span></>}</div>
        {cards.length > 0 && <button type="button" className="disclosure-button activity-link" onClick={() => { resultsRef.current?.focus(); resultsRef.current?.scrollIntoView({ block: 'start' }) }}>{w(locale, 'viewActivity')}<Icon name="arrow" size={18} /></button>}
      </section>
      <section ref={resultsRef} tabIndex={-1} className="workspace-results" aria-label={w(locale, 'results')} aria-busy={busy}>
        <div className="workspace-results-heading"><h2>{w(locale, 'results')}</h2><button className="button secondary compact" type="button" disabled={refreshing} onClick={() => void refreshResults()}><Icon name="refresh" size={16} />{w(locale, refreshing ? 'working' : 'refresh')}</button></div>
        {loadError && <p className="workspace-error" role="alert">{loadError}</p>}
        {state?.error && <p className="workspace-error" role="alert">{state.error}</p>}
        <div role="status">{state?.notices.map((notice, index) => <p className="workspace-notice" key={index}>{notice}</p>)}</div>
        {!cards.length && !loadError && <div className="workspace-empty"><span className="icon-disc"><Icon name="receipt" size={24} /></span>{busy || !state ? <><strong>{w(locale, busy ? 'working' : 'connecting')}</strong><div className="loading-track" aria-hidden="true" /></> : <p>{w(locale, 'empty')}</p>}</div>}
        {cards[0] && renderCard(cards[0], true)}
        {cards.length > 1 && <details className="workspace-history"><summary>{w(locale, 'earlierResults')} <span className="history-count">{cards.length - 1}</span><Icon name="arrow" size={18} /></summary>{cards.slice(1).map(card => renderCard(card))}</details>}
      </section>
    </div>
  </main>
}
