import { closeSync, openSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

test('a large original is read on demand and never accumulated in the preview', async ({
  page,
}, info) => {
  test.setTimeout(120000)
  const sizeMiB = process.env.DRM_TEST_LARGE_PREVIEW === '1' ? 100 : 2
  const path = info.outputPath('volume.CPreport')
  const fd = openSync(path, 'wx')
  try {
    // Keep a fixed rule count and vary the original file size independently.
    const block = Buffer.from(('-'.repeat(4095) + '\n').repeat(256))
    const first = Buffer.from(block)
    readFileSync('../samples/DRM.Next.CPreport').copy(first)
    writeFileSync(fd, first)
    for (let i = 1; i < sizeMiB; i++) writeFileSync(fd, block)
  } finally {
    closeSync(fd)
  }

  await page.goto('./')
  await page.locator('aside').getByRole('button', { name: '匯入 CPreport / JSON' }).click()
  const form = page.getByRole('dialog')
  await form.getByLabel('Node').selectOption({ label: 'Alpha' })
  await form.getByLabel('Project').fill('Volume preview')
  await form.getByLabel('Tool One 到期日').fill('2026-12-28')
  await form.getByLabel('Tool Two 到期日').fill('2026-12-30')
  try {
    await form.locator('input[type=file]').setInputFiles(path)
    await form.getByRole('button', { name: '匯入', exact: true }).click()
    await expect(form).toHaveCount(0, { timeout: 90000 })
  } finally {
    unlinkSync(path)
  }
  await expect(page.locator('.rev-grid tbody tr')).toHaveCount(3)
  const client = await page.context().newCDPSession(page)
  async function heap() {
    await client.send('HeapProfiler.collectGarbage')
    return (await client.send('Runtime.getHeapUsage')).usedSize
  }
  const before = await heap()
  const requests: string[] = []
  page.on('request', (request) => {
    if (request.url().includes('/files/')) requests.push(request.url())
  })
  await page.getByRole('button', { name: '預覽報表 volume.CPreport' }).click()
  const dialog = page.getByRole('dialog', { name: 'volume.CPreport', exact: true })
  const pre = dialog.getByLabel('報表原文')
  await expect(pre).toContainText('## DRM1')
  expect(requests).toHaveLength(1)
  const next = dialog.getByLabel('下一段')
  for (let i = 0; i < 80; i++) await next.click()
  await expect(pre).toBeVisible()
  await expect(dialog.getByText('第 81 段')).toBeVisible()
  expect(await pre.evaluate((el) => el.textContent!.length)).toBeLessThanOrEqual(16384)
  expect(requests.map((url) => Number(new URL(url).searchParams.get('offset')))).toEqual(
    Array.from({ length: 21 }, (_, i) => i * 65536),
  )
  const after = await heap()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByLabel('搜尋 Rule')).toBeEnabled()
  console.log({ sizeMiB, requests: requests.length, before, after, closed: await heap() })
  await client.detach()
})
