import { useState } from 'react'
import { CornerDownLeft, Download, FileSearch, LoaderCircle, WrapText } from 'lucide-react'
import { Modal } from '../Modal'
import type { Summary } from './data'
import { useReportPreview } from './useReportPreview'
import './reportPreview.css'

type FileProps = { rid: string; file: Summary['files'][number] }

export function ReportFileButton({ rid, file }: FileProps) {
  const [open, setOpen] = useState(false)
  const title = '預覽報表 ' + file.name
  return (
    <>
      <button
        className="report-file"
        title={title}
        aria-label={title}
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        <FileSearch />
        <span>{file.name}</span>
      </button>
      {open && <ReportPreview rid={rid} file={file} close={() => setOpen(false)} />}
    </>
  )
}

function ReportPreview({ rid, file, close }: FileProps & { close: () => void }) {
  const path = 'revisions/' + rid + '/files/' + file.id
  const [wrap, setWrap] = useState(true)
  const preview = useReportPreview(path, wrap)
  const { lines, first, last, from, to, getRow, loading, error, retry } = preview
  const [target, setTarget] = useState('')
  const startLine = getRow(first)?.line
  const endLine = getRow(last)?.line
  return (
    <Modal
      title={file.name}
      className="report-preview"
      close={close}
      closeOnBackdrop
      heading={
        <>
          <FileSearch />
          <div className="preview-title">
            <h2 title={file.name}>{file.name}</h2>
            <small>{file.size.toLocaleString()} bytes</small>
          </div>
          <a className="primary" href={'./api/v1/' + path} download={file.name}>
            <Download />
            下載原檔
          </a>
        </>
      }
    >
      <div className="preview-body">
        {lines > 0 && (
          <pre
            ref={preview.viewport}
            tabIndex={0}
            onScroll={preview.onScroll}
            onKeyDown={(event) => {
              if (!event.shiftKey && (event.key === 'Home' || event.key === 'End')) {
                event.preventDefault()
                preview.toEdge(event.key === 'End')
              }
            }}
            aria-label="報表原文"
            aria-busy={loading}
            className={wrap ? 'wrapped' : ''}
            style={{ '--digits': String(lines).length } as React.CSSProperties}
          >
            <span className="preview-rail" style={preview.rail}>
              <span className="preview-rows" style={{ top: preview.offset }}>
                {Array.from({ length: to - from + 1 }, (_, index) => {
                  const number = from + index
                  const row = getRow(number)
                  return row ? (
                    <span
                      key={number}
                      data-row={number}
                      data-line={row.line}
                      className={
                        row.line === preview.selected ? 'preview-line targeted' : 'preview-line'
                      }
                    >
                      {row.text}
                    </span>
                  ) : (
                    <span key={number} className="preview-line" aria-hidden="true" />
                  )
                })}
              </span>
            </span>
          </pre>
        )}
        {error ? (
          <div className="preview-message" role="alert">
            {error}
            <button className="outline" onClick={retry}>
              重試
            </button>
          </div>
        ) : (
          loading && (
            <div className="preview-message" role="status">
              <LoaderCircle className="spin" />
              {lines ? '載入中…' : '正在載入原檔…'}
            </div>
          )
        )}
      </div>
      <footer>
        <button className="preview-wrap" aria-pressed={wrap} onClick={() => setWrap(!wrap)}>
          <WrapText />
          自動換行
        </button>
        {lines > 0 && (
          <>
            <small className="preview-position">
              {startLine && endLine
                ? `第 ${startLine.toLocaleString()}${startLine === endLine ? '' : '–' + endLine.toLocaleString()} 行 · `
                : ''}
              共 {lines.toLocaleString()} 行
            </small>
            <form
              className="preview-jump"
              onSubmit={(event) => {
                event.preventDefault()
                preview.seek(Number(target))
              }}
            >
              <input
                type="number"
                aria-label="跳至行號"
                min={1}
                max={lines}
                required
                inputMode="numeric"
                placeholder="行號"
                value={target}
                onChange={(e) => setTarget(e.target.value)}
              />
              <button type="submit" aria-label="跳至指定行" title="跳至指定行">
                <CornerDownLeft />
              </button>
            </form>
          </>
        )}
      </footer>
    </Modal>
  )
}
