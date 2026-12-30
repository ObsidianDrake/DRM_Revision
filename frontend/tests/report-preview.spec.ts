import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { unpack } from '../src/revisions/useReportPreview'
import { PreviewLayout, maxScroll, positionFor, scrollToY } from '../src/revisions/previewLayout'
import { project } from './work-fixture'

test('physical line numbers survive soft splits, CRLF and Unicode', () => {
  const rows = ['中文𠀀', 'more\r\n', '\r', 'D\u2028', 'E\u2029', '\n', 'end']
  const result = unpack({ rows, first_row: 5, first_line: 2, total_rows: 11, total_lines: 7 })
  expect(result.rows.map((r) => r.line)).toEqual([2, 2, 3, 4, 5, 6, 7])
  expect(result.rows.map((r) => r.text)).toEqual(rows)
})

test('measured rows and compressed scrolling do not allocate one element per line', () => {
  const total = 100_000_000
  const measured = new PreviewLayout().measure([{ row: 37, extra: 110 }], false)
  expect(measured.at(measured.top(38) - 1, total)).toBe(37)
  expect(measured.at(measured.top(38), total)).toBe(38)
  const limit = measured.top(total + 1) - 500
  expect(positionFor(limit, limit)).toBe(maxScroll)
  expect(scrollToY(maxScroll, 0, limit)).toBe(limit)
  expect(scrollToY(maxScroll / 2, 0, limit)).toBe(Math.round(limit / 2))
  expect(scrollToY(maxScroll / 2 + 64, limit / 2, limit)).toBe(limit / 2 + 64)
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
  await expect(dialog.getByLabel('下一段')).toHaveCount(0)
  await expect(dialog.getByLabel('跳至行號')).toBeInViewport()
  await dialog.screenshot({ path: info.outputPath('preview-mobile.png') })
  await text.press('End')
  await expect(text).toContainText('Total 1 rules are newly added')
  await text.press('Home')
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
  await expect(text).toContainText('<img src=x>')
  await expect(dialog.locator('img')).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
})

test('wheel across a page, scroll up and seek through dense empty lines', async ({ page }) => {
  const source = readFileSync('../samples/DRM.Next.CPreport')
  const report = Buffer.concat([Buffer.alloc(65536, '\n'), source])
  await project(page, { report })
  const requests: string[] = []
  page.on('request', (req) => {
    if (req.url().includes('/files/')) requests.push(new URL(req.url()).search)
  })
  await page.getByRole('button', { name: '預覽報表 Demo.CPreport' }).click()
  const dialog = page.getByRole('dialog')
  const text = dialog.getByLabel('報表原文')
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
  expect(requests).toEqual(['?row=1'])
  await text.evaluate((el) => {
    el.scrollTop = 2012 * 22
  })
  await expect.poll(() => requests.includes('?row=2049')).toBeTruthy()
  await text.hover()
  await page.mouse.wheel(0, 460)
  await expect(text.locator('[data-row="2049"]')).toBeInViewport()
  await page.mouse.wheel(0, -460)
  await expect(text.locator('[data-row="2014"]')).toBeInViewport()
  expect(requests.filter((q) => q === '?row=2049')).toHaveLength(1)
  await text.evaluate((el) => {
    el.scrollTop = el.scrollHeight
  })
  await expect(text).toContainText('## DRM1')
  await expect(text.locator('[data-line="65560"]')).toBeInViewport()
  expect(requests.length).toBeLessThanOrEqual(5)
  const input = dialog.getByLabel('跳至行號')
  await input.fill('32767')
  await input.press('Enter')
  await expect(text.locator('.targeted[data-line="32767"]')).toBeInViewport()
  await expect(text).toBeFocused()
  await text.press('Home')
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
  expect(await text.locator('[data-row]').count()).toBeLessThan(100)
  expect(requests).toContain('?line=32767')
  expect(requests.length).toBeLessThan(10)
})

