import { features } from './kitchen'
import type { AccountData, WorkspaceState } from './types'

export const demoMode = import.meta.env.VITE_DEMO_MODE === 'true'

export const demoAccount: AccountData = {
  membershipVersion: 'demo',
  user: {
    telegramId: 1,
    name: 'Alex Chen',
    role: 'owner',
    language: 'en',
    timeZone: 'America/New_York',
    digestHour: 8,
    provider: 'gemini',
  },
  household: { name: 'The Chen kitchen', members: 2, seatCap: 2 },
  plan: {
    tier: 'free',
    status: 'active',
    periodEnd: '2026-09-01T08:00:00',
    renews: false,
    canManage: true,
  },
  quota: { receiptsUsed: 3, receiptsLimit: 5, actionsUsed: 18, actionsLimit: 30 },
  plans: [
    { code: 'free', title: 'Free', stars: 0, kind: 'tier', receipts: 5, actions: 30, seats: 2 },
    { code: 'family_monthly', title: 'Family plan', stars: 500, kind: 'subscription', receipts: 100, actions: 300, seats: 10 },
    { code: 'topup_receipts_50', title: '+50 receipts', stars: 250, kind: 'topup', receipts: 50, actions: 0, seats: null },
    { code: 'topup_actions_150', title: '+150 AI actions', stars: 250, kind: 'topup', receipts: 0, actions: 150, seats: null },
  ],
  availableProviders: ['anthropic', 'deepseek', 'gemini', 'openai'],
  botUsername: 'pantry_manager_bot',
  billingEnabled: true,
  hostedFeaturesEnabled: true,
}

function headers(): HeadersInit {
  const initData = window.Telegram?.WebApp.initData ?? ''
  return {
    Authorization: `tma ${initData}`,
    'Content-Type': 'application/json',
  }
}

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, headers: { ...headers(), ...init?.headers } })
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(body?.error || 'Something went wrong', response.status)
  if (!body || typeof body !== 'object' || Array.isArray(body)) throw new Error('Invalid API response')
  return body as T
}

async function requestWorkspace(path: string, init?: RequestInit): Promise<WorkspaceState> {
  const state = await request<WorkspaceState>(path, init)
  if (typeof state.id !== 'string' || !state.id || typeof state.busy !== 'boolean'
    || !Array.isArray(state.cards) || !Array.isArray(state.notices)) {
    throw new Error('Incomplete workspace response')
  }
  return state
}

export async function loadWorkspace(): Promise<WorkspaceState> {
  const state = await requestWorkspace('/api/workspace')
  const actions = state.availableActions
  if (!Array.isArray(actions) || !features.some(feature => actions.includes(feature.command))) {
    throw new Error('Missing Kitchen actions')
  }
  return state
}

export async function workspaceAction(workspaceId: string, action: object): Promise<WorkspaceState> {
  return requestWorkspace('/api/workspace/actions', {
    method: 'POST', body: JSON.stringify({ ...action, workspaceId, requestId: crypto.randomUUID() }),
  })
}

export async function uploadReceipt(workspaceId: string, file: File): Promise<WorkspaceState> {
  return requestWorkspace('/api/workspace/photo', {
    method: 'POST', body: file,
    headers: { 'Content-Type': file.type, 'X-Workspace-Id': workspaceId, 'X-Request-Id': crypto.randomUUID() },
  })
}

export async function loadAccount(): Promise<AccountData> {
  if (demoMode) return demoAccount
  const account = await request<AccountData>('/api/account')
  if (typeof account.membershipVersion !== 'string' || !account.membershipVersion
    || typeof account.user?.name !== 'string' || !account.household || !account.plan || !account.quota
    || !Array.isArray(account.plans) || !Array.isArray(account.availableProviders)) {
    throw new Error('Incomplete account response')
  }
  return account
}

function accountMutation<T>(path: string, method: 'PATCH' | 'POST', version: string, payload: object) {
  return request<T>(path, {
    method, body: JSON.stringify(payload), headers: { 'X-Membership-Version': version },
  })
}

export async function saveAccount(version: string, payload: object): Promise<void> {
  if (demoMode) return
  await accountMutation('/api/account', 'PATCH', version, payload)
}

export async function createCheckout(version: string, sku: string): Promise<string> {
  if (demoMode) return 'https://t.me/$demo-invoice'
  const result = await accountMutation<{ invoiceUrl: string }>('/api/checkout', 'POST', version, { sku })
  if (!result.invoiceUrl) throw new Error('Missing invoice')
  return result.invoiceUrl
}

export async function cancelRenewal(version: string): Promise<void> {
  if (demoMode) return
  await accountMutation('/api/subscription/cancel', 'POST', version, {})
}
