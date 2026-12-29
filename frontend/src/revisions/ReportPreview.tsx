import { useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileSearch,
  LoaderCircle,
  WrapText,
} from 'lucide-react'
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
  const { text, page, back, next, loading, error, retry } = useReportPreview(path)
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
      {error ? (
        <div className="preview-message" role="alert">
          {error}
          <button className="outline" onClick={retry}>
            重試
          </button>
        </div>
      ) : loading ? (
        <div className="preview-message" role="status">
          <LoaderCircle className="spin" />
          正在載入原檔…
        </div>
      ) : (
        <pre key={page} tabIndex={0} aria-label="報表原文" className={wrap ? 'wrapped' : ''}>
          {text}
        </pre>
      )}
      <footer>
        <button className="preview-wrap" aria-pressed={wrap} onClick={() => setWrap(!wrap)}>
          <WrapText />
          自動換行
        </button>
        {page > 1 || next ? (
          <>
            <small aria-live="polite">第 {page} 段</small>
            <button
              className="icon"
              aria-label="上一段"
              title="上一段"
              disabled={!back}
              onClick={back}
            >
              <ChevronLeft />
            </button>
            <button
              className="icon"
              aria-label="下一段"
              title="下一段"
              disabled={!next}
              onClick={next}
            >
              <ChevronRight />
            </button>
          </>
        ) : (
          !loading && !error && <small>完整原文</small>
        )}
      </footer>
    </Modal>
  )
}
