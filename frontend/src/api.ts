type Failure = {
  code: string
  message: string
  line?: number
  project_id?: string
  current?: { value: unknown; version: number }
}

export class ApiError extends Error {
  constructor(readonly data: Failure) {
    super((data.line ? '第 ' + data.line + ' 行 · ' : '') + data.message)
  }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 60000)
  try {
    const response = await fetch(new URL('./api/' + path, document.baseURI), {
      cache: 'no-store',
      signal: controller.signal,
      ...options,
    })
    const body = await response.json()
    if (!response.ok)
      throw new ApiError(body.error ?? { code: 'http', message: '伺服器無法處理請求' })
    return body
  } catch (error) {
    if (error instanceof ApiError) throw error
    throw new ApiError({ code: 'network', message: '無法連線至服務，請稍後重試' })
  } finally {
    clearTimeout(timer)
  }
}

// File transfer and server processing can both take longer than normal API requests.
export function uploadFile<T>(path: string, file: File, progress: (percent: number) => void) {
  return new Promise<T>((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', new URL('./api/' + path, document.baseURI))
    request.responseType = 'json'
    request.setRequestHeader('Content-Type', 'application/octet-stream')
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) progress(Math.floor((event.loaded / event.total) * 100))
    }
    request.upload.onload = () => progress(100)
    request.onload = () => {
      if (request.status >= 200 && request.status < 300 && request.response) {
        resolve(request.response)
      } else {
        reject(
          new ApiError(
            request.response?.error ?? {
              code: 'http',
              message:
                request.status === 413
                  ? '伺服器拒絕此檔案大小，請檢查代理伺服器設定'
                  : '匯入失敗，請稍後重試',
            },
          ),
        )
      }
    }
    request.onerror = request.onabort = () =>
      reject(
        new ApiError({ code: 'network', message: '連線中斷，請重試。相同檔案不會重複建立版本。' }),
      )
    request.send(file)
  })
}
