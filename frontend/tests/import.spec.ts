import { test, expect, type Page } from '@playwright/test'

async function fillDates(page: Page) {
  await page.getByLabel('Tool One 到期日').fill('2026-12-23')
  await page.getByLabel('Tool Two 到期日').fill('2026-12-27')
}
const importAction = { name: '匯入 CPreport / JSON', exact: true }

test('import two reports, view old data, deduplicate and refresh', async ({ page }, info) => {
  await page.goto('./')
  await page.getByRole('main').getByRole('button', importAction).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByRole('button', { name: /建立新 Project|新增 Revision/ })).toHaveCount(0)
  await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
  await dialog.getByLabel('Project').fill('Project A')
  await fillDates(page)
  await page.locator('input[type=file]').setInputFiles('../samples/DRM.Diff.CPreport')
  await page.mouse.click(5, 5)
  await expect(dialog).toBeVisible()
  await dialog.screenshot({ path: info.outputPath('import-report.png') })
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.locator('main .warning')).toContainText('節錄')
  await expect(page.locator('tbody tr')).toHaveCount(6)
  await page.getByRole('button', { name: 'M3.L.0.T' }).click()
  await expect(dialog).toContainText('5.9')
  await expect(dialog).not.toContainText('`')
  await dialog.getByText('Inline').click()
  await page.keyboard.press('Escape')
  const [projectId, revisionId] = page
    .url()
    .match(/projects\/(\d+)\/revisions\/(\d+)/)!
    .slice(1)
  await expect(page.getByRole('button', { name: '新增 Revision' })).toHaveCount(0)
  await page.getByRole('button', importAction).click()
  await expect(dialog.getByLabel('Project')).toHaveValue('Project A')
  await fillDates(page)
  await page.locator('input[type=file]').setInputFiles('../samples/DRM.Diff.CPreport')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.getByRole('status')).toContainText('此檔案已匯入')
  await expect(page.locator('.rev-links button')).toHaveCount(1)
  await page.getByRole('button', importAction).click()
  await fillDates(page)
  await page.locator('input[type=file]').setInputFiles('../samples/DRM.Next.CPreport')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.getByRole('button', { name: 'PAD.14.2' })).toBeVisible()
  expect(page.url()).toContain('/projects/' + projectId + '/revisions/')
  await expect(page.locator('aside .rev-links button span')).toHaveText([
    'revision-b.zip → revision-c.zip',
    'revision-a.zip → revision-b.zip',
  ])
  const path = 'api/v1/revisions/' + page.url().split('/').pop() + '/changes'
  const { items } = await (await page.request.get(path + '?change_type=modified')).json()
  const note = await page.request.patch(path + '/' + items[0].id + '/note', {
    data: { version: 0, body: '審查紀錄\nverify 0.08' },
  })
  expect(note.ok()).toBeTruthy()
  await page.reload()
  await expect(page.getByRole('button', { name: 'PAD.14.2' })).toBeVisible()
  await page.getByRole('button', { name: 'M3.L.0.T' }).click()
  await expect(dialog).toContainText('審查紀錄')
  await page.keyboard.press('Escape')
  await page.locator('#revision').selectOption(revisionId)
  await expect(page.getByRole('button', { name: 'PAD.14.1' })).toBeVisible()
  await page.getByRole('button', { name: /^Modified/i }).click()
  await expect(page.locator('tbody tr')).toHaveCount(2)
  await page.getByLabel('搜尋 Rule').fill('PAD')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await page.locator('.rev-links button').first().click()
  await expect(page.getByRole('button', { name: 'PAD.14.2' })).toBeVisible()
  await expect(page.locator('main')).toContainText('2026-12-27')
  await expect(page.locator('tbody tr')).toHaveCount(3)
  await page.screenshot({ path: info.outputPath('revision-workspace.png') })
})

