import { useCallback, useEffect, useState, type ReactNode } from 'react'
import {
  ArrowDownAZ,
  ArrowUpAZ,
  ChevronRight,
  Database,
  Folder,
  FolderOpen,
  ListOrdered,
  Search,
  Upload,
  PanelLeftClose,
} from 'lucide-react'
import { SidebarFrame } from './SidebarFrame'

export type NodeSort = 'configured' | 'asc' | 'desc'
const order = {
  configured: { icon: ListOrdered, title: '目前依設定順序，點選按名稱遞增', next: 'asc' },
  asc: { icon: ArrowDownAZ, title: '目前按名稱遞增，點選按名稱遞減', next: 'desc' },
  desc: { icon: ArrowUpAZ, title: '目前按名稱遞減，點選恢復設定順序', next: 'configured' },
} as const

type Props = {
  nodes: { id: string; name: string; projects: { id: string; name: string }[] }[]
  active: string
  nodeId?: string
  revisions: ReactNode
  connected: boolean
  collapse: () => void
  onImport: (nodeId: string) => void
  go: (id: string) => void
  sortMode: NodeSort
  setSortMode: (mode: NodeSort) => void
}
export function Sidebar({
  revisions,
  nodes,
  active,
  nodeId,
  connected,
  collapse,
  onImport,
  go,
  sortMode,
  setSortMode,
}: Props) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set())
  const [revisionsOpen, setRevisionsOpen] = useState(true)
  const [selected, setSelected] = useState<string>()
  const [search, setSearch] = useState('')
  const [hiddenMatches, setHiddenMatches] = useState<Set<string>>(new Set())
  // The catalog remounts on navigation, and collapsing removes the sticky header.
  const revealProject = useCallback(
    (button: HTMLButtonElement | null) => {
      const viewport = button?.closest('nav')?.getBoundingClientRect()
      if (!button || !viewport) return
      const row = button.getBoundingClientRect()
      const bottom = row.bottom + (revisionsOpen ? row.height : 0)
      if (row.top < viewport.top || bottom > viewport.bottom) {
        button.scrollIntoView({ block: revisionsOpen ? 'center' : 'nearest' })
      }
    },
    [revisionsOpen],
  )
  useEffect(() => {
    if (nodeId) {
      setExpanded((old) => new Set(old).add(nodeId))
      setSelected(nodeId)
      setRevisionsOpen(true)
      setSearch('')
    }
  }, [nodeId, active])
  const query = search.trim().toLowerCase()
  const { icon: SortIcon, title, next } = order[sortMode]
  const sort = (a: { name: string }, b: { name: string }) =>
    a.name.localeCompare(b.name, 'zh-TW', { numeric: true }) * (sortMode === 'desc' ? -1 : 1)
  const matches = nodes
    .map((n) => ({
      ...n,
      projects: n.projects.filter((p) => p.name.toLowerCase().includes(query)).sort(sort),
    }))
    .filter((n) => !query || n.projects.length)
  if (sortMode !== 'configured') matches.sort(sort)
  return (
    <SidebarFrame collapse={collapse}>
      <div className="brand">
        <img src="./mark.svg" width="32" alt="" />
        <span>DRM_Revision</span>
        <button className="icon" aria-label="收合側欄" onClick={collapse}>
          <PanelLeftClose />
        </button>
      </div>
      <div className="tools">
        <button
          className="primary"
          onClick={() => onImport(selected ?? '')}
          aria-label="匯入 CPreport / JSON"
          disabled={!connected}
        >
          <Upload />
          匯入
          <span className="import-formats">CPreport / JSON</span>
        </button>
        <div className="search">
          <Search />
          <input
            type="search"
            aria-label="搜尋專案"
            placeholder="搜尋專案"
            value={search}
            onChange={(e) => {
              setHiddenMatches(new Set())
              setSearch(e.target.value)
            }}
          />
        </div>
      </div>
      <div className="tree-heading">
        專案列表
        <button
          className="icon"
          aria-label="切換排序"
          title={title}
          onClick={() => setSortMode(next)}
        >
          <SortIcon />
        </button>
      </div>
      <nav aria-label="專案列表">
        {matches.map((n) => {
          const open = query ? !hiddenMatches.has(n.id) : expanded.has(n.id)
          return (
            <div key={n.id}>
              <button
                className="node"
                title={n.name}
                aria-expanded={open}
                onClick={() => {
                  setSelected(n.id)
                  if (query) {
                    const hidden = new Set(hiddenMatches)
                    if (open) hidden.add(n.id)
                    else hidden.delete(n.id)
                    setHiddenMatches(hidden)
                    return
                  }
                  const next = new Set(expanded)
                  if (open) next.delete(n.id)
                  else next.add(n.id)
                  setExpanded(next)
                }}
              >
                <ChevronRight className={open ? 'rotated' : ''} />
                {open ? <FolderOpen /> : <Folder />}
                <span>{n.name}</span>
                <small>{n.projects.length}</small>
              </button>
              {open && (
                <div className="projects">
                  {n.projects.map((p) => {
                    const current = active === p.id
                    const showRevisions = current && revisionsOpen
                    return (
                      <div key={p.id}>
                        <button
                          ref={current ? revealProject : undefined}
                          className="project"
                          title={p.name}
                          aria-current={current ? 'page' : undefined}
                          aria-expanded={showRevisions}
                          onClick={() => {
                            if (current) setRevisionsOpen((shown) => !shown)
                            else go(p.id)
                          }}
                        >
                          <ChevronRight className={showRevisions ? 'rotated' : ''} />
                          <span>{p.name}</span>
                        </button>
                        {showRevisions && revisions}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
        {!matches.length && (
          <p>{query ? '找不到符合的專案' : connected ? '尚無專案' : '尚未載入'}</p>
        )}
      </nav>
      <div className="env">
        <Database />
        開發測試環境<span>v0.1.0</span>
      </div>
    </SidebarFrame>
  )
}
