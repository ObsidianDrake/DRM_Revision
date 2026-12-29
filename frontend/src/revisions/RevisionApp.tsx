import { useEffect, useState } from 'react'
import {
  CircleCheck,
  PanelLeftOpen,
  Settings,
  ChevronRight,
  GitBranch,
  Upload,
  PanelsTopLeft,
} from 'lucide-react'
import { Sidebar, type NodeSort } from '../Sidebar'
import { ImportRevision } from './ImportRevision'
import { NodeSettings } from './NodeSettings'
import { ReviewList } from './ReviewList'
import { useWorkGuard } from './work/useField'
import { useLoad, label, type Catalog, type Versions } from './data'
import './revisions.css'

const narrow = () => matchMedia('(max-width: 760px)').matches

function locationState() {
  const match = /^#\/projects\/(\d+)(?:\/revisions\/(\d+))?$/.exec(location.hash)
  return { pid: match?.[1] || '', rid: match?.[2] || '' }
}

export function RevisionApp() {
  const guard = useWorkGuard()
  const { blocked } = guard
  const [{ pid, rid }, setRoute] = useState(locationState)
  const [refresh, setRefresh] = useState(0)
  const [collapsed, collapse] = useState(narrow)
  const [sort, setSort] = useState<NodeSort>('configured')
  const [settings, showSettings] = useState(false)
  const [notice, setNotice] = useState('')
  const [upload, setUpload] = useState<{ initialNode: string; initialProject?: string }>()
  const catalog = useLoad<Catalog>('nodes', `${pid}:${refresh}`)
  const tree = catalog.data
  const needsSetup = tree && !tree.nodes.some((n) => n.enabled && n.tools.length)
  const project = useLoad<Versions>(pid ? 'projects/' + pid + '/revisions' : '', refresh)
  const versions = project.data
  const selected = rid || versions?.current || ''
  const current = versions?.revisions.find((r) => r.id === selected)
  const node = tree?.nodes.find((n) => n.id === versions?.node_id)
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 3000)
    return () => window.clearTimeout(timer)
  }, [notice])
  useEffect(() => {
    const mobile = matchMedia('(max-width: 760px)')
    const resize = () => collapse(mobile.matches)
    mobile.addEventListener('change', resize)
    return () => mobile.removeEventListener('change', resize)
  }, [])
  const reload = () => setRefresh((n) => n + 1)
  useEffect(() => {
    const handler = () => {
      if (blocked) {
        history.replaceState(null, '', '#/projects/' + pid + (rid ? '/revisions/' + rid : ''))
        setNotice('仍有未完成的變更，請先確認儲存結果。')
      } else setRoute(locationState())
    }
    window.addEventListener('hashchange', handler)
    return () => window.removeEventListener('hashchange', handler)
  }, [blocked, pid, rid])
  function go(id: string, r?: string) {
    if (blocked) {
      setNotice('仍有未完成的變更，請先確認儲存結果。')
      return
    }
    if (narrow()) collapse(true)
    location.hash = id ? '#/projects/' + id + (r ? '/revisions/' + r : '') : '#/'
    setRoute(locationState())
  }
  function startImport(nodeId: string) {
    if (blocked) {
      setNotice('請先確認工作表的儲存結果。')
      return
    }
    setNotice('')
    if (needsSetup) {
      showSettings(true)
      return
    }
    setUpload({
      initialNode: nodeId,
      initialProject: nodeId === versions?.node_id ? versions.name : undefined,
    })
  }
  return (
    <div className={'app revision-app ' + (collapsed ? 'collapsed' : '')}>
      <Sidebar
        nodes={tree?.nodes || []}
        active={pid}
        nodeId={versions?.node_id}
        sortMode={sort}
        setSortMode={setSort}
        connected={!!tree}
        collapse={() => collapse(true)}
        onImport={startImport}
        go={go}
        revisions={
          <div className="rev-links">
            {versions?.revisions.map((r) => (
              <button
                key={r.id}
                title={label(r)}
                aria-current={selected === r.id ? 'page' : undefined}
                onClick={() => go(pid, r.id)}
              >
                <GitBranch />
                <span>{label(r)}</span>
              </button>
            ))}
          </div>
        }
      />
      <main>
        <div className="breadcrumb">
          {collapsed && (
            <button className="icon" aria-label="展開側欄" onClick={() => collapse(false)}>
              <PanelLeftOpen />
            </button>
          )}
          <PanelsTopLeft />
          <button onClick={() => go('')}>改版工作區</button>
          {versions && (
            <>
              <ChevronRight />
              <span>{node?.name}</span>
              <ChevronRight />
              <strong>{versions.name}</strong>
            </>
          )}
          <button
            className="settings-button"
            disabled={!tree || blocked}
            onClick={() => {
              setNotice('')
              showSettings(true)
            }}
          >
            <Settings />
            設定
          </button>
        </div>
        {catalog.error || project.error ? (
          <div className="issue" role="alert">
            {catalog.error || project.error}
            <button className="outline" onClick={reload}>
              重新載入
            </button>
          </div>
        ) : !pid && needsSetup ? (
          <div className="empty">
            <img src="./workspace.svg" width="192" height="142" alt="" />
            <h1>{tree.nodes.length ? '設定 Node 的 EDA 工具' : '新增第一個 Node'}</h1>
            <p>在設定中為 Node 啟用至少一種 EDA 工具，即可匯入差異報告。</p>
            <button className="primary" onClick={() => showSettings(true)}>
              <Settings />
              設定 Node 與工具
            </button>
          </div>
        ) : !pid ? (
          <div className="empty">
            <img src="./workspace.svg" width="192" height="142" alt="" />
            <h1>
              {tree?.nodes.some((n) => n.projects.length)
                ? '選擇專案以檢視 Revision'
                : '匯入第一份差異報告'}
            </h1>
            <p>選擇 Node 和 Project，匯入檔案即可建立 Revision。</p>
            <button className="primary" disabled={!tree} onClick={() => startImport('')}>
              <Upload />
              匯入 CPreport / JSON
            </button>
          </div>
        ) : !versions || !tree ? (
          <div className="empty">載入中…</div>
        ) : (
          <>
            <div className="rev-selector">
              <GitBranch />
              <label htmlFor="revision">Revision</label>
              <select
                id="revision"
                disabled={blocked}
                value={current?.id || ''}
                onChange={(e) => go(pid, e.target.value)}
              >
                <option value="" disabled>
                  請選擇版本
                </option>
                {versions.revisions.map((r) => (
                  <option key={r.id} value={r.id}>
                    #{r.id} · {label(r)}
                    {r.id === versions.current ? '（目前版本）' : ''}
                  </option>
                ))}
              </select>
            </div>
            {current && node ? (
              <ReviewList key={selected} rid={selected} nodeTools={node.tools} guard={guard} />
            ) : (
              <div className="empty">
                {rid ? '此專案找不到指定版本' : '請選擇要檢視的 Revision'}
              </div>
            )}
          </>
        )}
      </main>
      {notice && (
        <div className="node-saved" role="status">
          <CircleCheck />
          {notice}
        </div>
      )}
      {tree && settings && (
        <NodeSettings
          tree={tree}
          close={() => showSettings(false)}
          reload={reload}
          saved={(reordered) => {
            if (reordered) setSort('configured')
            setNotice('Node 設定已儲存')
            reload()
          }}
        />
      )}
      {tree && upload && (
        <ImportRevision
          tree={tree}
          {...upload}
          close={() => setUpload(undefined)}
          open={(p, r, duplicate) => {
            if (duplicate) setNotice('此檔案已匯入，已開啟既有版本並保留原期限與工作紀錄。')
            setUpload(undefined)
            reload()
            go(p, r)
          }}
        />
      )}
    </div>
  )
}
