import { useRef } from 'react'
import { ArrowDown, ArrowUp, X } from 'lucide-react'
import type { Catalog, Node } from './data'

export type Draft = {
  key: string
  original?: Node
  code: string
  tools: Record<string, boolean>
}

function ToolControls({
  tool,
  node,
  value,
  update,
}: {
  tool: Catalog['tools'][number]
  node: string
  value?: boolean
  update: (value?: boolean) => void
}) {
  const enabled = value !== undefined
  const previous = useRef(false)
  const label = node + ' ' + tool.name
  return (
    <td>
      <div className="node-tool">
        <strong>{tool.name}</strong>
        <label className="node-enable">
          <input
            type="checkbox"
            role="switch"
            aria-label={label + ' 啟用'}
            checked={enabled}
            onChange={(e) => {
              if (!e.target.checked) previous.current = value === true
              update(e.target.checked ? previous.current : undefined)
            }}
          />
          {enabled ? '已啟用' : '已停用'}
        </label>
        <label className="node-second">
          <input
            type="checkbox"
            aria-label={label + ' 允許 2nd owner'}
            disabled={!enabled}
            checked={value === true}
            onChange={(e) => update(e.target.checked)}
          />
          2nd owner
        </label>
      </div>
    </td>
  )
}

export function NodeSettingsTable({
  tools,
  rows,
  modified,
  edit,
}: {
  tools: Catalog['tools']
  rows: Draft[]
  modified: Set<string>
  edit: (rows: Draft[]) => void
}) {
  function update(row: Draft, changes: Partial<Pick<Draft, 'code' | 'tools'>>) {
    edit(rows.map((item) => (item === row ? { ...row, ...changes } : item)))
  }

  function move(index: number, offset: number, button: HTMLButtonElement) {
    const updated = rows.slice()
    const [item] = updated.splice(index, 1)
    updated.splice(index + offset, 0, item)
    const row = button.closest('tr')
    edit(updated)
    requestAnimationFrame(() => row?.scrollIntoView({ block: 'nearest' }))
  }

  return (
    <table aria-label="各 Node 的工具設定">
      <thead>
        <tr>
          <th scope="col">順序</th>
          <th scope="col">Node</th>
          {tools.map((tool) => (
            <th key={tool.id} scope="col">
              {tool.name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => {
          const title = row.code.trim() || '新 Node'
          return (
            <tr key={row.key} className={modified.has(row.key) ? 'node-modified' : ''}>
              <td>
                <div className="node-order">
                  <span>{index + 1}</span>
                  <button
                    className="icon"
                    aria-label={'上移 ' + title}
                    title="上移"
                    disabled={index === 0}
                    onClick={(e) => move(index, -1, e.currentTarget)}
                  >
                    <ArrowUp />
                  </button>
                  <button
                    className="icon"
                    aria-label={'下移 ' + title}
                    title="下移"
                    disabled={index === rows.length - 1}
                    onClick={(e) => move(index, 1, e.currentTarget)}
                  >
                    <ArrowDown />
                  </button>
                </div>
              </td>
              <th scope="row">
                {row.original ? (
                  <span className="node-code" title={row.code}>
                    {row.code}
                  </span>
                ) : (
                  <div className="node-entry">
                    <input
                      aria-label="新 Node 名稱"
                      autoFocus
                      maxLength={128}
                      placeholder="輸入名稱"
                      value={row.code}
                      onChange={(e) => update(row, { code: e.target.value })}
                    />
                    <button
                      className="icon"
                      aria-label={'移除未儲存的 ' + title}
                      title="取消新增"
                      onClick={() => edit(rows.filter((item) => item !== row))}
                    >
                      <X />
                    </button>
                  </div>
                )}
              </th>
              {tools.map((tool) => (
                <ToolControls
                  key={tool.id}
                  node={title}
                  tool={tool}
                  value={row.tools[tool.id]}
                  update={(value) => {
                    const selected = { ...row.tools }
                    if (value === undefined) delete selected[tool.id]
                    else selected[tool.id] = value
                    update(row, { tools: selected })
                  }}
                />
              ))}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
