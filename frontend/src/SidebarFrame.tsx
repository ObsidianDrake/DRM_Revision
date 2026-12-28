import { useEffect, useRef, useState, type ReactNode } from 'react'

const preference = 'DRM_Revision.sidebar.width'

function savedWidth() {
  try {
    const value = Number(localStorage.getItem(preference))
    if (Number.isSafeInteger(value) && value > 0) return value
  } catch {
    // Resizing also works when browser storage is unavailable.
  }
}

type Props = { children: ReactNode; collapse: () => void }

export function SidebarFrame({ children, collapse }: Props) {
  const [viewport, setViewport] = useState(window.innerWidth)
  const [preferred, setPreferred] = useState(savedWidth)
  const [preview, setPreview] = useState<number>()
  const drag = useRef<{ id: number; x: number; width: number }>()

  useEffect(() => {
    const resize = () => setViewport(window.innerWidth)
    window.addEventListener('resize', resize)
    resize()
    return () => window.removeEventListener('resize', resize)
  }, [])

  const maximum = Math.floor(viewport / 2)
  const minimum = Math.min(200, Math.floor(viewport * 0.4))
  const initial = Math.min(340, Math.max(248, Math.round(viewport * 0.2)))
  const width = Math.min(maximum, Math.max(minimum, preferred ?? initial))
  const requested = preview ?? width
  const visible = requested < minimum ? 0 : Math.min(requested, maximum)

  function commit(next: number) {
    if (next < minimum) {
      collapse()
      return
    }
    const size = Math.min(next, maximum)
    setPreferred(size)
    try {
      localStorage.setItem(preference, String(size))
    } catch {
      // Keep the preference for this session.
    }
  }

  function stopDrag() {
    drag.current = undefined
    setPreview(undefined)
  }

  return (
    <>
      <aside id="project-sidebar" hidden={!visible} style={{ width: visible }}>
        {children}
      </aside>
      <div
        role="separator"
        tabIndex={0}
        aria-label="調整側欄寬度"
        aria-controls="project-sidebar"
        aria-orientation="vertical"
        aria-valuemin={0}
        aria-valuemax={maximum}
        aria-valuenow={visible}
        aria-valuetext={visible ? visible + ' 像素' : '已收合'}
        title="拖曳調整側欄寬度，向左拖到底可收合"
        className={'sidebar-divider' + (preview === undefined ? '' : ' dragging')}
        style={{ left: visible }}
        onPointerDown={(event) => {
          if (event.button !== 0 || !event.isPrimary || drag.current) return
          event.currentTarget.setPointerCapture(event.pointerId)
          drag.current = { id: event.pointerId, x: event.clientX, width }
          setPreview(width)
        }}
        onPointerMove={(event) => {
          const start = drag.current
          if (start?.id === event.pointerId) {
            setPreview(Math.round(start.width + event.clientX - start.x))
          }
        }}
        onPointerUp={(event) => {
          const start = drag.current
          if (start?.id !== event.pointerId) return
          stopDrag()
          if (event.clientX !== start.x) commit(Math.round(start.width + event.clientX - start.x))
        }}
        onLostPointerCapture={(event) => {
          if (drag.current?.id === event.pointerId) stopDrag()
        }}
        onKeyDown={(event) => {
          if (drag.current) return
          if (event.key === 'ArrowLeft') commit(width - 16)
          else if (event.key === 'ArrowRight') commit(width + 16)
          else if (event.key === 'Home' || event.key === 'Enter') collapse()
          else if (event.key === 'End') commit(maximum)
          else return
          event.preventDefault()
        }}
      />
    </>
  )
}
