import { expect, test, type Locator } from '@playwright/test'
import { edit, field, finishEditing, project, saved, toolButton, toolButtons } from './work-fixture'

async function expectActionsPinned(grid: Locator, overflow = false) {
  await expect(grid.locator('thead th:last-child span')).toHaveText(['Note', '紀錄'])
  await expect
    .poll(() =>
      grid.evaluate((el, scrollable) => {
        const right = el.getBoundingClientRect().left + el.clientLeft + el.clientWidth
        const actions = el.querySelectorAll('thead th:last-child, tbody td.rule-actions')
        const width = actions[0].getBoundingClientRect().width
        const overflows = el.scrollWidth > el.clientWidth
        return (
          width === 300 &&
          overflows === scrollable &&
          Array.from(actions).every((cell) => {
            const rect = cell.getBoundingClientRect()
            return rect.width === width && rect.right === right && rect.right <= window.innerWidth
          })
        )
      }, overflow),
    )
    .toBe(true)
}

async function expectToolLayout(grid: Locator, name: string) {
  await expect(grid.locator('.work-heading strong')).toHaveText([name])
  await expect(grid.getByRole('separator')).toHaveCount(0)
  await expect(grid.locator('tbody .work-cell')).toHaveCount(3)
  await expectActionsPinned(grid)
  await expect
    .poll(() =>
      grid.evaluate((el) => {
        const heading = el.querySelector('.work-heading')!
        const layout = heading.querySelector('.work-layout')!
        return [...el.querySelectorAll('tr')].every((row) => {
          const cell = row.cells[2]
          return (
            row.cells.length === 4 &&
            cell.getBoundingClientRect().width === heading.getBoundingClientRect().width &&
            cell.getBoundingClientRect().right === row.cells[3].getBoundingClientRect().left &&
            cell.querySelector('.work-layout')?.clientWidth === layout.clientWidth &&
            layout.clientWidth <= 600
          )
        })
      }),
    )
    .toBe(true)
}

test('a single tool fills the worksheet without a tool selector', async ({ page }, info) => {
  await project(page, { toolCount: 1 })
  const grid = page.locator('.rev-grid')
  await expect(toolButtons(page)).toHaveCount(0)
  await expect(page.getByLabel('篩選 EDA 工具')).toHaveCount(0)
  for (const width of [1024, 1280, 1920, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expectToolLayout(grid, 'Tool One')
  }
  await edit(page)
  await field(page, 'Tool One Review').check()
  await saved(page)
  await page.screenshot({ path: info.outputPath('single.png') })
})

test('buttons show only the selected tool, ignoring old multi-column widths', async ({
  page,
}, info) => {
  await page.addInitScript(() => {
    localStorage.setItem('DRM_Revision.work.width.1', '600')
  })
  await project(page, { toolCount: 3 })
  const grid = page.locator('.rev-grid')
  const names = ['Tool One', 'Tool Two', 'Tool Three']
  const buttons = toolButtons(page)
  await expect(buttons.getByRole('button')).toHaveText(names)
  await expect(page.getByLabel('篩選 EDA 工具')).toHaveCount(0)
  await expect(buttons.getByRole('button', { pressed: true })).toHaveText(['Tool One'])
  await expectToolLayout(grid, 'Tool One')
  for (const width of [1280, 1366, 1440, 1920]) {
    await page.setViewportSize({ width, height: 900 })
    for (const name of names) {
      await toolButton(page, name).click()
      await expect(buttons.getByRole('button', { pressed: true })).toHaveText([name])
      await expectToolLayout(grid, name)
      await expect(field(page, name + ' Review')).toBeInViewport({ ratio: 1 })
      for (const other of names.filter((n) => n !== name)) {
        await expect(grid.getByLabel(other + ' Review')).toHaveCount(0)
      }
    }
  }
  await edit(page)
  await field(page, 'Tool Three 1st Owner').fill('Reviewer')
  await saved(page)
  await page.screenshot({ path: info.outputPath('three-tools.png') })
  await page.reload()
  await expect(field(page, 'Tool One 1st Owner')).toHaveValue('')
  await toolButton(page, 'Tool Two').press('Enter')
  await expect(field(page, 'Tool Two 1st Owner')).toHaveValue('')
  await toolButton(page, 'Tool Three').press('Space')
  await expect(field(page, 'Tool Three 1st Owner')).toHaveValue('Reviewer')
})

test('the pinned Note stays aligned when resizing the sidebar and switching tools', async ({
  page,
}) => {
  await project(page)
  const grid = page.locator('.rev-grid')
  const sidebar = page.getByRole('separator', { name: '調整側欄寬度' })
  await sidebar.press('End')
  await expectActionsPinned(grid, true)
  await grid.evaluate((el) => (el.scrollLeft = el.scrollWidth))
  await expectActionsPinned(grid, true)
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two Review')).toBeVisible()
  await expectActionsPinned(grid, true)
  await sidebar.press('Home')
  await expectToolLayout(grid, 'Tool Two')
  await edit(page)
  await field(page, 'Tool Two Review').check()
  await saved(page)
  await toolButton(page, 'Tool One').click()
  await expect(field(page, 'Tool One Review')).not.toBeChecked()
})

test('mobile tool buttons wrap and keep rule filters when switching tools', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 850 })
  await project(page, { toolCount: 3 })
  await page.getByRole('button', { name: /^Modified/ }).click()
  await expect(page.locator('.rev-grid tbody tr')).toHaveCount(1)
  for (const name of ['Tool One', 'Tool Three', 'Tool Two']) {
    const button = toolButton(page, name)
    await expect(button).toBeInViewport({ ratio: 1 })
    await button.click()
    await expect(page.locator('.compact-heading strong')).toHaveText([name])
    await expect(field(page, name + ' 1st Owner')).toBeVisible()
    await edit(page)
    await expect(finishEditing(page)).toBeInViewport({ ratio: 1 })
    await expect(page.locator('.rev-grid .work-cell')).toHaveCount(1)
    await expect(page.getByRole('button', { name: /^Modified/ })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(
      await page.locator('.rev-report').evaluate((el) => el.scrollWidth <= el.clientWidth),
    ).toBe(true)
  }
})

test('returning before the other tool loads shows the latest saved work and shared note', async ({
  page,
}) => {
  await project(page)
  const owner = field(page, 'Tool One 1st Owner')
  await edit(page)
  await owner.fill('Latest')
  await saved(page)
  await field(page, 'Note').click()
  await page.getByRole('dialog').getByRole('textbox').fill('剛儲存的註記')
  await page.getByRole('button', { name: '返回工作表' }).click()
  await expect(field(page, 'Note')).toHaveText('剛儲存的註記')

  const started = Promise.withResolvers<void>()
  const hold = Promise.withResolvers<void>()
  await page.route(
    '**/changes?*',
    async (route) => {
      started.resolve()
      await hold.promise
      await route.continue()
    },
    { times: 1 },
  )
  try {
    await toolButton(page, 'Tool Two').click()
    await started.promise
    await toolButton(page, 'Tool One').click()
    await expect(owner).toHaveValue('Latest')
    await expect(field(page, 'Note')).toHaveText('剛儲存的註記')
  } finally {
    hold.resolve()
  }
  await toolButton(page, 'Tool Two').click()
  await expect(field(page, 'Tool Two 1st Owner')).toHaveValue('')
  await expect(field(page, 'Note')).toHaveText('剛儲存的註記')
})
