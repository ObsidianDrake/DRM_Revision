import { readFileSync } from 'node:fs'
import { test, expect, type Page } from '@playwright/test'
import { edit, field, project, saved, toolButton, toolButtons } from './work-fixture'

async function changePath(page: Page, rid: string, rule = 'M3.L.0.T') {
  const path = './api/v1/revisions/' + rid + '/changes'
  const { items } = await (await page.request.get(path + '?q=' + rule)).json()
  return path + '/' + items[0].id
}

test('two tools use independent owner positions, status, QA and review with filterable history', async ({
  page,
}, info) => {
  const { revision_id } = await project(page)
  const change = await changePath(page, revision_id, 'PAD.14.2')
  const body = '已與 Owner 確認，下一版更新後再跑一次 QA。'
  expect(
    (await page.request.patch(change + '/note', { data: { version: 0, body } })).ok(),
  ).toBeTruthy()
  const name = field(page, 'Tool One 1st Owner')
  const status = field(page, 'Tool One 1st Status')
  await edit(page)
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
  await toolButton(page, 'Tool Two').click()
  await expect(name).toHaveCount(0)
  await edit(page)
  await field(page, 'Tool Two 2nd Owner 需求').selectOption('none')
  await expect(field(page, 'Tool Two 2nd Owner 需求')).toBeEnabled()
  await saved(page)
  await page.reload()
  await expect(name).toHaveValue('測試者')
  await expect(second).toHaveValue('Example')
  await expect(status).toHaveValue('1')
  await expect(field(page, 'Tool One 2nd Status')).toHaveValue('2')
  await expect(field(page, 'Tool One 2nd QA')).toBeChecked()
  await expect(field(page, 'Tool One 1st QA')).not.toBeChecked()
  await expect(field(page, 'Tool One Review')).toBeChecked()
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two 1st Status')).toHaveValue('0')
  await expect(field(page, 'Tool Two 2nd Owner 需求')).toHaveValue('none')
  await expect(field(page, 'Tool Two Review')).not.toBeChecked()
  expect(
    await page.locator('.rev-grid').evaluate((el) => el.scrollWidth === el.clientWidth),
  ).toBeTruthy()
  await expect(
    page.locator('.rule-note').getByText('已與 Owner 確認，下一版更新後再跑…', { exact: true }),
  ).toBeVisible()
  await page.screenshot({ path: info.outputPath('work.png') })
  await field(page, '修改紀錄').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.locator('article')).toHaveCount(8)
  await expect(dialog).toContainText('Tool One · 2nd · Status')
  await expect(dialog).toContainText('Wording')
  await page.keyboard.press('Escape')
  await toolButton(page, 'Tool One').click()
  await page.getByLabel('篩選 Owner 狀態').selectOption('2')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await toolButton(page, 'Tool Two').click()
  await expect(page.getByText('沒有符合的 Rule')).toBeVisible()
  await toolButton(page, 'Tool One').click()
  await expect(second).toBeVisible()
  await expect(field(page, 'Tool Two Review')).toHaveCount(0)
  await edit(page)
  await field(page, 'Tool One 2nd Status').selectOption('4')
  await expect(page.getByText('沒有符合的 Rule')).toBeVisible()
})

test('the grid shows saved notes immediately and supports clearing and rewriting', async ({
  page,
}) => {
  await project(page, { toolCount: 1 })
  await expect(page.locator('.owner-line input[type="checkbox"]')).toHaveCount(3)
  await expect(page.getByLabel(/2nd Owner/)).toHaveCount(0)
  await expect(toolButtons(page)).toHaveCount(0)
  const open = field(page, 'Note')
  await expect(open).toHaveText('—')
  await edit(page)
  await expect(open).toHaveText('新增 Note')
  await open.click()
  const dialog = page.getByRole('dialog')
  const note = dialog.getByLabel('Note', { exact: true })
  await expect(dialog.getByRole('textbox')).toHaveCount(1)
  await note.fill('備註一\n備註二')
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(open).toHaveText('備註一\n備註二')
  await expect(open.locator('span')).toHaveCSS('white-space', 'nowrap')
  await open.click()
  await expect(note).toHaveValue('備註一\n備註二')
  await note.clear()
  await page.mouse.click(1, 1)
  await expect(dialog).toHaveCount(0)
  await expect(open).toHaveText('新增 Note')
  await page.reload()
  await edit(page)
  await expect(open).toHaveText('新增 Note')
  await open.click()
  await expect(note).toHaveValue('')
  await note.fill('已確認')
  await dialog.getByRole('button', { name: '返回工作表' }).click()
  await expect(open).toHaveText('已確認')
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article')).toHaveCount(3)
})

