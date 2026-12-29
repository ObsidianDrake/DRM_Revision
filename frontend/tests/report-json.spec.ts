import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'

test('JSON v1 stores paths, displays changes and skips SAME across reloads', async ({
  page,
}, info) => {
  const requested: string[] = []
  page.on('request', (req) => requested.push(req.url()))
  await page.goto('./')
  await page.locator('aside').getByRole('button', { name: '匯入 CPreport / JSON' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
  await dialog.getByLabel('Project').fill('DR 001')
  await dialog.getByLabel('Tool One 到期日').fill('2026-12-28')
  await dialog.getByLabel('Tool Two 到期日').fill('2026-12-30')
  await dialog.locator('input[type=file]').setInputFiles('../samples/DRM.Reports.json')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.locator('.rev-top h2')).toHaveText('DR_001_0426 → DR_001_0503')
  expect(requested.filter((url) => url.includes('/api/v1/imports'))).toHaveLength(1)
  await page.getByText('CPreport 路徑（5）').click()
  await expect(page.locator('dt')).toHaveText([
    'report',
    'der',
    'mtsk',
    'implicit_rule',
    'implicit_der',
  ])
  await expect(page.locator('dd')).toHaveText(
    ['', '_DER', '_MTSK', '_IMPLICIT_RULE', '_IMPLICIT_DER'].map(
      (suffix) => 'DR_001_0426_vs_DR_001_0503' + suffix + '.CPreport_2',
    ),
  )
  await expect(page.locator('.report-paths a')).toHaveCount(0)
  const rows = page.locator('tbody tr')
  await expect(rows).toHaveCount(4)
  await page.reload()
  await expect(rows.locator('th button')).toHaveText(['M1.S.1', 'M2.S.1', 'M3.W.1', '[MTSK]M4.S.1'])
  await expect(rows.locator('.rev-tag')).toHaveText(['Modified', 'New', 'Remove', 'Modified'])
  await expect(page.getByRole('button', { name: '全部 4' })).toBeVisible()
  await expect(page.locator('aside .rev-links button span')).toHaveText([
    'DR_001_0426 → DR_001_0503',
  ])
  await page.getByRole('button', { name: '預覽報表 DRM.Reports.json' }).click()
  await expect(dialog.getByLabel('報表原文')).toBeVisible()
  expect(await dialog.locator('pre').textContent()).toBe(
    readFileSync('../samples/DRM.Reports.json', 'utf8'),
  )
  await page.keyboard.press('Escape')
  await page.getByText('CPreport 路徑（5）').click()
  await expect(page.locator('dd')).toHaveCount(5)
  await expect(page.locator('dd').last()).toHaveText(
    'DR_001_0426_vs_DR_001_0503_IMPLICIT_DER.CPreport_2',
  )
  await page.screenshot({ path: info.outputPath('json-report.png') })
  await page.getByRole('button', { name: '[MTSK]M4.S.1' }).click()
  await expect(dialog).toContainText('M4 minimum space 0.15')
  await expect(dialog).toContainText('M4 minimum space 0.18')
  await page.keyboard.press('Escape')
  await page.getByLabel('搜尋 Rule').fill('M5.W.1')
  await expect(page.getByText('沒有符合的 Rule')).toBeVisible()
  expect(requested.filter((url) => url.includes('.CPreport_2'))).toEqual([])
})
