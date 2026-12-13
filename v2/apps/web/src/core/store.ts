import { create } from 'zustand'

const TOKEN_KEY = 'newhuman.token'

function readToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

function writeToken(token: string | null): void {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token)
    else window.localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage unavailable: keep in-memory only */
  }
}

interface AuthState {
  token: string | null
  setToken: (token: string) => void
  logout: () => void
}

/** Auth state only. Server state lives in TanStack Query. */
export const useAuthStore = create<AuthState>((set) => ({
  token: readToken(),
  setToken: (token) => {
    writeToken(token)
    set({ token })
  },
  logout: () => {
    writeToken(null)
    set({ token: null })
  },
}))

/** Non-reactive access for the fetch wrapper. */
export function getToken(): string | null {
  return useAuthStore.getState().token
}

/** Clear credentials (used by the client on 401). */
export function clearToken(): void {
  useAuthStore.getState().logout()
}
