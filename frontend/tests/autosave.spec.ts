import { test, expect, type Page } from '@playwright/test'
import { edit, field, finishEditing, project, saved, toolButton } from './work-fixture'

const owner = (page: Page) => field(page, 'Tool One 1st Owner')
const state = (page: Page) => page.locator('.rev-pages .work-feedback')

function guarded(page: Page) {
  return page.evaluate(() => !window.dispatchEvent(new Event('beforeunload', { cancelable: true })))
}

async function changes(page: Page, rid: string, fieldName: string) {
  const response = await page.request.get('./api/v1/revisions/' + rid + '/history')
  expect(response.ok()).toBeTruthy()
  const events: { field: string; new: unknown }[] = await response.json()
  return events
    .reverse()
    .filter((e) => e.field === fieldName)
    .map((e) => e.new)
}

test('the worksheet starts locked and only saves changes in edit mode', async ({ page }) => {
  const { revision_id } = await project(page)
  const writes: string[] = []
  page.on('request', (request) => {
    if (request.method() === 'PATCH') writes.push(request.url())
  })
  const openNote = field(page, 'Note')
  const note = page.getByRole('dialog').getByRole('textbox', { name: 'Note' })
  const review = field(page, 'Tool One Review')
  await expect(state(page)).toHaveText('唯讀')
  await expect(owner(page)).not.toBeEditable()
  await expect(field(page, 'Tool One 1st Status')).toBeDisabled()
  await expect(field(page, 'Tool One 1st QA')).toBeDisabled()
  await expect(field(page, 'Tool One 2nd Owner 需求')).toBeDisabled()
  await expect(review).toBeDisabled()
  await owner(page).pressSequentially('oops')
  await expect(owner(page)).toHaveValue('')
  await openNote.click()
  await expect(note).not.toBeEditable()
  await page.keyboard.press('Escape')
  await field(page, '修改紀錄').click()
  await expect(page.getByRole('dialog', { name: '修改紀錄' })).toBeVisible()
  await page.keyboard.press('Escape')
  await page.getByLabel('搜尋 Rule').fill('M3.L.0.T')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await edit(page)
  await expect(owner(page)).toBeEditable()
  expect(writes).toHaveLength(0)
  await owner(page).fill('First')
  await saved(page)
  await expect(owner(page)).toBeFocused()
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['First'])
  await openNote.click()
  await note.fill('僅供測試')
  expect(await changes(page, revision_id, 'note')).toEqual([])
  await page.keyboard.press('Escape')
  await saved(page)
  expect(await changes(page, revision_id, 'note')).toEqual(['僅供測試'])
  await finishEditing(page).click()
  await expect(state(page)).toHaveText('唯讀')
  await expect(owner(page)).not.toBeEditable()
  await expect(review).toBeDisabled()
  await expect(page.getByLabel('搜尋 Rule')).toHaveValue('M3.L.0.T')
  await openNote.click()
  await expect(note).toHaveValue('僅供測試')
  await expect(note).not.toBeEditable()
  await page.keyboard.press('Escape')
  expect(writes).toHaveLength(2)
  await edit(page)
  await owner(page).fill('Second')
  await saved(page)
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two 1st Owner')).not.toBeEditable()
  await toolButton(page, 'Tool One').click()
  await expect(owner(page)).not.toBeEditable()
  await expect(owner(page)).toHaveValue('Second')
  await edit(page)
  await page.reload()
  await expect(owner(page)).not.toBeEditable()
  await expect(owner(page)).toHaveValue('Second')
  expect(writes).toHaveLength(3)
})

test('rapid input stays editable, writes every version in order and lets other fields commit', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  const hold = Promise.withResolvers<void>()
  const sent: [string | null, number][] = []
  await page.route('**/work/*', async (route) => {
    const { field, value, version } = route.request().postDataJSON()
    if (field === 'owner') {
      sent.push([value, version])
      if (sent.length === 1) await hold.promise
    }
    await route.continue()
  })
  try {
    await owner(page).pressSequentially('ABC')
    await owner(page).clear()
    await owner(page).fill('A')
    await expect(owner(page)).toBeFocused()
    await expect(owner(page)).toHaveValue('A')
    await expect(state(page)).toHaveText('儲存中')
    await expect(finishEditing(page)).toBeDisabled()
    expect(await guarded(page)).toBe(true)
    await expect(toolButton(page, 'Tool Two')).toBeDisabled()
    const review = field(page, 'Tool One Review')
    const committed = page.waitForResponse(
      (response) => response.request().method() === 'PATCH' && response.ok(),
    )
    await review.check()
    await committed
    expect(await changes(page, revision_id, 'reviewed')).toEqual([true])
    expect(sent).toEqual([['A', 1]])
    await expect(state(page)).toHaveText('儲存中')
  } finally {
    hold.resolve()
  }
  await saved(page)
  await expect(finishEditing(page)).toBeEnabled()
  expect(sent).toEqual([
    ['A', 1],
    ['AB', 2],
    ['ABC', 3],
    [null, 4],
    ['A', 5],
  ])
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['A', 'AB', 'ABC', null, 'A'])
  expect(await guarded(page)).toBe(false)
  await owner(page).fill('Test ')
  await saved(page)
  await expect(owner(page)).toHaveValue('Test ')
  await owner(page).pressSequentially('Name')
  await saved(page)
  await page.reload()
  await expect(owner(page)).toHaveValue('Test Name')
})

