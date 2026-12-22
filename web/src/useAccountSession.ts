import { useEffect, useRef, useState } from 'react'
import { ApiError, loadAccount } from './api'
import type { AccountData, WorkspaceState } from './types'

type AccountState =
  | { status: 'loading' | 'failed' | 'onboarding'; data: null }
  | { status: 'ready'; data: AccountData }

type WorkspaceSnapshot = Pick<WorkspaceState, 'id' | 'busy' | 'registered' | 'membershipVersion'>

export function useAccountSession(resetHousehold: () => void, reportRefresh: (failed: boolean) => void) {
  const [account, setAccount] = useState<AccountState>({ status: 'loading', data: null })
  const latestRead = useRef(0)
  const membership = useRef(0)
  // Keep the last observation across tab changes, including a job that finishes
  // while the user is looking at Home or Account.
  const workspace = useRef<WorkspaceSnapshot | null>(null)

  function invalidate() {
    membership.current++
    latestRead.current++
    resetHousehold()
  }

  function loseAccess() {
    invalidate()
    setAccount({ status: 'onboarding', data: null })
  }

  async function refresh(replace = false) {
    const request = ++latestRead.current
    if (replace) setAccount({ status: 'loading', data: null })
    try {
      const data = await loadAccount()
      if (request !== latestRead.current) return
      if (!replace && account.data && account.data.membershipVersion !== data.membershipVersion) {
        invalidate()
      }
      setAccount({ status: 'ready', data })
      if (!replace) reportRefresh(false)
    } catch (cause) {
      if (request !== latestRead.current) return
      if (cause instanceof ApiError && [401, 403].includes(cause.status)) {
        loseAccess()
      } else if (replace) {
        setAccount({ status: 'failed', data: null })
      } else {
        reportRefresh(true)
      }
    }
  }

  useEffect(() => {
    void refresh(true)
    return () => { latestRead.current++ }
  }, [])

  function observeWorkspace(next: WorkspaceSnapshot | null, force = false) {
    const previous = workspace.current
    const registered = next?.registered ?? previous?.registered ?? !!account.data
    workspace.current = next && { id: next.id, busy: next.busy, registered }
    if (!next || !registered) {
      if (account.data) loseAccess()
      return
    }
    const changed = (previous !== null && previous.id !== next.id)
      || (!!account.data && !!next.membershipVersion && next.membershipVersion !== account.data.membershipVersion)
    if (changed) {
      invalidate()
      void refresh(true)
    } else if (force || previous?.registered === false || (previous?.busy && !next.busy)
      || (!previous && !account.data)) {
      void refresh(!account.data)
    }
  }

  async function update<T>(
    perform: (version: string) => Promise<T>,
    apply?: (current: AccountData) => AccountData,
  ): Promise<T | undefined> {
    if (!account.data) return
    const original = membership.current
    let result: T
    try {
      result = await perform(account.data.membershipVersion)
    } catch (cause) {
      if (original !== membership.current) return
      if (!(cause instanceof ApiError)) throw cause
      if (cause.status === 401) loseAccess()
      else if (cause.status === 412) {
        invalidate()
        void refresh(true)
      } else throw cause
      return
    }
    if (original !== membership.current) return
    if (apply) {
      // A read begun before the write completed can still carry the old values.
      latestRead.current++
      setAccount(current => current.data ? { status: 'ready', data: apply(current.data) } : current)
    }
    return result
  }

  return { ...account, refresh, observeWorkspace, update }
}
