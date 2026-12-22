import catalog from '../../app/kitchen_commands.json' with { type: 'json' }
import type { WorkspaceKey } from './workspace-copy'

export type KitchenCommand = keyof typeof catalog.actions
export const groups = [
  { key: 'pantryGroup', hint: 'pantryHint', icon: 'pantry' },
  { key: 'mealsGroup', hint: 'mealsHint', icon: 'recipes' },
  { key: 'householdGroup', hint: 'householdHint', icon: 'household' },
  { key: 'settingsGroup', hint: 'settingsHint', icon: 'sliders' },
] as const

const inputs = ['text', 'item', 'correct', 'snooze', 'plan', 'member', 'code', 'groupId', 'filter', 'invite', 'hour', 'language', 'provider', 'zone'] as const
export type Feature = {
  command: KitchenCommand
  group: typeof groups[number]['key']
  input?: typeof inputs[number]
  kind?: 'text' | 'photo'
  extra?: boolean
  confirm?: boolean
}

// JSON imports widen string literals. Validate the form and group once at the boundary.
export const features: Feature[] = (Object.keys(catalog.actions) as KitchenCommand[]).map(command => {
  const spec = catalog.actions[command]
  const group = groups.find(item => item.key === spec.group)
  const input = 'input' in spec ? inputs.find(name => name === spec.input) : undefined
  const kind = 'kind' in spec ? spec.kind : undefined
  if (!group || ('input' in spec && !input) || (kind !== undefined && kind !== 'photo' && kind !== 'text')) {
    throw new Error(`Unsupported Kitchen action: ${command}`)
  }
  return { ...spec, command, group: group.key, input, kind }
})

export const { limits } = catalog
export const categories = catalog.categories as WorkspaceKey[]
export const needsFoodId = (input: Feature['input']) => input === 'item' || input === 'correct' || input === 'snooze'

export function isReceipt(file: File | null): file is File {
  return !!file && file.size > 0 && file.size <= limits.imageBytes && ['image/jpeg', 'image/png'].includes(file.type)
}

const maxId = BigInt(limits.maxId)
function validId(input: Feature['input'], value: string): boolean {
  const raw = needsFoodId(input) ? value.replace(/^#/, '') : value
  if (input === 'groupId') return /^-?[0-9]{1,19}$/.test(raw) && BigInt(raw) >= -maxId - 1n && BigInt(raw) <= maxId
  return /^[0-9]{1,19}$/.test(raw) && BigInt(raw) > 0n && BigInt(raw) <= maxId
}

function inRange(value: string, { min, max }: { min: number; max: number }) {
  return /^[0-9]+$/.test(value) && Number(value) >= min && Number(value) <= max
}

/** Keep IDs as decimal strings all the way to the Python command parser. */
export function commandText({ input, command }: Feature, value: string, extra: string): string | null {
  if (!input) return ''
  const first = value.trim()
  const second = extra.trim()
  if (needsFoodId(input) || input === 'member' || input === 'groupId') {
    if (!validId(input, first)) return null
    if (input === 'correct') return second ? `${first} ${second}` : null
    if (input === 'snooze') return inRange(second, limits.snooze) ? `${first} ${second}` : null
  }
  if ((input === 'hour' || input === 'plan') && !inRange(first, limits[input])) return null
  if (input === 'code' && /\s/.test(first)) return null
  if (!first && command !== 'prefs' && input !== 'filter' && input !== 'invite') return null
  return first
}