test('JSON and CPreport use the same project field and create one revision per import', async ({
  page,
}) => {
  await page.goto('./')
  const dialog = page.getByRole('dialog')
  const project = dialog.getByLabel('Project')
  const file = dialog.locator('input[type=file]')
  await page.locator('aside').getByRole('button', importAction).click()
  await dialog.getByLabel('Node').selectOption({ label: 'Beta' })
  await fillDates(page)
  await file.setInputFiles('../samples/Demo.ChangeSet.json')
  await project.fill('   ')
  await expect(dialog.getByRole('button', { name: '匯入', exact: true })).toBeDisabled()
  await project.fill('  JSON 測試  ')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Example Mask' })).toBeVisible()
  await expect(page.locator('.rev-links button')).toHaveCount(1)
  const url = page.url()

  await page.getByRole('button', importAction).click()
  await expect(project).toHaveValue('JSON 測試')
  await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
  await expect(project).toHaveValue('')
  await expect(dialog.locator('datalist option[value="JSON 測試"]')).toHaveCount(0)
  await dialog.getByLabel('Node').selectOption({ label: 'Beta' })
  await expect(dialog.locator('datalist option[value="JSON 測試"]')).toHaveCount(1)
  await project.fill('JSON 測試 ')
  await fillDates(page)
  await file.setInputFiles('../samples/DRM.Diff.CPreport')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.locator('.rev-links button')).toHaveCount(2)
  await expect(page.locator('tbody tr')).toHaveCount(6)

  await page.getByRole('button', importAction).click()
  await fillDates(page)
  await file.setInputFiles('../samples/Demo.ChangeSet.json')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page).toHaveURL(url)
  await expect(page.locator('.rev-links button')).toHaveCount(2)
})

test('a project created in another tab requires explicit retargeting without losing the file', async ({
  page,
  context,
}) => {
  const other = await context.newPage()
  for (const tab of [page, other]) {
    await tab.goto('./')
    await tab.locator('aside').getByRole('button', importAction).click()
    const dialog = tab.getByRole('dialog')
    await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
    await dialog.getByLabel('Project').fill('Shared Project')
    await fillDates(tab)
    await dialog
      .locator('input[type=file]')
      .setInputFiles(tab === page ? '../samples/DRM.Next.CPreport' : '../samples/DRM.Diff.CPreport')
  }
  await other.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(other.locator('.rev-links button')).toHaveCount(1)
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(dialog.getByRole('alert')).toContainText('同名 Project')
  await expect(dialog).toContainText('DRM.Next.CPreport')
  await expect(dialog.getByLabel('Tool Two 到期日')).toHaveValue('2026-12-27')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.locator('.rev-links button')).toHaveCount(2)
  expect(page.url().split('/revisions/')[0]).toBe(other.url().split('/revisions/')[0])
})

test('Type labels and diff colors follow the selected rule', async ({ page }, info) => {
  await page.goto('./')
  await page.getByRole('main').getByRole('button', importAction).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
  await dialog.getByLabel('Project').fill('Type Review')
  await fillDates(page)
  await dialog.locator('input[type=file]').setInputFiles('../samples/DRM.Next.CPreport')
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(page.getByRole('columnheader', { name: 'Type', exact: true })).toBeVisible()

  const colors = new Set<string>()
  for (const [type, name, signs] of [
    ['New', 'PAD.14.2', ['+']],
    ['Remove', 'VIA.C.0.tm', ['−']],
    ['Modified', 'M3.L.0.T', ['−', '+']],
  ] as const) {
    await page.getByRole('button', { name: new RegExp('^' + type + ' 1$') }).click()
    await expect(page.locator('tbody tr')).toHaveCount(1)
    const tag = page.locator('tbody .rev-tag')
    await expect(tag).toHaveText(type)
    const color = await tag.evaluate((el) => getComputedStyle(el).backgroundColor)
    colors.add(color)
    await page.getByRole('button', { name, exact: true }).click()
    const headingTag = dialog.locator('header .rev-tag')
    await expect(headingTag).toHaveText(type)
    await expect(headingTag).toHaveCSS('background-color', color)
    await expect(dialog.locator('.diff-sign')).toHaveText([...signs])
    await expect(dialog.getByRole('button', { name: 'Split' })).toHaveCount(signs.length - 1)
    await expect(dialog.locator('.diff-caption span')).toHaveCount(signs.length)
    if (type !== 'Modified') {
      await expect(dialog.locator('.diff-caption strong')).toHaveText(
        type === 'New' ? 'DRM2 · New' : 'DRM1 · Old',
      )
      await dialog.screenshot({ path: info.outputPath(type + '.png') })
      await page.setViewportSize({ width: 375, height: 720 })
      await expect(headingTag).toBeInViewport()
      await expect(dialog.locator('code')).toBeVisible()
      expect(await dialog.evaluate((d) => d.scrollWidth <= d.clientWidth)).toBeTruthy()
      await page.setViewportSize({ width: 1440, height: 900 })
    }
    await page.mouse.click(5, 5)
    await expect(dialog).toHaveCount(0)
  }
  expect(colors.size).toBe(3)
})

