import { expect, test } from '@playwright/test'

test('an empty catalog leads to setup and uses the configured EDA tool names', async ({ page }) => {
  await page.route('**/api/v1/nodes', async (route) => {
    await route.fulfill({
      json: {
        nodes: [],
        tools: ['First', 'Second', 'Custom Tool'].map((name, i) => ({ id: String(i + 1), name })),
        upload_limit_bytes: null,
      },
    })
  })
  await page.goto('./')
  await expect(page.getByRole('heading', { name: '新增第一個 Node' })).toBeVisible()
  await page.getByRole('button', { name: '設定 Node 與工具' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('columnheader')).toHaveText([
    '順序',
    'Node',
    'First',
    'Second',
    'Custom Tool',
  ])
  await expect(dialog.locator('tbody tr')).toHaveCount(0)
  await dialog.getByRole('button', { name: '新增 Node' }).click()
  await dialog.getByLabel('新 Node 名稱').fill('Sample')
  await dialog.getByLabel('Sample Custom Tool 啟用').check()
  await expect(dialog.getByRole('button', { name: '儲存變更' })).toBeEnabled()
})
