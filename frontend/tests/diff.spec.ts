import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

async function openModified(page: Page, before: string, after: string, extra: string[] = []) {
  const source = [
    '## DRM1: /a.zip (MD5 : xxx)',
    '## DRM2: /b.zip (MD5 : xxx)',
    '| [1-1] Removed rules of DRM_2 |',
    '| [1-2] Rule changed in DRM_2 |',
    '[Modified]',
    'Old: METAL.1.T    ' + before,
    'New: METAL.1.T    ' + after,
    ...extra,
  ].join('\n')
  const { nodes } = await (await page.request.get('./api/v1/nodes')).json()
  const node = nodes.find((n: { name: string }) => n.name === 'Delta')
  const target = {
    node_id: node.id,
    project_name: 'Diff-' + randomUUID(),
    deadlines: { [node.tools[0].id]: '2026-12-28' },
  }
  const params = { filename: 'Diff.CPreport', target: JSON.stringify(target) }
  const data = Buffer.from(source)
  const response = await page.request.post('./api/v1/imports', { params, data })
  expect(response.ok()).toBeTruthy()
  await page.goto('./#/projects/' + (await response.json()).project_id)
  await page.getByRole('button', { name: 'METAL.1.T' }).click()
  return page.getByRole('dialog')
}

test('only a click starting and ending on the backdrop closes the rule dialog', async ({
  page,
}) => {
  const dialog = await openModified(page, 'Minimum metal width 0.2', 'Minimum metal width 0.3')
  const code = dialog.locator('code').first()
  await code.click()
  await expect(dialog).toBeVisible()
  const bounds = (await code.boundingBox())!
  await page.mouse.move(bounds.x + 3, bounds.y + 6)
  await page.mouse.down()
  await page.mouse.move(2, 2, { steps: 8 })
  await page.mouse.up()
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: '放大視窗' }).click()
  await page.mouse.click(2, 2)
  await expect(dialog).toHaveCount(0)
  const rule = page.getByRole('button', { name: 'METAL.1.T' })
  await expect(rule).toBeVisible()
  await rule.click()
  await dialog.getByRole('button', { name: '關閉' }).click()
  await expect(dialog).toHaveCount(0)
})

test('long original descriptions wrap, fold and switch layouts without losing content', async ({
  page,
}) => {
  const prefix = '金屬邊界 [INTERACT VIA]   '.repeat(380)
  const suffix = ' ' + 'EDGE_'.repeat(1100) + ' <b>literal</b>'
  const before = prefix + '>= 10.25' + suffix
  const after = prefix + '<= 0.15' + suffix
  const dialog = await openModified(page, before, after)
  const viewport = dialog.getByRole('region', { name: '規則描述差異' })
  const code = dialog.locator('code')
  await expect(code).toHaveCount(2)
  expect(await code.allTextContents()).toEqual([before, after])
  await expect(dialog.locator('mark')).toHaveText(['>=', '10.25', '<=', '0.15'])
  await expect(dialog.locator('code b')).toHaveCount(0)
  const old = dialog.locator('.diff-side.old')
  const next = dialog.locator('.diff-side.new')
  expect((await old.boundingBox())!.y).toBe((await next.boundingBox())!.y)
  expect(
    await viewport.evaluate(
      (v) => v.scrollWidth === v.clientWidth && v.scrollHeight > v.clientHeight,
    ),
  ).toBeTruthy()
  await viewport.evaluate((v) => (v.scrollTop = 500))
  await expect(dialog.locator('.diff-caption').first()).toBeInViewport()
  await dialog.getByRole('button', { name: '收合相同內容' }).click()
  await expect(dialog.locator('.ellipsis')).toHaveCount(4)
  await expect(dialog.locator('mark')).toHaveText(['>=', '10.25', '<=', '0.15'])
  await dialog.getByRole('button', { name: 'Inline' }).click()
  expect((await old.boundingBox())!.y).toBeLessThan((await next.boundingBox())!.y)
  await dialog.getByRole('button', { name: '放大視窗' }).click()
  await dialog.getByRole('button', { name: '展開全文' }).click()
  expect(await code.allTextContents()).toEqual([before, after])
  await dialog.getByRole('button', { name: '還原視窗' }).click()
  await page.keyboard.press('Escape')
  await expect(dialog).toHaveCount(0)
  await page.reload()
  await page.getByRole('button', { name: 'METAL.1.T' }).click()
  await expect(dialog.getByRole('button', { name: 'Inline' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await dialog.getByRole('button', { name: 'Split' }).click()
  await expect(dialog.getByRole('button', { name: 'Split' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
})

test('mobile uses only original Old and New even with contradictory Auto Compared markers', async ({
  page,
}) => {
  await page.setViewportSize({ width: 375, height: 720 })
  const shared = 'WIRE'.repeat(100)
  const before = 'Edge [INTERACT M1]    >=    8 ' + shared
  const after = 'Edge [INTERACT M1]    >=    9 ' + shared
  const dialog = await openModified(page, before, after, [
    '[Auto Compared]',
    'Old: METAL.1.T    `Edges` [ INTERACT M1 ] >= 80',
    'New: METAL.1.T    `Edges` [ INTERACT M1 ] >= 90',
  ])
  await expect(dialog.getByRole('button', { name: 'Inline' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  for (const mode of ['Inline', 'Split']) {
    await dialog.getByRole('button', { name: mode }).click()
    await expect(dialog.locator('mark')).toHaveText(['8', '9'])
    expect(await dialog.locator('code').allTextContents()).toEqual([before, after])
    await expect(dialog.locator('.diff-caption span')).toHaveText(['第 6 行', '第 7 行'])
    expect(
      await dialog.evaluate((d) =>
        [d, ...d.querySelectorAll('header,.diff-viewport,code')].every(
          (el) => el.scrollWidth <= el.clientWidth,
        ),
      ),
    ).toBeTruthy()
  }
})
