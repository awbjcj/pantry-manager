import { useEffect, useState } from 'react'
import { Icon } from './Icon'
import { languageNames, type Locale } from './i18n'
import { categories, isReceipt, limits, needsFoodId, type Feature } from './kitchen'
import { w } from './workspace-copy'

function ReceiptPicker({ file, onChange, locale }: { file: File | null; onChange: (file: File | null) => void; locale: Locale }) {
  const [preview, setPreview] = useState('')
  useEffect(() => {
    if (!isReceipt(file)) { setPreview(''); return }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  return <label className="receipt-picker">
    {preview ? <img className="receipt-preview" src={preview} alt="" onError={() => setPreview('')} /> : <span className="icon-disc"><Icon name="receipt" /></span>}
    <strong>{w(locale, 'choosePhoto')}</strong>
    <input type="file" accept="image/jpeg,image/png" required aria-label={w(locale, 'choosePhoto')} aria-describedby="receipt-hint" onChange={event => onChange(event.target.files?.[0] ?? null)} />
    <span className="receipt-name">{file?.name ?? w(locale, 'noPhoto')}</span>
    <small id="receipt-hint">{w(locale, 'receiptHint')}</small>
  </label>
}

type Props = {
  feature: Feature
  locale: Locale
  providers: string[]
  value: string
  extra: string
  file: File | null
  setValue: (value: string) => void
  setExtra: (value: string) => void
  setFile: (file: File | null) => void
}

export function KitchenFields({ feature, locale, providers, value, extra, file, setValue, setExtra, setFile }: Props) {
  const { input, command } = feature
  if (feature.kind === 'photo') return <ReceiptPicker file={file} onChange={setFile} locale={locale} />
  if (needsFoodId(input) || input === 'member' || input === 'groupId') {
    const label = input === 'member' || input === 'groupId' ? input : 'item'
    return <>
      <label>{w(locale, label)}
        <input type="text" inputMode={input === 'groupId' ? 'text' : 'numeric'} required value={value} onChange={event => setValue(event.target.value)} />
      </label>
      {input === 'correct' && <label>{w(locale, 'details')}
        <textarea maxLength={limits.text - limits.maxId.length - 2} required value={extra} onChange={event => setExtra(event.target.value)} />
      </label>}
      {input === 'snooze' && <label>{w(locale, 'days')}
        <input type="number" {...limits.snooze} step="1" required value={extra} onChange={event => setExtra(event.target.value)} />
      </label>}
    </>
  }
  if (input === 'plan' || input === 'hour') return <label>{w(locale, input === 'plan' ? 'days' : 'digest_at')}
    <input type="number" {...limits[input]} step="1" required value={value} onChange={event => setValue(event.target.value)} />
  </label>
  if (input === 'text') return <label>{w(locale, command === 'add' ? 'addHint' : command === 'prefs' ? 'prefsHint' : 'details')}
    <textarea maxLength={limits.text} required={command !== 'prefs'} value={value} onChange={event => setValue(event.target.value)} />
  </label>
  if (input === 'code' || input === 'zone') return <label>{w(locale, input === 'code' ? 'code' : 'tz')}
    <input required maxLength={150} placeholder={input === 'zone' ? 'America/New_York' : undefined} value={value} onChange={event => setValue(event.target.value)} />
  </label>
  if (input === 'filter') return <label>{w(locale, 'filter')}
    <select value={value} onChange={event => setValue(event.target.value)}>
      <option value="">{w(locale, 'all')}</option>
      <option value="week">{w(locale, 'due')}</option>
      <option value="expired">{w(locale, 'expired')}</option>
      {categories.map(category => <option key={category} value={category}>{w(locale, category === 'pantry' ? 'pantryCategory' : category)}</option>)}
    </select>
  </label>
  if (input === 'invite') return <label>{w(locale, 'mode')}
    <select value={value} onChange={event => setValue(event.target.value)}>
      <option value="">{w(locale, 'single')}</option>
      <option value="family">{w(locale, 'family')}</option>
    </select>
  </label>
  if (input === 'language') return <label>{w(locale, 'lang')}
    <select required value={value} onChange={event => setValue(event.target.value)}>
      <option value="">{w(locale, 'choose')}</option>
      {Object.entries(languageNames).map(([code, name]) => <option key={code} value={code}>{name}</option>)}
    </select>
  </label>
  if (input === 'provider') return <label>{w(locale, 'llm')}
    <select required value={value} onChange={event => setValue(event.target.value)}>
      <option value="">{w(locale, 'choose')}</option>
      {providers.map(provider => <option key={provider} value={provider}>{provider === 'openai' ? 'OpenAI' : provider === 'deepseek' ? 'DeepSeek' : provider[0].toUpperCase() + provider.slice(1)}</option>)}
    </select>
  </label>
  return null
}
