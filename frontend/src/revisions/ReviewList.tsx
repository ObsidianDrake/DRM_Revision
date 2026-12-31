import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import {
  Check,
  ChevronLeft,
  ChevronRight,
  FileDiff,
  FileText,
  ListFilter,
  PencilLine,
  Search,
  CalendarDays,
  LoaderCircle,
} from 'lucide-react'
import { ChangeTag, changeLabels, changeTypes } from '../diff/ChangeTag'
import { DescriptionDiff } from '../diff/DescriptionDiff'
import { EditContext, type Guard } from './work/useField'
import { EditStatus } from './work/Feedback'
import { WorkCell } from './work/WorkCell'
import { WorkTable } from './work/WorkTable'
import { RuleActions } from './work/RuleActions'
import './work/work.css'
import { ReportPaths } from './ReportPaths'
import { ReportFileButton } from './ReportPreview'
import {
  useLoad,
  states,
  label,
  type Summary,
  type Tool,
  type Changes,
  type Change,
  type Detail,
} from './data'

function Description({ rid, row, close }: { rid: string; row: Change; close: () => void }) {
  const { data, error } = useLoad<Detail>('revisions/' + rid + '/changes/' + row.id)
  function side(key: 'old' | 'new') {
    const source = data?.sides[key]
    return source && { value: source.body, line: data.location[key] || 0 }
  }
  const annotations = data?.annotations
    .filter((n) => n.kind === 'note' && n.body)
    .map((n) => (
      <section className="rev-annotation" key={n.kind + n.target}>
        <strong>{n.kind}</strong>
        <p>{n.body}</p>
      </section>
    ))
  return (
    <DescriptionDiff
      name={row.name}
      change={row.change}
      before={side('old')}
      after={side('new')}
      close={close}
    >
      {error ? (
        <div role="alert">{error}</div>
      ) : !data ? (
        <LoaderCircle className="spin" />
      ) : data.unsplit !== null ? (
        <div className="rev-reading">
          <small>舊資料 · 缺少 Old / New 標記</small>
          <code>{data.unsplit}</code>
        </div>
      ) : null}
      {annotations}
    </DescriptionDiff>
  )
}

