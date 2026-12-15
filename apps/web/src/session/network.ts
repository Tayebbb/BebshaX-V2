import { useSyncExternalStore } from 'react'
import { isOffline } from '../api/errors'

function subscribe(listener: () => void) {
  window.addEventListener('online', listener)
  window.addEventListener('offline', listener)
  return () => {
    window.removeEventListener('online', listener)
    window.removeEventListener('offline', listener)
  }
}

const online = () => !isOffline()
export const useOnline = () => useSyncExternalStore(subscribe, online, () => true)