test('Chrome IME composition sends only confirmed owner and multiline note text', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  const client = await page.context().newCDPSession(page)
  const compose = (text: string) =>
    client.send('Input.imeSetComposition', {
      text,
      selectionStart: text.length,
      selectionEnd: text.length,
    })
  const confirm = (text: string) => client.send('Input.insertText', { text })
  const payloads: unknown[] = []
  page.on('request', (request) => {
    if (request.method() === 'PATCH') payloads.push(request.postDataJSON())
  })
  await owner(page).focus()
  await compose('ㄓ')
  await compose('ㄓㄨㄥ')
  await expect(state(page)).toHaveText('組字中')
  await expect(finishEditing(page)).toBeDisabled()
  expect(await guarded(page)).toBe(true)
  expect(payloads).toHaveLength(0)
  await confirm('中')
  await saved(page)
  await expect(owner(page)).toBeFocused()
  await compose('cancel')
  await compose('')
  await saved(page)
  await expect(owner(page)).toHaveValue('中')
  expect(payloads).toHaveLength(1)
  await field(page, 'Note').click()
  const note = page.getByRole('dialog').getByLabel('Note', { exact: true })
  await note.fill('First line\n')
  await compose('かな')
  await expect(state(page)).toHaveText('組字中')
  expect(payloads).toHaveLength(1)
  await confirm('仮名')
  await expect(state(page)).toHaveText('關閉時儲存')
  await expect(note).toBeFocused()
  expect(payloads).toHaveLength(1)
  await page.keyboard.press('Escape')
  await saved(page)
  expect(payloads).toHaveLength(2)
  expect(await changes(page, revision_id, 'note')).toEqual(['First line\n仮名'])
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['中'])
})

test('offline drafts can continue, navigation is guarded and retry preserves their order', async ({
  page,
  context,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  const url = page.url()
  await context.setOffline(true)
  try {
    await owner(page).fill('Before')
    await expect(state(page)).toContainText('儲存失敗')
    await expect(finishEditing(page)).toBeDisabled()
    await owner(page).fill('After')
    await expect(owner(page)).toHaveValue('After')
    expect(await guarded(page)).toBe(true)
    await page.evaluate(() => {
      location.hash = '#/'
    })
    await expect(page.getByRole('status')).toContainText('未完成的變更')
    await expect(page).toHaveURL(url)
    await expect(owner(page)).toHaveValue('After')
  } finally {
    await context.setOffline(false)
  }
  await page.getByRole('button', { name: '重試' }).click()
  await saved(page)
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['Before', 'After'])
  await page.reload()
  await expect(owner(page)).toHaveValue('After')
})

test('lost acknowledgement cannot duplicate an audit event or overwrite silently', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  await page.route(
    '**/work/*',
    async (route) => {
      const response = await route.fetch()
      expect(response.ok()).toBeTruthy()
      await route.abort('connectionfailed')
    },
    { times: 1 },
  )
  await owner(page).fill('Committed')
  await expect(state(page)).toContainText('儲存失敗')
  await owner(page).fill('Next')
  await page.getByRole('button', { name: '重試' }).click()
  await expect(state(page)).toContainText('編輯衝突')
  await expect(finishEditing(page)).toBeDisabled()
  await expect(page.getByRole('alert')).toContainText('資料庫 Committed')
  await expect(page.getByRole('alert')).toContainText('我的輸入 Next')
  await page.getByText('重新送出我的值').click()
  await saved(page)
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['Committed', 'Next'])
})

