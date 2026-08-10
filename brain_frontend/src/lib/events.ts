import { useEffect, useRef, useState } from 'react'
import { API, TimelineEvent, brainApi } from './api'

export function useCaseEvents(caseId: string | undefined, onEvent: (event: TimelineEvent) => void) {
  const [connection, setConnection] = useState<'offline' | 'connecting' | 'live'>('offline')
  const cursor = useRef(0)
  const callback = useRef(onEvent)
  callback.current = onEvent
  useEffect(() => {
    cursor.current = 0
    if (!caseId) { setConnection('offline'); return }
    let stopped = false
    let source: EventSource | undefined
    let retry: number | undefined
    const deliver = (event: TimelineEvent) => {
      if (event.revision <= cursor.current) return
      cursor.current = event.revision
      callback.current(event)
    }
    const connect = () => {
      if (stopped) return
      setConnection('connecting')
      source = new EventSource(`${API}/cases/${caseId}/events`)
      source.onopen = () => setConnection('live')
      source.onmessage = (message) => deliver(JSON.parse(message.data) as TimelineEvent)
      source.onerror = () => {
        source?.close(); setConnection('offline')
        void brainApi.timeline(caseId, cursor.current).then((result) => result.events.forEach(deliver)).finally(() => {
          if (!stopped) retry = window.setTimeout(connect, 1500)
        })
      }
    }
    connect()
    return () => { stopped = true; source?.close(); if (retry) window.clearTimeout(retry) }
  }, [caseId])
  return connection
}