test('existing notes show twenty characters on one line without fetching per-rule details', async ({
  page,
}, info) => {
  const { revision_id } = await project(page)
  const path = await changePath(page, revision_id)
  const body = '確認圖層名稱及間距值'.repeat(5)
  expect(body).toHaveLength(50)
  expect(
    (await page.request.patch(path + '/note', { data: { version: 0, body } })).ok(),
  ).toBeTruthy()
  const details: string[] = []
  page.on('request', (request) => {
    if (/\/changes\/\d+$/.test(request.url())) details.push(request.url())
  })
  await page.reload()
  const text = field(page, 'Note').locator('span')
  const preview = '確認圖層名稱及間距值確認圖層名稱及間距值…'
  await expect(text).toHaveText(preview)
  for (const width of [320, 390, 1280, 1366, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 })
    await expect
      .poll(() =>
        text.evaluate(
          (el) =>
            el.scrollWidth <= el.clientWidth &&
            el.scrollHeight <= el.clientHeight &&
            el.clientHeight === parseFloat(getComputedStyle(el).lineHeight) &&
            el.getBoundingClientRect().right <= window.innerWidth,
        ),
      )
      .toBeTruthy()
    if (width === 1280 || width === 1440)
      await page.screenshot({ path: info.outputPath('note-' + width + '.png') })
    if (width === 1280) {
      await field(page, '修改紀錄').click()
      await expect(page.getByRole('dialog', { name: '修改紀錄' })).toContainText(body)
      await page.keyboard.press('Escape')
    }
  }
  await toolButton(page, 'Tool Two').click()
  await expect(page.locator('.work-heading')).toHaveCount(1)
  await expect(text).toHaveText(preview)
  expect(details).toEqual([])
})

test('the preview counts whole characters and adds an ellipsis only after the twentieth', async ({
  page,
}) => {
  await project(page)
  await edit(page)
  const open = field(page, 'Note')
  const editor = page.getByRole('dialog').getByRole('textbox', { name: 'Note' })
  const twenty = '一二三四五六七八九十一二三四五六七八九👩‍💻'
  for (const suffix of ['', '字']) {
    await open.click()
    await editor.fill(twenty + suffix)
    await page.getByRole('button', { name: '返回工作表' }).click()
    await expect(open).toHaveText(twenty + (suffix ? '…' : ''))
  }
  await page.reload()
  await expect(open).toHaveText(twenty + '…')
  await open.click()
  await expect(editor).toHaveValue(twenty + '字')
})

test('comments stay out of the UI and a shortened note opens at its full current value', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  const path = await changePath(page, revision_id)
  const body = '既有內容'.repeat(75) + '\n最後一行'
  const open = field(page, 'Note')
  const dialog = page.getByRole('dialog')
  expect(
    (await page.request.patch(path + '/note', { data: { version: 0, body } })).ok(),
  ).toBeTruthy()
  await page.reload()
  await expect(open).toHaveText(body.slice(0, 20) + '…')
  await edit(page)
  await open.click()
  const note = dialog.getByRole('textbox', { name: 'Note' })
  await expect(note).toHaveValue(body)
  await expect(dialog.getByLabel(/Comment/)).toHaveCount(0)
  const edited = '更新' + body + '！'
  await note.fill(edited)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await expect(open).toHaveText(edited.slice(0, 20) + '…')
  const { annotations } = await (await page.request.get(path)).json()
  expect(annotations).toHaveLength(1)
  expect(annotations).toContainEqual({
    kind: 'note',
    target: 'change',
    version: 2,
    body: edited,
  })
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
  await edit(page)
  await edit(tab)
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

test('failed Note save keeps the draft and retries only the latest correction', async ({
  page,
}) => {
  await project(page)
  await edit(page)
  await field(page, 'Note').click()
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
  await note.fill('corrected draft')
  await page.keyboard.press('Escape')
  await expect(dialog.getByRole('alert')).toContainText('寫入失敗')
  await dialog.getByText('重試').click()
  await expect(dialog).toHaveCount(0)
  await saved(page)
  await page.reload()
  await expect(field(page, 'Note')).toHaveText('corrected draft')
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article')).toHaveCount(1)
  await expect(dialog.locator('article p')).toHaveText(['（空白）', 'corrected draft'])
  await page.keyboard.press('Escape')
  await field(page, 'Note').click()
  await expect(note).toHaveValue('corrected draft')
})

test('Note conflicts on close require a choice and never replay intermediate drafts', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  const path = (await changePath(page, revision_id)) + '/note'
  const open = field(page, 'Note')
  const dialog = page.getByRole('dialog')
  const note = dialog.getByRole('textbox', { name: 'Note' })
  const conflict = dialog.getByRole('alert')
  await edit(page)
  await open.click()
  await note.fill('我的第一版')
  const remote = await page.request.patch(path, { data: { version: 0, body: '其他人的註記' } })
  expect(remote.ok()).toBeTruthy()
  await page.keyboard.press('Escape')
  await expect(conflict).toContainText('資料庫 其他人的註記')
  await expect(conflict).toContainText('我的輸入 我的第一版')
  await note.fill('準備捨棄的草稿')
  await conflict.getByText('採用資料庫版本').click()
  await expect(note).toHaveValue('其他人的註記')
  await page.keyboard.press('Escape')
  await expect(open).toHaveText('其他人的註記')

  await open.click()
  await note.fill('我的第二版')
  const next = await page.request.patch(path, { data: { version: 1, body: '最新註記' } })
  expect(next.ok()).toBeTruthy()
  await page.mouse.click(1, 1)
  await expect(conflict).toContainText('資料庫 最新註記')
  await note.fill('最後確認')
  await conflict.getByText('重新送出我的值').click()
  await expect(dialog).toHaveCount(0)
  await expect(open).toHaveText('最後確認')
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article')).toHaveCount(3)
  await expect(dialog.locator('article').first().locator('p')).toHaveText(['最新註記', '最後確認'])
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
  await expect(owner).not.toBeEditable()
  await edit(page)
  await expect(owner).toBeEditable()
  await owner.fill('New owner')
  await saved(page)
  await field(page, 'Tool One 1st Status').selectOption('1')
  await field(page, 'Tool One 1st QA').check()
  await field(page, 'Tool One Review').check()
  await saved(page)
  const open = field(page, 'Note')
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
  await expect(open).toHaveText('Updated')
  await open.click()
  await expect(note).toHaveValue('Updated')
})

