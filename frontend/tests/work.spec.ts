import { readFileSync } from 'node:fs'
import { test, expect } from '@playwright/test'
import { field, project, saved } from './work-fixture'

test('two tools use independent owner positions, status, QA and review with filterable history', async ({
  page,
}, info) => {
  await project(page)
  const name = field(page, 'Tool One 1st Owner')
  const status = field(page, 'Tool One 1st Status')
  await name.fill('  測試者  ')
  await name.press('Enter')
  await saved(page)
  await expect(name).toHaveValue('測試者')
  await status.selectOption('1')
  await saved(page)
  await field(page, 'Tool One 2nd Owner 需求').selectOption('required')
  const second = field(page, 'Tool One 2nd Owner')
  await expect(second).toBeVisible()
  await second.fill('Example')
  await second.press('Enter')
  await saved(page)
  await field(page, 'Tool One 2nd Status').selectOption('2')
  await saved(page)
  await field(page, 'Tool One 2nd QA').check()
  await saved(page)
  await field(page, 'Tool One Review').check()
  await saved(page)
  await field(page, 'Tool Two 2nd Owner 需求').selectOption('none')
  await expect(field(page, 'Tool Two 2nd Owner 需求')).toBeEnabled()
  await saved(page)
  await page.reload()
  await expect(name).toHaveValue('測試者')
  await expect(second).toHaveValue('Example')
  await expect(status).toHaveValue('1')
  await expect(field(page, 'Tool One 2nd Status')).toHaveValue('2')
  await expect(field(page, 'Tool Two 1st Status')).toHaveValue('0')
  await expect(field(page, 'Tool Two 2nd Owner 需求')).toHaveValue('none')
  await expect(field(page, 'Tool One 2nd QA')).toBeChecked()
  await expect(field(page, 'Tool One 1st QA')).not.toBeChecked()
  await expect(field(page, 'Tool One Review')).toBeChecked()
  await expect(field(page, 'Tool Two Review')).not.toBeChecked()
  expect(
    await page.locator('.rev-grid').evaluate((el) => el.scrollWidth === el.clientWidth),
  ).toBeTruthy()
  await page.screenshot({ path: info.outputPath('work.png') })
  await field(page, '修改紀錄').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('article')).toHaveCount(8)
  await expect(dialog).toContainText('Tool One · 2nd · Status')
  await expect(dialog).toContainText('Wording')
  await page.keyboard.press('Escape')
  await page.getByLabel('篩選 Owner 狀態').selectOption('2')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await page.getByLabel('篩選 EDA 工具').selectOption({ label: 'Tool Two' })
  await expect(page.getByText('沒有符合的 Rule')).toBeVisible()
  await page.getByLabel('篩選 EDA 工具').selectOption({ label: 'Tool One' })
  await expect(second).toBeVisible()
  await expect(field(page, 'Tool Two Review')).toHaveCount(0)
  await field(page, 'Tool One 2nd Status').selectOption('4')
  await expect(page.getByText('沒有符合的 Rule')).toBeVisible()
})

test('annotations persist through dismissal, reopen with their latest versions and clear', async ({
  page,
}) => {
  await project(page, { toolCount: 1 })
  await expect(page.locator('.owner-line input[type="checkbox"]')).toHaveCount(3)
  await expect(page.getByLabel(/2nd Owner/)).toHaveCount(0)
  await expect(page.getByLabel('篩選 EDA 工具')).toHaveCount(0)
  const open = field(page, 'Comment 與 Note')
  await open.click()
  const dialog = page.getByRole('dialog')
  const comment = dialog.getByLabel('Comment', { exact: true })
  const note = dialog.getByLabel('Note', { exact: true })
  await comment.fill('中文\nEnglish')
  await note.fill('備註一\n備註二')
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(open).toHaveClass(/annotated/)
  await open.click()
  await expect(comment).toHaveValue('中文\nEnglish')
  await expect(note).toHaveValue('備註一\n備註二')
  await comment.clear()
  await dialog.getByRole('button', { name: '返回工作表' }).click()
  await expect(dialog).toHaveCount(0)
  await page.reload()
  await open.click()
  await expect(comment).toHaveValue('')
  await expect(note).toHaveValue('備註一\n備註二')
  await note.clear()
  await page.mouse.click(1, 1)
  await expect(dialog).toHaveCount(0)
  await expect(open).not.toHaveClass(/annotated/)
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article')).toHaveCount(4)
})

