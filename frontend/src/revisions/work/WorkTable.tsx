import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import type { Tool } from '../data'

const minimum = 320
const maximum = 600
const initial = 360
const typeWidth = 88
const minimumRule = 128
const minimumActions = 116
const preference = 'DRM_Revision.work.width.'

function savedWidth(id: string) {
  try {
    const width = Number(localStorage.getItem(preference + id))
    if (Number.isInteger(width) && width >= minimum && width <= maximum) return width
  } catch {
    // Browser storage is optional.
  }
}

function clamp(width: number, limit: number) {
  return Math.max(minimum, Math.min(limit, Math.round(width)))
}

function columnLayout(
  tools: Tool[],
  widths: Record<string, number | undefined>,
  available: number,
) {
  // Let Note wrap before making the tools scroll. Keep some room for the
  // dividers when possible. Once scrolling is necessary, give Note its usual width.
  const spare = available - minimumRule - typeWidth - tools.length * minimum
  const preferredActions = Math.min(240, Math.max(minimumActions, Math.round(available * 0.2)))
  const actionsWidth =
    spare < minimumActions
      ? preferredActions
      : Math.min(preferredActions, Math.max(minimumActions, spare - 8))
  const room = available - typeWidth - actionsWidth
  const ruleWidth = Math.max(
    minimumRule,
    Math.min(320, Math.round(available * 0.18), room - tools.length * initial),
  )
  // Keep space for editing when the tools cannot fit even at their minimum width.
  const space = room - ruleWidth
  const budget = space < tools.length * minimum ? tools.length * initial : space
  const minWidth = ruleWidth + typeWidth + budget + actionsWidth
  let remaining = budget
  const columns = tools.map((tool, index) => {
    const count = tools.length - index
    const limit = Math.min(maximum, remaining - (count - 1) * minimum)
    const preferred = widths[tool.id] ?? Math.floor(remaining / count)
    // The last tool always ends at the pinned actions, even after a filter change.
    const width = count === 1 ? remaining : clamp(preferred, limit)
    remaining -= width
    return { tool, width, limit }
  })
  return { ruleWidth, columns, minWidth, actionsWidth }
}

type HeadingProps = {
  tool: Tool
  width: number
  resizable: boolean
  limit: number
  preview: (width?: number) => void
  commit: (width?: number) => void
}

function WorkHeading({ tool, width, resizable, limit, preview, commit }: HeadingProps) {
  const drag = useRef<{ id: number; x: number; width: number }>()
  return (
    <th scope="col" className="work-heading" style={{ width: resizable ? width : undefined }}>
      <strong title={tool.name}>{tool.name}</strong>
      <div className="work-layout">
        <div className="owner-line">
          <span>Owner</span>
          <span>Status</span>
          <span>QA</span>
        </div>
        <span>Review</span>
      </div>
      {resizable && (
        <div
          className="work-divider"
          role="separator"
          tabIndex={0}
          aria-label={'調整 ' + tool.name + ' 欄寬'}
          aria-orientation="vertical"
          aria-valuemin={minimum}
          aria-valuemax={limit}
          aria-valuenow={width}
          aria-valuetext={width + ' 像素'}
          title={`拖曳或按左右方向鍵調整欄寬（${minimum}～${limit}px），按兩下還原預設寬度`}
          onPointerDown={(event) => {
            if (event.button !== 0 || !event.isPrimary || drag.current) return
            event.currentTarget.setPointerCapture(event.pointerId)
            drag.current = { id: event.pointerId, x: event.clientX, width }
          }}
          onPointerMove={(event) => {
            const start = drag.current
            if (start?.id === event.pointerId)
              preview(clamp(start.width + event.clientX - start.x, limit))
          }}
          onPointerUp={(event) => {
            const start = drag.current
            if (start?.id !== event.pointerId) return
            if (event.clientX !== start.x)
              commit(clamp(start.width + event.clientX - start.x, limit))
          }}
          onLostPointerCapture={(event) => {
            if (drag.current?.id !== event.pointerId) return
            drag.current = undefined
            preview()
          }}
          onDoubleClick={() => commit()}
          onKeyDown={(event) => {
            if (drag.current) return
            if (event.key === 'ArrowLeft') commit(clamp(width - 8, limit))
            else if (event.key === 'ArrowRight') commit(clamp(width + 8, limit))
            else if (event.key === 'Home') commit(minimum)
            else if (event.key === 'End') commit(limit)
            else if (event.key === 'Enter') commit()
            else return
            event.preventDefault()
          }}
        />
      )}
    </th>
  )
}

type Props = { tools: Tool[]; children: ReactNode }

// Keep the body as a stable child while the pointer moves across the header.
export function WorkTable({ tools, children }: Props) {
  const table = useRef<HTMLTableElement>(null)
  const [available, setAvailable] = useState(0)
  const [widths, setWidths] = useState(() =>
    Object.fromEntries(tools.map(({ id }) => [id, savedWidth(id)])),
  )
  const [preview, setPreview] = useState<{ id: string; width: number }>()

  useLayoutEffect(() => {
    // Observe the scroll container, since the table itself can grow wider than it.
    const grid = table.current?.parentElement
    if (!grid) return
    const measure = () => setAvailable(grid.clientWidth)
    const observer = new ResizeObserver(measure)
    observer.observe(grid)
    measure()
    return () => observer.disconnect()
  }, [])

  function commit(id: string, width?: number) {
    setWidths((current) => ({ ...current, [id]: width }))
    try {
      if (width === undefined) localStorage.removeItem(preference + id)
      else localStorage.setItem(preference + id, String(width))
    } catch {
      // Keep the current layout even when persistence is disabled.
    }
  }

  const { ruleWidth, columns, minWidth, actionsWidth } = columnLayout(
    tools,
    preview ? { ...widths, [preview.id]: preview.width } : widths,
    available,
  )
  const style = { minWidth, '--actions-width': actionsWidth + 'px', '--tool-max': maximum + 'px' }
  return (
    <table ref={table} style={style}>
      <thead>
        <tr>
          <th scope="col" style={{ width: columns.length ? ruleWidth : undefined }}>
            Rule Name
          </th>
          <th scope="col" style={{ width: typeWidth }}>
            Type
          </th>
          {columns.map(({ tool, width, limit }, index) => (
            <WorkHeading
              key={tool.id}
              tool={tool}
              resizable={index < columns.length - 1}
              width={width}
              limit={limit}
              preview={(size) =>
                setPreview(size === undefined ? undefined : { id: tool.id, width: size })
              }
              commit={(size) => commit(tool.id, size)}
            />
          ))}
          <th scope="col" className="rule-actions-heading">
            <div>
              <span>Note</span>
              <span>紀錄</span>
            </div>
          </th>
        </tr>
      </thead>
      {children}
    </table>
  )
}