function Rows({
  summary,
  visibleTools,
  guard,
}: {
  summary: Summary
  visibleTools: Tool[]
  guard: Guard
}) {
  const rid = summary.id
  const [editing, setEditing] = useState(false)
  const readOnly = summary.archived || !editing
  const [toolId, setToolId] = useState<string>()
  const tool = visibleTools.find((t) => t.id === toolId) ?? visibleTools[0]
  const [status, setStatus] = useState('')
  const [refresh, setRefresh] = useState(0)
  const grid = useRef<HTMLDivElement>(null)
  const scroll = useRef<{ top: number; left: number }>()
  const [invalidated, invalidate] = useState(false)
  const { track, blocked, phase } = guard
  const edits = useMemo(
    () => ({
      rid,
      readOnly,
      track,
      invalidate: (field: string, value: unknown) => {
        if ((field === 'second' && value === 'required') || (field === 'status' && status))
          invalidate(true)
      },
    }),
    [rid, readOnly, track, status],
  )
  const [kind, setKind] = useState('')
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [selected, select] = useState<Change>()
  const params = new URLSearchParams({ offset: String(offset), limit: '50', q: search })
  if (kind) params.set('change_type', kind)
  // Match the selected tool and its owners before counting and paginating rules.
  if (tool) {
    params.set('tool_id', tool.id)
    if (status) params.set('status', status)
  }
  const { data, error } = useLoad<Changes>('revisions/' + rid + '/changes?' + params, refresh)

  // A structural edit can create a new owner. Re-read its server-assigned versions
  // only when no other field on the page would lose a draft.
  useEffect(() => {
    if (invalidated && !blocked) {
      if (grid.current)
        scroll.current = { top: grid.current.scrollTop, left: grid.current.scrollLeft }
      invalidate(false)
      setRefresh((n) => n + 1)
    }
  }, [invalidated, blocked])
  useLayoutEffect(() => {
    if (data && scroll.current) {
      grid.current?.scrollTo(scroll.current)
      scroll.current = undefined
    }
  }, [data])
  useEffect(() => {
    if (data && offset && offset >= data.total) setOffset(Math.max(0, offset - 50))
  }, [data, offset])

  function workCell(row: Change) {
    if (!tool) return null
    const work = row.work.find((w) => w.tool_id === tool.id)
    return work ? (
      <WorkCell key={work.id} tool={tool} work={work} readOnly={readOnly} />
    ) : (
      <td>—</td>
    )
  }

  return (
    <EditContext.Provider value={edits}>
      <div className="rev-filters">
        {visibleTools.length > 1 && (
          <div className="work-tools" role="group" aria-label="EDA 工具">
            {visibleTools.map((t) => (
              <button
                key={t.id}
                type="button"
                aria-pressed={tool.id === t.id}
                disabled={blocked}
                onClick={() => {
                  if (tool.id === t.id) return
                  setEditing(false)
                  // A quick switch back must not mount fields from the pre-edit list response.
                  setRefresh((n) => n + 1)
                  scroll.current = undefined
                  setToolId(t.id)
                  setOffset(0)
                }}
              >
                {t.name}
              </button>
            ))}
          </div>
        )}
        <div className="rev-toggle">
          {(['', ...changeTypes] as const).map((k) => (
            <button
              key={k}
              disabled={blocked}
              aria-pressed={kind === k}
              onClick={() => {
                setOffset(0)
                setKind(k)
              }}
            >
              {k ? changeLabels[k] : '全部'}{' '}
              <span>
                {k
                  ? summary.counts[k] || 0
                  : Object.values(summary.counts).reduce((a, b) => a + b, 0)}
              </span>
            </button>
          ))}
        </div>
        {tool && (
          <div className="work-filters">
            <ListFilter />
            <select
              aria-label="篩選 Owner 狀態"
              disabled={blocked}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">全部狀態</option>
              {states.map((s, i) => (
                <option key={s} value={i}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        )}
        <div className="work-actions">
          <div className="search">
            <Search />
            <input
              type="search"
              disabled={blocked}
              aria-label="搜尋 Rule"
              placeholder="搜尋 Rule Name"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setOffset(0)
              }}
            />
          </div>
          {!summary.archived && (
            <button
              type="button"
              className={'work-edit ' + (editing ? 'primary' : 'outline')}
              disabled={blocked}
              title={editing ? '結束編輯並回到唯讀模式' : '開始編輯，變更會即時儲存'}
              onClick={() => setEditing(!editing)}
            >
              {editing ? <Check /> : <PencilLine />}
              {editing ? '結束編輯' : '編輯'}
            </button>
          )}
        </div>
      </div>
      <div className="rev-grid" ref={grid}>
        <WorkTable tool={tool}>
          <tbody>
            {data?.items.map((row) => (
              <tr key={row.id}>
                <th scope="row">
                  <button className="rule-name" title={row.name} onClick={() => select(row)}>
                    {row.change === 'modified' ? <FileDiff /> : <FileText />}
                    <span>{row.name}</span>
                  </button>
                  {['der', 'mtsk'].includes(row.kind) &&
                    !row.name.toLowerCase().startsWith('[' + row.kind + ']') && (
                      <small>{row.kind.toUpperCase()}</small>
                    )}
                </th>
                <td>
                  <ChangeTag change={row.change} />
                </td>
                {workCell(row)}
                <RuleActions
                  rid={rid}
                  row={row}
                  tools={summary.tools}
                  readOnly={readOnly}
                  phase={phase}
                />
              </tr>
            ))}
          </tbody>
        </WorkTable>
        {error ? (
          <div role="alert">{error}</div>
        ) : !data ? (
          <div className="rev-blank">
            <LoaderCircle className="spin" />
          </div>
        ) : !data.items.length ? (
          <div className="rev-blank">
            {search || kind || status ? '沒有符合的 Rule' : '這次改版沒有異動項目'}
          </div>
        ) : null}
      </div>
      <div className="rev-pages">
        <EditStatus phase={phase} readOnly={readOnly} />
        <small>{readOnly ? '點選 Rule 檢視完整描述' : '變更會即時儲存'}</small>
        <span>
          {data?.total ? offset + 1 : 0}–{offset + (data?.items.length || 0)} / {data?.total ?? '…'}
        </span>
        <button
          className="icon"
          aria-label="上一頁"
          disabled={blocked || !offset || !data}
          onClick={() => setOffset(offset - 50)}
        >
          <ChevronLeft />
        </button>
        <button
          className="icon"
          aria-label="下一頁"
          disabled={blocked || !data || offset + 50 >= data.total}
          onClick={() => setOffset(offset + 50)}
        >
          <ChevronRight />
        </button>
      </div>
      {selected && <Description rid={rid} row={selected} close={() => select(undefined)} />}
    </EditContext.Provider>
  )
}

export function ReviewList({
  rid,
  nodeTools,
  guard,
}: {
  rid: string
  nodeTools: Tool[]
  guard: Guard
}) {
  const { data, error } = useLoad<Summary>('revisions/' + rid)
  if (!data) return <div className="empty">{error || '載入版本中…'}</div>
  // Keep the full import snapshot for history, even when a tool is disabled.
  const enabled = new Set(nodeTools.map((t) => t.id))
  const visibleTools = data.tools.filter((t) => enabled.has(t.id))
  return (
    <div className="rev-report">
      <div className="rev-top">
        <h2 title={label(data)}>{label(data)}</h2>
        {data.source === 'legacy' && <small>Legacy</small>}
        {data.files.map((file) => (
          <ReportFileButton key={file.id} rid={rid} file={file} />
        ))}
      </div>
      <div className="rev-deadlines">
        <CalendarDays />
        {visibleTools.length ? '到期日' : '此版本的工具目前皆未啟用，原有工作紀錄已保留。'}
        {visibleTools.map((t) => (
          <span key={t.id}>
            {t.name} {t.due_on || '未設定'}
          </span>
        ))}
        <ReportPaths source={data} />
      </div>
      {data.warnings.map((w) => (
        <div key={w} className="warning">
          {w}
        </div>
      ))}
      {data.state === 'incomplete' && !data.warnings.length && (
        <div className="warning">此版本的來源或筆數有缺漏，請核對遷移報告。</div>
      )}
      <Rows summary={data} visibleTools={visibleTools} guard={guard} />
    </div>
  )
}
