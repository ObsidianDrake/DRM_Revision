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
  const lines = sizeMiB * 256 + 24
  await expect(dialog.locator('.preview-position')).toContainText(
    '共 ' + lines.toLocaleString() + ' 行',
  )
  await expect(dialog.getByLabel('下一段')).toHaveCount(0)
  await pre.evaluate((el) => {
    el.scrollTop = el.scrollHeight
  })
  await expect(pre.locator('[data-line="' + lines + '"]').last()).toBeInViewport()
  const countAtEnd = requests.length
  expect(countAtEnd).toBeLessThanOrEqual(5)
  for (const fraction of [0.25, 0.75, 0.5, 0.1, 0.9]) {
    const line = Math.floor(lines * fraction)
    await dialog.getByLabel('跳至行號').fill(String(line))
    await dialog.getByLabel('跳至行號').press('Enter')
    await expect(pre.locator('.targeted[data-line="' + line + '"]').first()).toBeInViewport()
    expect(await pre.locator('[data-row]').count()).toBeLessThan(100)
    expect(await pre.evaluate((el) => el.textContent!.length)).toBeLessThan(160 * 1024)
  }
  await pre.press('Home')
  await expect(pre.locator('[data-line="1"]')).toBeInViewport()
  expect(requests.every((url) => url.includes('/preview?'))).toBeTruthy()
  expect(requests.length).toBeLessThan(30)
  const after = await heap()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(page.getByLabel('搜尋 Rule')).toBeEnabled()
  console.log({
    sizeMiB,
    countAtEnd,
    requests: requests.length,
    before,
    after,
    closed: await heap(),
  })
  await client.detach()
})
