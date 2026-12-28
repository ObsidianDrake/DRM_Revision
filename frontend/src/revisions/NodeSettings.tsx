import { useRef, useState } from 'react'
import { Check, Info, LoaderCircle, Plus, SlidersHorizontal } from 'lucide-react'
import { Modal } from '../Modal'
import { api, ApiError } from '../api'
import type { Catalog, Node } from './data'
import { NodeSettingsTable, type Draft } from './NodeSettingsTable'
import './nodeSettings.css'

function draft(node: Node): Draft {
  return {
    key: node.id,
    original: node,
    code: node.name,
    tools: Object.fromEntries(node.tools.map((tool) => [tool.id, tool.allow_second])),
  }
}

function changed(row: Draft, order: number) {
  const node = row.original
  return (
    !node ||
    node.order !== order ||
    node.tools.length !== Object.keys(row.tools).length ||
    node.tools.some((tool) => row.tools[tool.id] !== tool.allow_second)
  )
}

function validate(rows: Draft[]) {
  const names = new Set<string>()
  for (const row of rows) {
    const name = row.code.trim()
    if (!name) return '請輸入新 Node 的名稱。'
    if (names.has(name)) return `已有「${name}」，請使用不同的 Node 名稱。`
    if (!Object.keys(row.tools).length) return `請為 ${name} 啟用至少一種工具。`
    names.add(name)
  }
}

export function NodeSettings({
  tree,
  close,
  reload,
  saved,
}: {
  tree: Catalog
  close: () => void
  reload: () => void
  saved: (orderChanged: boolean) => void
}) {
  const [rows, setRows] = useState(() => tree.nodes.map(draft))
  const [error, setError] = useState<ApiError>()
  const [busy, setBusy] = useState(false)
  const next = useRef(1)
  const reordered = rows.some((row, index) => row.key !== tree.nodes[index]?.id)
  const modified = new Set<string>()
  const changes = rows.flatMap((row, index) => {
    const order = !reordered && row.original ? row.original.order : index + 1
    if (!changed(row, order)) return []
    modified.add(row.key)
    return [
      {
        id: row.original?.id,
        version: row.original?.version,
        order,
        code: row.code.trim(),
        tools: row.tools,
      },
    ]
  })
  const invalid = validate(rows)
  const dirty = changes.length > 0

  function edit(nextRows: Draft[]) {
    setRows(nextRows)
    setError(undefined)
  }

  function add() {
    edit([...rows, { key: 'new-' + next.current++, code: '', tools: {} }])
  }

  function dismiss() {
    if (!dirty || window.confirm('捨棄尚未儲存的 Node 設定？')) close()
  }

  async function save() {
    if (busy || invalid || !dirty) return
    setBusy(true)
    try {
      await api('v1/nodes', {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ changes }),
      })
      saved(reordered)
      close()
    } catch (e) {
      setError(e as ApiError)
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Node 與工具設定"
      heading={
        <h2>
          <SlidersHorizontal />
          Node 與工具設定
        </h2>
      }
      className="node-settings"
      close={dismiss}
      locked={busy}
    >
      <div className="node-body">
        <div className="node-actions">
          <p>用上下箭頭調整順序，開啟各 Node 需要的 EDA 工具。</p>
          <button className="outline" disabled={busy} onClick={add}>
            <Plus />
            新增 Node
          </button>
        </div>
        <div className="node-scroll">
          <fieldset disabled={busy}>
            <NodeSettingsTable tools={tree.tools} rows={rows} modified={modified} edit={edit} />
            {!rows.length && <p className="node-none">尚無 Node，請點選「新增 Node」。</p>}
          </fieldset>
        </div>
        <div className="node-hint">
          <Info />
          <p>
            EDA 工具清單來自伺服器設定檔的 <code>eda_tools</code>。勾選 2nd owner 可為個別 Rule
            指派第二位負責人。變更只影響之後匯入的 Revision。
          </p>
        </div>
        {error && (
          <div role="alert">
            {error.message}
            {error.data.code === 'version_conflict' && (
              <button
                className="link"
                onClick={() => {
                  if (window.confirm('重新載入會捨棄目前的變更，確定繼續？')) {
                    reload()
                  }
                }}
              >
                重新載入
              </button>
            )}
          </div>
        )}
      </div>
      <footer>
        <p role="status" className={invalid ? 'invalid' : ''}>
          {invalid ||
            (dirty ? `${changes.length} 個 Node 尚未儲存` : '每個 Node 至少要啟用一種工具。')}
        </p>
        <button className="outline" disabled={busy} onClick={close}>
          取消
        </button>
        <button className="primary" disabled={!dirty || !!invalid || busy} onClick={save}>
          {busy ? <LoaderCircle className="spin" /> : <Check />}
          {busy ? '儲存中' : '儲存變更'}
        </button>
      </footer>
    </Modal>
  )
}