test('narrow screens and read-only snapshots', async ({ page }, info) => {
  const { revision_id } = await project(page)
  const path = await changePath(page, revision_id)
  const body = '既有唯讀註記仍可查看全文，請開啟確認完整內容。'
  expect(
    (await page.request.patch(path + '/note', { data: { version: 0, body } })).ok(),
  ).toBeTruthy()
  await page.setViewportSize({ width: 390, height: 860 })
  await page.route('**/api/v1/revisions/' + revision_id, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), archived: true } })
  })
  await page.reload()
  await expect(page.getByText('唯讀', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: '編輯', exact: true })).toHaveCount(0)
  await expect(field(page, 'Tool One 1st Owner')).not.toBeEditable()
  await expect(field(page, 'Tool One 1st Status')).toBeDisabled()
  await expect(field(page, 'Tool One Review')).toBeDisabled()
  expect(
    await page.locator('.rev-grid').evaluate((el) => el.scrollWidth === el.clientWidth),
  ).toBeTruthy()
  await page.screenshot({ path: info.outputPath('mobile.png') })
  await expect(field(page, 'Note')).toHaveText('既有唯讀註記仍可查看全文，請開啟確認完整…')
  await field(page, 'Note').click()
  const note = page.getByRole('dialog').getByLabel('Note', { exact: true })
  await expect(note).not.toBeEditable()
  await expect(note).toHaveValue(body)
  await page.keyboard.press('Escape')
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two Review')).toBeDisabled()
  await expect(field(page, 'Tool One Review')).toHaveCount(0)
  await expect(field(page, 'Note')).toHaveText(body.slice(0, 20) + '…')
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
  await edit(page)
  await first.fill('Example')
  await first.press('Enter')
  try {
    await expect(page.locator('.rev-pages .work-feedback')).toHaveText('儲存中')
    await expect(page.locator('#revision')).toBeDisabled()
    await expect(page.getByLabel('篩選 Owner 狀態')).toBeDisabled()
    await page.locator('aside .rev-links button').first().click()
    await expect(page.getByRole('status')).toContainText('未完成的變更')
    await expect(page).toHaveURL(new RegExp('/revisions/' + initial.revision_id + '$'))
    await expect(toolButton(page, 'Tool Two')).toBeDisabled()
    await field(page, 'Tool One Review').check()
    await expect(field(page, 'Tool One Review')).toBeEnabled()
    await expect(page.locator('.rev-pages .work-feedback')).toHaveText('儲存中')
  } finally {
    hold.resolve()
  }
  await saved(page)
  await expect(toolButton(page, 'Tool Two')).toBeEnabled()
  await page.locator('#revision').selectOption(next.revision_id)
  await expect(first).toHaveValue('')
  await expect(first).not.toBeEditable()
  await expect(field(page, 'Tool One Review')).not.toBeChecked()
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two 1st Owner')).toHaveValue('')
  await page.locator('#revision').selectOption(initial.revision_id)
  await expect(first).toHaveValue('Example')
  await expect(field(page, 'Tool One Review')).toBeChecked()
  await edit(page)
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
      const count = 3
      await expect(toolButtons(page).getByRole('button')).toHaveCount(toolCount === 1 ? 0 : 2)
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
      await expect(toolButtons(page)).toHaveCount(0)
      await expect(page.getByLabel(/1st Owner$/)).toHaveCount(3)
      await expect(page.getByLabel(/2nd Owner 需求$/)).toHaveCount(allowSecond ? 3 : 0)
      await expect(page.locator('tbody .review-check')).toHaveCount(3)
      await edit(page)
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
