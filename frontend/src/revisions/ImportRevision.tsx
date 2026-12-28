import { useEffect, useRef, useState, type FormEvent } from 'react'
import { UploadCloud, FileText, X, LoaderCircle, Upload } from 'lucide-react'
import { Modal } from '../Modal'
import { uploadFile, ApiError } from '../api'
import type { Catalog, Result } from './data'

type Props = {
  tree: Catalog
  initialNode: string
  initialProject?: string
  close: () => void
  open: (id: string, rid?: string, duplicate?: boolean) => void
}

export function ImportRevision({ tree, initialNode, initialProject, close, open }: Props) {
  const [nodeId, selectNode] = useState(initialNode)
  const [name, setName] = useState(initialProject || '')
  const [dates, setDates] = useState<Record<string, string>>({})
  const [file, setFile] = useState<File>()
  const [progress, setProgress] = useState<number>()
  const busy = progress !== undefined
  useEffect(() => {
    if (!busy) return
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [busy])
  const [drag, setDrag] = useState(false)
  const [error, setError] = useState('')
  const [discoveredId, setDiscoveredId] = useState<string>()
  const input = useRef<HTMLInputElement>(null)
  const node = tree.nodes.find((n) => n.id === nodeId && n.enabled && n.tools.length)
  const projectName = name.trim()
  const projectId = node?.projects.find((p) => p.name === projectName)?.id ?? discoveredId
  const ready =
    !!node?.tools.length && !!projectName && node.tools.every((t) => dates[t.id]) && !!file
  function pick(files: FileList | null) {
    if (!files?.length || busy) return
    setFile(undefined)
    const f = files[0]
    if (files.length !== 1 || !f.size || !/\.(cpreport|json)$/i.test(f.name))
      return setError('請選擇一份非空白的 CPreport 或 JSON 異動檔')
    if (tree.upload_limit_bytes && f.size > tree.upload_limit_bytes)
      return setError('檔案超過大小限制')
    setError('')
    setFile(f)
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!ready || !file || !node || busy) return
    const params = new URLSearchParams({
      filename: file.name,
      target: JSON.stringify({
        node_id: node.id,
        node_version: node.version,
        ...(projectId ? { project_id: projectId } : { project_name: projectName }),
        deadlines: Object.fromEntries(node.tools.map((t) => [t.id, dates[t.id]])),
        source: 'web',
      }),
    })
    setProgress(0)
    setError('')
    try {
      const result = await uploadFile<Result>('v1/imports?' + params, file, setProgress)
      open(result.project_id, result.revision_id, result.duplicate)
    } catch (err) {
      setError(err instanceof Error ? err.message : '匯入失敗，請重試')
      if (err instanceof ApiError && err.data.code === 'duplicate_project') {
        setDiscoveredId(err.data.project_id)
      }
    } finally {
      setProgress(undefined)
    }
  }
  return (
    <Modal title="匯入 CPreport / JSON" className="rev-import" locked={busy} close={close}>
      <form onSubmit={submit}>
        <fieldset disabled={busy}>
          <div className="rev-pair">
            <label>
              Node
              <select
                required
                value={node?.id || ''}
                onChange={(e) => {
                  selectNode(e.target.value)
                  setDates({})
                  setName('')
                  setDiscoveredId(undefined)
                  setError('')
                }}
              >
                <option value="" disabled>
                  選擇 Node
                </option>
                {tree.nodes
                  .filter((n) => n.enabled && n.tools.length)
                  .map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Project
              <input
                type="search"
                list="import-projects"
                autoComplete="off"
                maxLength={160}
                value={node ? name : ''}
                disabled={!node}
                placeholder="選擇專案或輸入新名稱"
                onChange={(e) => {
                  setName(e.target.value)
                  setDiscoveredId(undefined)
                  setError('')
                }}
                required
              />
            </label>
            <datalist id="import-projects">
              {node?.projects.map((p) => (
                <option key={p.id} value={p.name} />
              ))}
            </datalist>
          </div>
          {node && (
            <div className="rev-pair">
              {node.tools.map((t) => (
                <label key={t.id}>
                  {t.name} 到期日
                  <input
                    type="date"
                    required
                    value={dates[t.id] || ''}
                    onChange={(e) => setDates({ ...dates, [t.id]: e.target.value })}
                  />
                </label>
              ))}
            </div>
          )}
          <div>
            <strong>差異報告</strong>
            <input
              hidden
              ref={input}
              type="file"
              accept=".CPreport,.json"
              onChange={(e) => {
                pick(e.target.files)
                e.target.value = ''
              }}
            />
            <div className="drop-wrap">
              <button
                type="button"
                className={'drop ' + (drag ? 'drag' : '')}
                onClick={() => input.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault()
                  setDrag(true)
                }}
                onDragLeave={() => setDrag(false)}
                onDrop={(e) => {
                  e.preventDefault()
                  setDrag(false)
                  pick(e.dataTransfer.files)
                }}
              >
                {file ? (
                  <>
                    <FileText />
                    <strong>{file.name}</strong>
                    <small>{file.size.toLocaleString()} bytes · 點擊重新選擇</small>
                  </>
                ) : (
                  <>
                    <UploadCloud />
                    <strong>點擊選擇或拖曳檔案至此</strong>
                    <small>.CPreport 或 JSON 異動檔</small>
                  </>
                )}
              </button>
              {file && (
                <button
                  type="button"
                  className="icon remove"
                  aria-label="移除檔案"
                  onClick={() => setFile(undefined)}
                >
                  <X />
                </button>
              )}
            </div>
          </div>
          {busy && (
            <div className="import-status" role="status">
              {progress === 100 ? '上傳完成，正在解析並寫入資料庫…' : '正在上傳 ' + progress + '%'}
              <progress max={100} value={progress === 100 ? undefined : progress} />
            </div>
          )}
          {error && (
            <div role="alert">
              {error}{' '}
              {discoveredId && (
                <button type="button" className="link" onClick={() => open(discoveredId)}>
                  開啟既有 Project
                </button>
              )}
            </div>
          )}
        </fieldset>
        <footer>
          <button className="outline" disabled={busy} type="button" onClick={close}>
            取消
          </button>
          <button type="submit" className="primary" disabled={busy || !ready}>
            {busy ? <LoaderCircle className="spin" /> : <Upload />}
            {busy ? '匯入中…' : '匯入'}
          </button>
        </footer>
      </form>
    </Modal>
  )
}
