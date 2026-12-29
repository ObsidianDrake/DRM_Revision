import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { previewParts } from '../src/revisions/useReportPreview'
import { project } from './work-fixture'

test('rendered parts preserve all text, including CRLF and supplementary characters', () => {
  for (const raw of [
    '\n'.repeat(65536),
    'a\r\nb\r\u2028\u2029'.repeat(8000),
    'a'.repeat(16383) + '\r\n' + 'b'.repeat(32768),
    'x'.repeat(16383) + '𠀀'.repeat(3000) + 'end',
  ]) {
    const parts = previewParts(raw)
    expect(parts.join('')).toBe(raw)
    for (const part of parts) {
      expect(part.length).toBeLessThanOrEqual(16384)
      expect(part.match(/\r\n|[\n\r\u2028\u2029]/g)?.length ?? 0).toBeLessThanOrEqual(512)
      expect(part).not.toMatch(/[\ud800-\udbff]$|^[\udc00-\udfff]/)
    }
    expect(parts.some((part, i) => part.endsWith('\r') && parts[i + 1]?.startsWith('\n'))).toBe(
      false,
    )
  }
})

test('the file button previews plain text and only the dialog downloads the original', async ({
  page,
}, info) => {
  const raw = readFileSync('../samples/DRM.Next.CPreport')
  const downloads: string[] = []
  const files: string[] = []
  page.on('download', (file) => downloads.push(file.suggestedFilename()))
  page.on('request', (req) => {
    if (req.url().includes('/files/')) files.push(new URL(req.url()).pathname)
  })
  await project(page)
  expect(files).toHaveLength(0)
  const trigger = page.getByRole('button', { name: '預覽報表 Demo.CPreport' })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Demo.CPreport', exact: true })
  await expect(dialog.getByRole('heading')).toHaveText('Demo.CPreport')
  await expect(dialog.locator('header small')).toHaveText(raw.length.toLocaleString() + ' bytes')
  const content = dialog.getByLabel('報表原文')
  await expect(content).toBeVisible()
  expect(await content.textContent()).toBe(raw.toString())
  expect(files).toHaveLength(1)
  expect(files[0]).toMatch(/\/preview$/)
  expect(downloads).toHaveLength(0)
  await dialog.screenshot({ path: info.outputPath('preview.png') })
  await dialog.getByRole('button', { name: '自動換行' }).click()
  await expect(content).toHaveCSS('white-space', 'pre')
  const downloading = page.waitForEvent('download')
  await dialog.getByRole('link', { name: '下載原檔' }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe('Demo.CPreport')
  expect(readFileSync(await download.path())).toEqual(raw)
  await expect(dialog).toBeVisible()
  await page.mouse.click(1, 1)
  await expect(dialog).toHaveCount(0)
  await expect(trigger).toBeFocused()
  await trigger.click()
  await dialog.getByRole('button', { name: '關閉' }).click()
  await expect(dialog).toHaveCount(0)
  expect(downloads).toHaveLength(1)
})

test('preview handles retries, long lines and untrusted text on a narrow screen', async ({
  page,
}, info) => {
  const raw = readFileSync('../samples/DRM.Next.CPreport', 'utf8').replace(
    'Minimum',
    '<img src=x> ' + '文字'.repeat(14000) + ' Minimum',
  )
  expect(Buffer.byteLength(raw)).toBeGreaterThan(65536)
  await project(page, { report: Buffer.from(raw) })
  await page.setViewportSize({ width: 375, height: 720 })
  await page.route('**/files/*/preview?*', (route) => route.abort(), { times: 1 })
  const trigger = page.getByRole('button', { name: '預覽報表 Demo.CPreport' })
  await trigger.click()
  const dialog = page.getByRole('dialog', { name: 'Demo.CPreport', exact: true })
  await expect(dialog.getByRole('alert')).toBeVisible()
  await expect(dialog.getByRole('link', { name: '下載原檔' })).toBeInViewport()
  await dialog.getByText('重試').click()
  const text = dialog.getByLabel('報表原文')
  await expect(text).toContainText('<img src=x>')
  await expect(dialog.locator('img')).toHaveCount(0)
  const parts = [await text.textContent()]
  const next = dialog.getByLabel('下一段')
  await expect(next).toBeInViewport()
  await dialog.screenshot({ path: info.outputPath('preview-mobile.png') })
  while (await next.isEnabled()) {
    await next.click()
    await expect(text).toBeVisible()
    parts.push(await text.textContent())
    await expect(dialog.getByText('第 ' + parts.length + ' 段')).toBeVisible()
  }
  expect(parts.join('')).toBe(raw)
  for (const part of parts.slice(0, -1).reverse()) {
    await dialog.getByLabel('上一段').click()
    await expect(text).toBeVisible()
    expect(await text.textContent()).toBe(part)
  }
  await expect(dialog.getByLabel('上一段')).toBeDisabled()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('dense reports only render a bounded part and fetch on demand', async ({ page }) => {
  const report = Buffer.concat([
    Buffer.alloc(65536, '\n'),
    readFileSync('../samples/DRM.Next.CPreport'),
  ])
  await project(page, { report })
  const requests: string[] = []
  page.on('request', (req) => {
    if (req.url().includes('/files/')) requests.push(req.url())
  })
  await page.getByRole('button', { name: '預覽報表 Demo.CPreport' }).click()
  const dialog = page.getByRole('dialog')
  const text = dialog.getByLabel('報表原文')
  await expect(text).toBeVisible()
  expect(await text.textContent()).toBe('\n'.repeat(512))
  await dialog.getByLabel('下一段').evaluate(async (button) => {
    for (let i = 0; i < 80; i++) {
      ;(button as HTMLButtonElement).click()
      await new Promise(requestAnimationFrame)
    }
  })
  await expect(dialog.getByText('第 81 段')).toBeVisible()
  await expect(dialog.locator('pre')).toHaveCount(1)
  expect(await text.evaluate((node) => node.scrollHeight)).toBeLessThan(15000)
  expect(requests).toHaveLength(1)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('closing a pending preview cancels the fetch and oversize responses stay out of the DOM', async ({
  page,
}) => {
  await project(page)
  const trigger = page.getByRole('button', { name: '預覽報表 Demo.CPreport' })
  const dialog = page.getByRole('dialog')
  const release = Promise.withResolvers<void>()
  await page.route(
    '**/files/*/preview?*',
    async (route) => {
      await release.promise
      await route.continue()
    },
    { times: 1 },
  )
  const pending = page.waitForRequest('**/files/*/preview?*')
  try {
    await trigger.click()
    const request = await pending
    const failed = page.waitForEvent('requestfailed', (req) => req === request)
    await expect(dialog).toContainText('正在載入原檔')
    await page.keyboard.press('Escape')
    await expect(dialog).toHaveCount(0)
    await failed
  } finally {
    release.resolve()
  }
  await page.route(
    '**/files/*/preview?*',
    (route) =>
      route.fulfill({
        json: { text: 'x'.repeat(1024 * 1024), next_offset: null },
      }),
    { times: 1 },
  )
  await trigger.click()
  await expect(dialog.getByRole('alert')).toContainText('超出預覽範圍')
  await expect(dialog.locator('pre')).toHaveCount(0)
  await expect(dialog.getByRole('link', { name: '下載原檔' })).toBeVisible()
  await dialog.getByText('重試').click()
  await expect(dialog.locator('pre')).toContainText('## DRM1')
})