test('add node with one tool and reject unknown data before commit', async ({ page }) => {
  await page.goto('./')
  await page.getByRole('button', { name: '設定', exact: true }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: '新增 Node' }).click()
  await dialog.getByLabel('新 Node 名稱').fill('Demo Node')
  await dialog.getByRole('switch', { name: 'Demo Node Tool One 啟用' }).check()
  await dialog.getByText('儲存變更').click()
  await expect(dialog).toHaveCount(0)
  await page.getByRole('main').getByRole('button', importAction).click()
  await dialog.getByLabel('Node').selectOption({ label: 'Demo Node' })
  await dialog.getByLabel('Project').fill('demo')
  await dialog.getByLabel('Tool One 到期日').fill('2026-12-24')
  await expect(dialog.getByLabel('Tool Two 到期日')).toHaveCount(0)
  await page.locator('input[type=file]').setInputFiles({
    name: 'bad.CPreport',
    mimeType: 'application/octet-stream',
    buffer: Buffer.from('unknown'),
  })
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  await expect(dialog.getByRole('alert')).toContainText('第 1 行')
})

test('one upload over 5 MiB, locked during processing, no preview or duplicate request', async ({
  page,
}) => {
  await page.goto('./')
  await page.locator('aside').getByRole('button', importAction).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).not.toContainText(/預覽|上限|5 MB/)
  await dialog.getByLabel('Node').selectOption({ label: 'Alpha' })
  await dialog.getByLabel('Project').fill('Large Report')
  await fillDates(page)
  const content = Buffer.from(
    JSON.stringify({
      schema_version: 1,
      report: 'large.CPreport',
      rules: [
        ...Array(6000).fill({
          name: 'ignored',
          rule_type: 'SAME',
          description: { old: 'x'.repeat(1000) },
        }),
        { name: 'Rule.Only', rule_type: 'New', description: { new: 'new rule' } },
      ],
    }),
  )
  expect(content.length).toBeGreaterThan(5 * 1024 * 1024)
  await dialog
    .locator('input[type=file]')
    .setInputFiles({ name: 'large.json', mimeType: 'application/json', buffer: content })
  // A local server can finish before React paints the processing state.
  // Pause both sides of the real upload and assert each state while it is active.
  const client = await page.context().newCDPSession(page)
  const requests: string[] = []
  const sending = Promise.withResolvers<void>()
  const processing = Promise.withResolvers<void>()
  client.on('Fetch.requestPaused', async ({ requestId, request, responseStatusCode }) => {
    if (responseStatusCode === undefined) {
      requests.push(request.url)
      await sending.promise
    } else {
      await processing.promise
    }
    await client.send('Fetch.continueRequest', { requestId })
  })
  const urlPattern = '**/api/v1/imports*'
  await client.send('Fetch.enable', {
    patterns: [
      { urlPattern, requestStage: 'Request' },
      { urlPattern, requestStage: 'Response' },
    ],
  })
  await dialog.getByRole('button', { name: '匯入', exact: true }).click()
  try {
    await expect(dialog.getByRole('status')).toContainText('正在上傳')
    await expect(dialog.getByRole('button', { name: '匯入中…' })).toBeDisabled()
    await page.keyboard.press('Escape')
    await expect(dialog).toBeVisible()
    sending.resolve()
    await expect(dialog.getByRole('status')).toContainText('正在解析')
    await expect(dialog.getByRole('button', { name: '匯入中…' })).toBeDisabled()
  } finally {
    sending.resolve()
    processing.resolve()
  }
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await expect(page.getByRole('button', { name: 'Rule.Only' })).toBeVisible()
  await client.detach()
  expect(requests).toHaveLength(1)
  expect(new URL(requests[0]).pathname).toMatch(/\/imports$/)
  expect(requests[0]).not.toContain('preview_token')
})