test('wrap changes, resize and retry keep the requested line visible', async ({ page }) => {
  const lines = Array.from({ length: 5000 }, (_, i) => '-'.repeat(i % 3 === 0 ? 360 : 85) + '\r\n')
  await project(page, {
    report: Buffer.concat([
      Buffer.from(lines.join('')),
      readFileSync('../samples/DRM.Next.CPreport'),
    ]),
  })
  await page.getByRole('button', { name: '預覽報表 Demo.CPreport' }).click()
  const dialog = page.getByRole('dialog')
  const text = dialog.getByLabel('報表原文')
  const input = dialog.getByLabel('跳至行號')
  await page.route('**/preview?line=4000', (route) => route.abort(), { times: 1 })
  await input.fill('4000')
  await input.press('Enter')
  await expect(dialog.getByRole('alert')).toBeVisible()
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
  await dialog.getByText('重試').click()
  const target = text.locator('[data-line="4000"]')
  await expect(target).toBeInViewport()
  await page.setViewportSize({ width: 375, height: 720 })
  await expect(target).toBeInViewport()
  await dialog.getByRole('button', { name: '自動換行' }).click()
  await expect(target).toBeInViewport()
  await expect.poll(() => text.evaluate((el) => el.scrollWidth > el.clientWidth)).toBeTruthy()
  await dialog.getByRole('button', { name: '自動換行' }).click()
  await expect.poll(() => text.evaluate((el) => el.scrollWidth === el.clientWidth)).toBeTruthy()
  await expect(target).toBeInViewport()
  await text.press('End')
  await expect(text.locator('[data-line="5024"]')).toBeInViewport()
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

test('a million-line file supports small scrolls and direct jumps at both ends', async ({
  page,
}) => {
  const raw = Buffer.concat([
    Buffer.alloc(1_000_000, '\n'),
    readFileSync('../samples/DRM.Next.CPreport'),
  ])
  await project(page, { report: raw })
  await page.getByRole('button', { name: '預覽報表 Demo.CPreport' }).click()
  const text = page.getByLabel('報表原文')
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
  expect(await text.evaluate((el) => el.scrollHeight)).toBeLessThan(maxScroll + 1000)
  await text.evaluate((el) => {
    el.scrollTop = el.scrollHeight * 0.5
  })
  await expect(text).toHaveAttribute('aria-busy', 'false')
  const input = page.getByLabel('跳至行號')
  await input.fill('500000')
  await input.press('Enter')
  await expect(text.locator('.targeted[data-line="500000"]')).toBeInViewport()
  await text.hover()
  await page.mouse.wheel(0, 220)
  await expect(text.locator('[data-row="500010"]')).toBeInViewport()
  await expect(text.locator('[data-row="500003"]')).not.toBeInViewport()
  await expect(text.locator('[data-row="500040"]')).not.toBeInViewport()
  await text.press('End')
  await expect(text.locator('[data-row="1000024"]')).toBeInViewport()
  await text.press('Home')
  await expect(text.locator('[data-row="1"]')).toBeInViewport()
})

test('a pending seek cannot replace a more recent jump', async ({ page }) => {
  await project(page, {
    report: Buffer.concat([
      Buffer.alloc(20000, '\n'),
      readFileSync('../samples/DRM.Next.CPreport'),
    ]),
  })
  const delay = Promise.withResolvers<void>()
  await page.route('**/preview?line=5000', async (route) => {
    await delay.promise
    await route.continue()
  })
  await page.getByRole('button', { name: '預覽報表 Demo.CPreport' }).click()
  const input = page.getByLabel('跳至行號')
  const text = page.getByLabel('報表原文')
  try {
    const sent = page.waitForRequest('**/preview?line=5000')
    await input.fill('5000')
    await input.press('Enter')
    const old = await sent
    const cancelled = page.waitForEvent('requestfailed', (r) => r === old)
    await input.fill('12500')
    await input.press('Enter')
    await cancelled
    await expect(text.locator('.targeted[data-line="12500"]')).toBeInViewport()
  } finally {
    delay.resolve()
  }
})