test('version conflict retains both values until the editor chooses a resolution', async ({
  page,
  context,
}) => {
  await project(page)
  const tab = await context.newPage()
  await tab.goto(page.url())
  const owner = 'Tool One 1st Owner'
  await expect(field(tab, owner)).toHaveValue('')
  await field(page, owner).fill('First')
  await field(page, owner).press('Enter')
  await saved(page)
  await field(tab, owner).fill('Second')
  await field(tab, owner).press('Enter')
  const conflict = tab.getByRole('alert')
  await expect(conflict).toContainText('First')
  await expect(conflict).toContainText('Second')
  await expect(tab.locator('#revision')).toBeDisabled()
  await conflict.getByText('採用資料庫版本').click()
  await expect(field(tab, owner)).toHaveValue('First')
  await field(tab, owner).fill('Third')
  await field(tab, owner).press('Enter')
  await saved(tab)
  await field(page, owner).fill('Fourth')
  await field(page, owner).press('Enter')
  await page.getByText('重新送出我的值').click()
  await saved(page)
  await tab.reload()
  await expect(field(tab, owner)).toHaveValue('Fourth')
})

test('failed PATCH keeps the note draft, blocks dismissal and can be retried', async ({ page }) => {
  await project(page)
  await field(page, 'Comment 與 Note').click()
  const dialog = page.getByRole('dialog')
  await page.route(
    '**/changes/*/note',
    (route) =>
      route.fulfill({
        status: 500,
        json: { error: { code: 'transaction_failed', message: '寫入失敗' } },
      }),
    { times: 1 },
  )
  const note = dialog.getByLabel('Note', { exact: true })
  await note.fill('retain this')
  await dialog.getByRole('button', { name: '關閉' }).click()
  await expect(dialog.getByRole('alert')).toContainText('寫入失敗')
  await expect(note).toHaveValue('retain this')
  await dialog.getByText('重試').click()
  await saved(page)
  await page.keyboard.press('Escape')
  await page.reload()
  await field(page, 'Comment 與 Note').click()
  await expect(note).toHaveValue('retain this')
})

test('legacy source keeps the badge and allows editing work and notes', async ({ page }) => {
  const { revision_id } = await project(page, { toolCount: 1 })
  await page.route('**/api/v1/revisions/' + revision_id, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), source: 'legacy' } })
  })
  await page.reload()
  await expect(page.getByText('Legacy', { exact: true })).toBeVisible()
  const owner = field(page, 'Tool One 1st Owner')
  await expect(owner).toBeEditable()
  await owner.fill('New owner')
  await saved(page)
  await field(page, 'Tool One 1st Status').selectOption('1')
  await field(page, 'Tool One 1st QA').check()
  await field(page, 'Tool One Review').check()
  await saved(page)
  const open = field(page, 'Comment 與 Note')
  await open.click()
  const note = page.getByRole('dialog').getByLabel('Note', { exact: true })
  await note.fill('Updated')
  await page.getByRole('button', { name: '返回工作表' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await page.reload()
  await expect(owner).toHaveValue('New owner')
  await expect(field(page, 'Tool One 1st Status')).toHaveValue('1')
  await expect(field(page, 'Tool One 1st QA')).toBeChecked()
  await expect(field(page, 'Tool One Review')).toBeChecked()
  await open.click()
  await expect(note).toHaveValue('Updated')
})

test('narrow screens and read-only snapshots', async ({ page }, info) => {
  const { revision_id } = await project(page)
  await page.setViewportSize({ width: 390, height: 860 })
  await page.route('**/api/v1/revisions/' + revision_id, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), archived: true } })
  })
  await page.reload()
  await expect(page.getByText('唯讀')).toBeVisible()
  await expect(field(page, 'Tool One 1st Owner')).not.toBeEditable()
  await expect(field(page, 'Tool One 1st Status')).toBeDisabled()
  await expect(field(page, 'Tool One Review')).toBeDisabled()
  expect(
    await page.locator('.rev-grid').evaluate((el) => el.scrollWidth === el.clientWidth),
  ).toBeTruthy()
  await page.screenshot({ path: info.outputPath('mobile.png') })
  await field(page, 'Comment 與 Note').click()
  await expect(page.getByRole('dialog').getByLabel('Comment', { exact: true })).not.toBeEditable()
})