test('repeated tab conflicts require a fresh choice and submit only the compared draft', async ({
  page,
  context,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  const other = await context.newPage()
  await other.goto(page.url())
  await expect(owner(other)).toHaveValue('')
  await edit(other)
  const hold = Promise.withResolvers<void>()
  await page.route(
    '**/work/*',
    async (route) => {
      await hold.promise
      await route.continue()
    },
    { times: 1 },
  )
  try {
    await owner(page).pressSequentially('ABC')
    await owner(other).fill('First')
    await saved(other)
  } finally {
    hold.resolve()
  }
  const alert = page.getByRole('alert')
  await expect(alert).toContainText('資料庫 First')
  await expect(alert).toContainText('我的輸入 ABC')
  await owner(other).fill('Second')
  await saved(other)
  await owner(page).fill('Final')
  await alert.getByText('重新送出我的值').click()
  await expect(alert).toContainText('資料庫 Second')
  await expect(alert).toContainText('我的輸入 Final')
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['First', 'Second'])
  await alert.getByText('重新送出我的值').click()
  await saved(page)
  expect(await changes(page, revision_id, 'owner_label')).toEqual(['First', 'Second', 'Final'])
  await other.reload()
  await expect(owner(other)).toHaveValue('Final')
})

test('rapid status changes and checkbox toggles remain independent on the same owner', async ({
  page,
}) => {
  const { revision_id } = await project(page)
  await edit(page)
  const hold = Promise.withResolvers<void>()
  const first: string[] = []
  await page.route('**/work/*', async (route) => {
    first.push(route.request().postDataJSON().field)
    await hold.promise
    await route.continue()
  })
  const status = field(page, 'Tool One 1st Status')
  const qa = field(page, 'Tool One 1st QA')
  try {
    await status.selectOption('1')
    await status.selectOption('2')
    await status.selectOption('0')
    await qa.check()
    await qa.uncheck()
    await expect.poll(() => first).toEqual(['status', 'qa'])
    await expect(status).toHaveValue('0')
    await expect(qa).not.toBeChecked()
    await expect(state(page)).toHaveText('儲存中')
  } finally {
    hold.resolve()
  }
  await saved(page)
  expect(await changes(page, revision_id, 'status_code')).toEqual([1, 2, 0])
  expect(await changes(page, revision_id, 'qa_checked')).toEqual([true, false])
})

test('Note stays local through pauses and blur, then records only the final value on close', async ({
  page,
}) => {
  await page.clock.install()
  const { revision_id } = await project(page)
  await edit(page)
  await field(page, 'Note').click()
  const dialog = page.getByRole('dialog')
  const note = dialog.getByLabel('Note', { exact: true })
  await expect(note).toBeEditable()
  const writes: unknown[] = []
  page.on('request', (request) => {
    if (request.method() === 'PATCH') writes.push(request.postDataJSON())
  })
  await note.pressSequentially('123')
  await note.blur()
  await page.clock.fastForward(30000)
  await expect(dialog.locator('.work-feedback')).toHaveText('關閉時儲存')
  expect(await guarded(page)).toBe(true)
  await expect(finishEditing(page)).toBeDisabled()
  expect(await changes(page, revision_id, 'note')).toEqual([])
  expect(writes).toEqual([])
  await dialog.getByRole('button', { name: '關閉' }).click()
  await expect(dialog).toHaveCount(0)
  await saved(page)
  await expect(field(page, 'Note')).toHaveText('123')
  expect(writes).toEqual([{ body: '123', version: 0 }])
  expect(await changes(page, revision_id, 'note')).toEqual(['123'])
  expect(await guarded(page)).toBe(false)

  await field(page, 'Note').click()
  await expect(note).toHaveValue('123')
  await note.press('End')
  await note.press('4')
  await note.press('Backspace')
  await saved(page)
  expect(await guarded(page)).toBe(false)
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  expect(writes).toHaveLength(1)
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article')).toHaveCount(1)
  await expect(dialog.locator('article p')).toHaveText(['（空白）', '123'])
  await page.keyboard.press('Escape')

  await field(page, 'Note').click()
  await note.clear()
  await page.clock.fastForward(30000)
  await note.fill('12345')
  await page.mouse.click(1, 1)
  await expect(dialog).toHaveCount(0)
  expect(writes).toEqual([
    { body: '123', version: 0 },
    { body: '12345', version: 1 },
  ])
  expect(await changes(page, revision_id, 'note')).toEqual(['123', '12345'])
  await field(page, '修改紀錄').click()
  await expect(dialog.locator('article').first().locator('p')).toHaveText(['123', '12345'])
})

test('undo after a lost Note acknowledgement still checks the server version', async ({ page }) => {
  const { revision_id } = await project(page)
  await edit(page)
  await field(page, 'Note').click()
  const dialog = page.getByRole('dialog')
  const note = dialog.getByRole('textbox')
  await page.route(
    '**/changes/*/note',
    async (route) => {
      const response = await route.fetch()
      expect(response.ok()).toBeTruthy()
      await route.abort('connectionfailed')
    },
    { times: 1 },
  )
  await note.fill('已寫入')
  await page.keyboard.press('Escape')
  await expect(dialog.getByRole('alert')).toContainText('無法連線')
  await note.clear()
  await dialog.getByRole('button', { name: '重試' }).click()
  await expect(dialog.getByRole('alert')).toContainText('資料庫 已寫入')
  await dialog.getByText('採用資料庫版本').click()
  await page.keyboard.press('Escape')
  await expect(field(page, 'Note')).toHaveText('已寫入')
  expect(await changes(page, revision_id, 'note')).toEqual(['已寫入'])
})

