import { type MouseEvent, type ReactNode, useLayoutEffect, useRef } from 'react'
import { X } from 'lucide-react'

function onBackdrop(event: MouseEvent<HTMLDialogElement>) {
  if (event.target !== event.currentTarget) return false
  const { left, right, top, bottom } = event.currentTarget.getBoundingClientRect()
  const { clientX: x, clientY: y } = event
  return x < left || x >= right || y < top || y >= bottom
}

export function Modal({
  title,
  heading,
  className,
  close,
  locked = false,
  closeOnBackdrop = false,
  children,
}: {
  title: string
  heading?: ReactNode
  className?: string
  close: () => void
  locked?: boolean
  closeOnBackdrop?: boolean
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const startedOutside = useRef(false)
  // Close before removal so the browser restores focus to the trigger.
  useLayoutEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return (
    <dialog
      className={className}
      aria-label={title}
      onPointerDown={(event) => {
        startedOutside.current =
          closeOnBackdrop && !locked && event.button === 0 && onBackdrop(event)
      }}
      onPointerCancel={() => {
        startedOutside.current = false
      }}
      onClick={(event) => {
        // Selecting text can start inside the dialog and end on the backdrop.
        const dismiss = startedOutside.current && !locked && onBackdrop(event)
        startedOutside.current = false
        if (dismiss) close()
      }}
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        if (!locked) close()
      }}
    >
      <header>
        {heading ?? <h2>{title}</h2>}
        <button className="icon" aria-label="關閉" disabled={locked} onClick={close}>
          <X />
        </button>
      </header>
      {children}
    </dialog>
  )
}