test('a pending write blocks navigation and a later revision keeps its own work', async ({
  page,
}) => {
  const initial = await project(page)
  const base = './api/v1/revisions/' + initial.revision_id
  const { tools } = await (await page.request.get(base)).json()
  const upload = await page.request.post('./api/v1/imports', {
    params: {
      filename: 'Other.CPreport',
      target: JSON.stringify({
        node_id: (
          await (
            await page.request.get('./api/v1/projects/' + initial.project_id + '/revisions')
          ).json()
        ).node_id,
        project_id: initial.project_id,
        deadlines: Object.fromEntries(tools.map((tool: { id: string }) => [tool.id, '2027-02-10'])),
      }),
    },
    data: readFileSync('../samples/DRM.Diff.CPreport'),
  })
  expect(upload.ok()).toBeTruthy()
  const next = await upload.json()
  await page.reload()
  const hold = Promise.withResolvers<void>()
  await page.route(
    '**/work/*',
    async (route) => {
      await hold.promise
      await route.continue()
    },
    { times: 1 },
  )
  const first = field(page, 'Tool One 1st Owner')
  await first.fill('Example')
  await first.press('Enter')
  try {
    await expect(page.locator('.rev-pages .work-feedback')).toHaveText('儲存中')
    await expect(page.locator('#revision')).toBeDisabled()
    await expect(page.getByLabel('篩選 Owner 狀態')).toBeDisabled()
    await page.locator('aside .rev-links button').first().click()
    await expect(page.getByRole('status')).toContainText('未完成的變更')
    await expect(page).toHaveURL(new RegExp('/revisions/' + initial.revision_id + '$'))
    await field(page, 'Tool Two Review').check()
    await expect(field(page, 'Tool Two Review')).toBeEnabled()
    await expect(page.locator('.rev-pages .work-feedback')).toHaveText('儲存中')
  } finally {
    hold.resolve()
  }
  await saved(page)
  await page.locator('#revision').selectOption(next.revision_id)
  await expect(first).toHaveValue('')
  await expect(field(page, 'Tool Two Review')).not.toBeChecked()
  await page.locator('#revision').selectOption(initial.revision_id)
  await expect(first).toHaveValue('Example')
  await expect(field(page, 'Tool Two Review')).toBeChecked()
  await first.clear()
  await first.press('Enter')
  await saved(page)
  await page.reload()
  await expect(first).toHaveValue('')
})

test('all four layouts hide disabled tools and retain the imported owner policy', async ({
  page,
}) => {
  for (const toolCount of [1, 2]) {
    for (const allowSecond of [true, false]) {
      const { nodeId } = await project(page, { toolCount, allowSecond })
      const count = 3 * toolCount
      await expect(page.getByLabel(/1st Owner$/)).toHaveCount(count)
      await expect(page.getByLabel(/2nd Owner 需求$/)).toHaveCount(allowSecond ? count : 0)
      await expect(page.locator('tbody .review-check')).toHaveCount(count)
      const { nodes, tools } = await (await page.request.get('./api/v1/nodes')).json()
      const node = nodes.find((item: { id: string }) => item.id === nodeId)
      const changed = await page.request.put('./api/v1/nodes/' + nodeId, {
        data: {
          order: node.order,
          code: node.name,
          version: node.version,
          tools: { [tools[0].id]: !allowSecond },
        },
      })
      expect(changed.ok(), await changed.text()).toBeTruthy()
      await page.reload()
      await expect(page.locator('.work-heading strong')).toHaveText(['Tool One'])
      await expect(page.getByLabel(/1st Owner$/)).toHaveCount(3)
      await expect(page.getByLabel(/2nd Owner 需求$/)).toHaveCount(allowSecond ? 3 : 0)
      await expect(page.locator('tbody .review-check')).toHaveCount(3)
      if (allowSecond) {
        await field(page, 'Tool One 2nd Owner 需求').selectOption('required')
        await expect(field(page, 'Tool One 2nd Owner')).toBeEditable()
      }
      await field(page, 'Tool One 1st Owner').fill('Editor')
      await saved(page)
      await page.reload()
      await expect(field(page, 'Tool One 1st Owner')).toHaveValue('Editor')
      await expect(page.getByLabel(/2nd Owner$/)).toHaveCount(allowSecond ? 1 : 0)
    }
  }
})
