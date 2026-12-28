import { useMemo, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import {
  Columns2,
  Rows2,
  FilePlus2,
  FileMinus2,
  GitCompareArrows,
  Maximize2,
  Minimize2,
  FoldVertical,
  UnfoldVertical,
} from 'lucide-react'
import { Modal } from '../Modal'
import { ChangeTag, changeLabels, type ChangeType } from './ChangeTag'
import { compare, collapsible, shorten, type Source, type Version } from './comparison'
import './diff.css'

type Layout = 'inline' | 'split'
const preference = 'DRM_Revision.description.layout'
const icons = { new: FilePlus2, removed: FileMinus2, modified: GitCompareArrows }

function initialLayout(): Layout {
  try {
    const saved = localStorage.getItem(preference)
    if (saved === 'inline' || saved === 'split') return saved
  } catch {
    /* Storage is optional. */
  }
  return matchMedia('(max-width: 760px)').matches ? 'inline' : 'split'
}

function DiffSide({
  version,
  side,
  compact,
}: {
  version: Version
  side: 'old' | 'new'
  compact: boolean
}) {
  const old = side === 'old'
  const label = old ? 'DRM1 · Old' : 'DRM2 · New'
  return (
    <section className={'diff-side ' + side} aria-label={label}>
      <div className="diff-caption">
        <strong>{label}</strong>
        {version.line > 0 && <span>第 {version.line} 行</span>}
      </div>
      <div className="diff-line">
        <span aria-hidden="true" className="diff-sign">
          {old ? '−' : '+'}
        </span>
        <code>
          {version.fragments.map((fragment, i) => {
            if (fragment.changed) return <mark key={i}>{fragment.text}</mark>
            if (!compact || !collapsible(fragment)) return fragment.text
            const [start, end] = shorten(fragment.text)
            return (
              <span key={i}>
                {start}
                <span className="ellipsis" title="已收合相同內容">
                  {' '}
                  …{' '}
                </span>
                {end}
              </span>
            )
          })}
        </code>
      </div>
    </section>
  )
}

type Props = {
  name: string
  change: ChangeType
  before?: Source
  after?: Source
  close: () => void
  children?: ReactNode
}
function singleSide(source?: Source): Version | undefined {
  return source && { line: source.line, fragments: [{ text: source.value, changed: false }] }
}

export function DescriptionDiff({ name, change, before, after, close, children }: Props) {
  const Icon = icons[change]
  const [layout, setLayout] = useState(initialLayout)
  const [expanded, setExpanded] = useState(false)
  const [compact, setCompact] = useState(false)
  const viewport = useRef<HTMLDivElement>(null)
  const pair = useMemo(() => before && after && compare(before, after), [before, after])
  const old = pair?.old ?? singleSide(before)
  const next = pair?.new ?? singleSide(after)
  const parts = pair ? [...pair.old.fragments, ...pair.new.fragments] : []
  const canFold = parts.some((p) => p.changed) && parts.some(collapsible)
  function switchLayout(next: Layout) {
    setLayout(next)
    try {
      localStorage.setItem(preference, next)
    } catch {
      /* The session can still switch layouts. */
    }
  }

  const sizeLabel = expanded ? '還原視窗' : '放大視窗'
  return createPortal(
    <Modal
      title={name + ' · ' + changeLabels[change]}
      className={'description-diff ' + change + (expanded ? ' expanded' : '')}
      close={close}
      closeOnBackdrop
      heading={
        <>
          <Icon className="diff-icon" aria-hidden="true" />
          <h2 title={name}>{name}</h2>
          <ChangeTag change={change} />
          {pair && (
            <div className="diff-toolbar">
              {canFold && (
                <button
                  className="diff-fold"
                  aria-pressed={compact}
                  onClick={() => {
                    viewport.current?.scrollTo(0, 0)
                    setCompact(!compact)
                  }}
                >
                  {compact ? <UnfoldVertical /> : <FoldVertical />}
                  {compact ? '展開全文' : '收合相同內容'}
                </button>
              )}
              <div className="diff-layout" role="group" aria-label="比較版面">
                <button aria-pressed={layout === 'inline'} onClick={() => switchLayout('inline')}>
                  <Rows2 />
                  Inline
                </button>
                <button aria-pressed={layout === 'split'} onClick={() => switchLayout('split')}>
                  <Columns2 />
                  Split
                </button>
              </div>
            </div>
          )}
          <button
            className="icon resize"
            aria-label={sizeLabel}
            title={sizeLabel}
            onClick={() => setExpanded(!expanded)}
          >
            {expanded ? <Minimize2 /> : <Maximize2 />}
          </button>
        </>
      }
    >
      <div
        className={'diff-viewport ' + (pair ? layout : 'single')}
        ref={viewport}
        tabIndex={0}
        role="region"
        aria-label={pair ? '規則描述差異' : '規則描述'}
      >
        {old && <DiffSide version={old} side="old" compact={compact} />}
        {next && <DiffSide version={next} side="new" compact={compact} />}
        {children}
      </div>
    </Modal>,
    document.body,
  )
}