test('closing a Note waits for one write and a draft warns before reload', async ({ page }) => {
  const { revision_id } = await project(page)
  await edit(page)
  await field(page, 'Note').click()
  const dialog = page.getByRole('dialog')
  const note = dialog.getByLabel('Note', { exact: true })
  const hold = Promise.withResolvers<void>()
  await page.route(
    '**/changes/*/note',
    async (route) => {
      await hold.promise
      await route.continue()
    },
    { times: 1 },
  )
  try {
    await note.pressSequentially('ABC')
    await note.fill('第一行\n第二行')
    const warning = page.waitForEvent('dialog', { timeout: 5000 })
    await page.evaluate(() => {
      setTimeout(() => location.reload(), 0)
    })
    const prompt = await warning
    expect(prompt.type()).toBe('beforeunload')
    await prompt.dismiss()
    await expect(note).toHaveValue('第一行\n第二行')
    await dialog.getByRole('button', { name: '返回工作表' }).click()
    await expect(dialog.getByRole('button', { name: '返回工作表' })).toBeDisabled()
    await expect(dialog.getByRole('button', { name: '關閉' })).toBeDisabled()
    await expect(note).not.toBeEditable()
    await expect(dialog.locator('.work-feedback')).toHaveText('儲存中')
    await page.keyboard.press('Escape')
    await expect(dialog).toBeVisible()
  } finally {
    hold.resolve()
  }
  await expect(dialog).toHaveCount(0)
  await saved(page)
  expect(await changes(page, revision_id, 'note')).toEqual(['第一行\n第二行'])
})

test('large revision keeps the edited rule across pagination, search and reload', async ({
  page,
}) => {
  const header = '## DRM1: A (MD5 : x)\n## DRM2: B (MD5 : y)\n[1-1]\n[1-2]\n'
  const lines = Array.from(
    { length: 3000 },
    (_, i) => '[New]\nDemo.' + String(i).padStart(4, '0') + '    Example ' + i + '\n',
  )
  await project(page, { report: Buffer.from(header + lines.join('')), visibleRows: 50 })
  const footer = page.locator('.rev-pages')
  await expect(footer).toContainText('1–50 / 3000')
  await page.getByLabel('下一頁').click()
  await expect(footer).toContainText('51–100 / 3000')
  await toolButton(page, 'Tool One').click()
  await expect(footer).toContainText('51–100 / 3000')
  await toolButton(page, 'Tool Two').click()
  await expect(footer).toContainText('1–50 / 3000')
  await toolButton(page, 'Tool One').click()
  await page.getByLabel('下一頁').click()
  await expect(footer).toContainText('51–100 / 3000')
  const row = page.locator('tbody tr').filter({ hasText: 'Demo.0050' })
  const name = row.getByLabel('Tool One 1st Owner', { exact: true })
  await edit(page)
  await name.pressSequentially('ABC')
  await saved(page)
  await expect(name).toBeFocused()
  await row.getByLabel('Tool One Review').check()
  await saved(page)
  await page.getByLabel('上一頁').click()
  await expect(footer).toContainText('1–50 / 3000')
  await expect(finishEditing(page)).toBeEnabled()
  await expect(page.getByLabel('Tool One 1st Owner', { exact: true }).first()).toHaveValue('')
  await page.reload()
  await page.getByLabel('搜尋 Rule').fill('Demo.0050')
  await expect(footer).toContainText('1–1 / 1')
  await expect(name).toHaveValue('ABC')
  await expect(row.getByLabel('Tool One Review')).toBeChecked()
  await toolButton(page, 'Tool Two').click()
  await expect(page.getByLabel('搜尋 Rule')).toHaveValue('Demo.0050')
  await expect(footer).toContainText('1–1 / 1')
  await expect(name).toHaveCount(0)
  await expect(row.getByLabel('Tool Two 1st Owner', { exact: true })).toHaveValue('')
  await expect(row.getByLabel('Tool Two Review')).not.toBeChecked()
  await row.getByRole('button', { name: 'Demo.0050' }).click()
  await expect(page.getByRole('dialog')).toContainText('Example 50')
  await page.keyboard.press('Escape')
  await row.getByLabel('修改紀錄').click()
  await expect(page.getByRole('dialog').locator('article')).toHaveCount(4)
})
