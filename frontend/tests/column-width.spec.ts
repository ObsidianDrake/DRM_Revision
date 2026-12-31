import { expect, test, type Locator } from '@playwright/test'
import { field, project, saved } from './work-fixture'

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

async function expectToolLayout(grid: Locator, count: number) {
  await expect(grid.locator('.work-heading')).toHaveCount(count)
  await expect(grid.locator('.work-divider')).toHaveCount(count - 1)
  await expect(grid.locator('tbody .work-cell')).toHaveCount(3 * count)
  await expectActionsPinned(grid)
  await expect(grid.locator('.work-heading').last().getByRole('separator')).toHaveCount(0)
  await expect
    .poll(() =>
      grid.evaluate((el, numberOfTools) => {
        const headers = [...el.querySelectorAll('.work-heading')]
        return [...el.querySelectorAll('tr')].every((row) => {
          if (
            row.cells.length !== numberOfTools + 3 ||
            getComputedStyle(row, '::after').content !== 'none'
          )
            return false
          return headers.every((heading, index) => {
            const cell = row.cells[index + 2]
            const bounds = cell.getBoundingClientRect()
            const layout = cell.querySelector('.work-layout')!
            return (
              bounds.width === heading.getBoundingClientRect().width &&
              bounds.right === row.cells[index + 3].getBoundingClientRect().left &&
              layout.clientWidth === heading.querySelector('.work-layout')!.clientWidth &&
              layout.clientWidth <= 600
            )
          })
        })
      }, count),
    )
    .toBe(true)
}

test('a single tool fills one cell between Type and actions at every desktop width', async ({
  page,
}, info) => {
  await project(page, { toolCount: 1 })
  const grid = page.locator('.rev-grid')
  for (const width of [1280, 1920, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expectToolLayout(grid, 1)
  }
  await page.screenshot({ path: info.outputPath('single.png') })
})

test('the divider between tools follows the pointer and remembers a bounded width', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1920, height: 900 })
  await project(page)
  const header = page.locator('.rev-grid thead th:nth-child(3)')
  const handle = header.getByRole('separator', { name: '調整 Tool One 欄寬' })
  const cell = page.locator('.work-cell').first()
  await expectToolLayout(page.locator('.rev-grid'), 2)
  const initialWidth = (await header.boundingBox())!.width
  const limit = Number(await handle.getAttribute('aria-valuemax'))
  await expect(page.locator('.rev-grid .work-divider')).toHaveCount(1)
  await expect(page.locator('.work-heading').last().getByRole('separator')).toHaveCount(0)
  const start = (await handle.boundingBox())!
  const x = start.x + start.width / 2
  const y = start.y + start.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 73, y + 80)
  await expect(header).toHaveCSS('width', initialWidth + 73 + 'px')
  await expect(cell).toHaveCSS('width', initialWidth + 73 + 'px')
  await expectActionsPinned(page.locator('.rev-grid'))
  expect((await handle.boundingBox())!.x).toBe(start.x + 73)
  await page.mouse.move(x - 200, y)
  await expect(header).toHaveCSS('width', '320px')
  await page.mouse.move(x + 300, y)
  await page.mouse.up()
  await expect(header).toHaveCSS('width', limit + 'px')
  await page.reload()
  await expect(cell).toHaveCSS('width', limit + 'px')
  await handle.dblclick()
  await expect(header).toHaveCSS('width', initialWidth + 'px')
  await page.reload()
  await expect(cell).toHaveCSS('width', initialWidth + 'px')
})

test('the fifth column and buttons stay fixed during drag, keyboard resizing and filtering', async ({
  page,
}) => {
  await project(page)
  const grid = page.locator('.rev-grid')
  const first = grid.getByRole('separator', { name: '調整 Tool One 欄寬' })
  const last = grid.locator('.work-heading').last()
  for (const width of [1280, 1366, 1440, 1600]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(first).toBeVisible()
    await expectToolLayout(grid, 2)
    await expect(field(page, 'Tool Two Review')).toBeInViewport({ ratio: 1 })
  }
  const heading = grid.locator('thead th:nth-child(5)')
  const button = grid.getByRole('button', { name: '修改紀錄' }).first()
  const initial = await first.getAttribute('aria-valuenow')
  const limit = await first.getAttribute('aria-valuemax')
  const startHeading = await heading.boundingBox()
  const startButton = await button.boundingBox()
  const bar = (await first.boundingBox())!
  const y = bar.y + bar.height / 2
  await page.mouse.move(bar.x + bar.width / 2, y)
  await page.mouse.down()
  await page.mouse.move(bar.x - 100, y)
  await expect(first).toHaveAttribute('aria-valuenow', '320')
  await expectActionsPinned(grid)
  expect(await heading.boundingBox()).toEqual(startHeading)
  expect(await button.boundingBox()).toEqual(startButton)
  await page.mouse.move(bar.x + 300, y)
  await expect(first).toHaveAttribute('aria-valuenow', limit!)
  await expectActionsPinned(grid)
  await page.mouse.up()
  await expect(first).toHaveAttribute('aria-valuemax', limit!)
  expect(await heading.boundingBox()).toEqual(startHeading)
  expect(await button.boundingBox()).toEqual(startButton)
  await expect(last.getByRole('separator')).toHaveCount(0)
  await expect(last).toHaveCSS('width', '320px')
  await expectActionsPinned(grid)
  await first.press('Home')
  await first.press('ArrowRight')
  await expect(first).toHaveAttribute('aria-valuenow', '328')
  await expect(first).toHaveAttribute('aria-valuemax', limit!)
  await first.press('End')
  await expectActionsPinned(grid)
  const filter = page.getByLabel('篩選 EDA 工具')
  for (const label of ['Tool One', 'Tool Two']) {
    await filter.selectOption({ label })
    await expect(grid.locator('.work-heading strong')).toHaveText([label])
    await expectToolLayout(grid, 1)
  }
  await filter.selectOption('')
  await expect(grid.getByRole('separator')).toHaveCount(1)
  await expect(grid.locator('.work-heading').first()).toHaveCSS('width', limit + 'px')
  await expect(last).toHaveCSS('width', '320px')
  await expectActionsPinned(grid)
  await first.press('Enter')
  await expect(first).toHaveAttribute('aria-valuenow', initial!)
})

test('compact tools stay usable next to a fixed Note when the grid runs out of room', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 })
  await project(page)
  const grid = page.locator('.rev-grid')
  const divider = grid.getByRole('separator')
  await divider.press('Home')
  await expect(divider).toHaveAttribute('aria-valuenow', '252')
  await expectToolLayout(grid, 2)
  await divider.press('End')
  await expect(grid.locator('.work-heading').last()).toHaveCSS('width', '252px')
  await field(page, 'Tool Two Review').check()
  await saved(page)
  await divider.press('Enter')
  await page.setViewportSize({ width: 1024, height: 900 })
  await expectActionsPinned(grid, true)
  await field(page, 'Tool One Review').check()
  await grid.evaluate((el) => (el.scrollLeft = el.scrollWidth))
  await expectActionsPinned(grid, true)
  await field(page, 'Tool Two Review').uncheck()
  await saved(page)
})

test('saved widths refit after reload, sidebar and desktop window resizing', async ({ page }) => {
  await page.setViewportSize({ width: 2560, height: 900 })
  await project(page)
  const grid = page.locator('.rev-grid')
  const handle = grid.getByRole('separator')
  await handle.press('End')
  await expect(handle).toHaveAttribute('aria-valuenow', '600')
  await page.setViewportSize({ width: 1440, height: 900 })
  await expectActionsPinned(grid)
  await page.reload()
  await expect(grid.locator('.rule-actions')).toHaveCount(3)
  await expectActionsPinned(grid)
  const sidebar = page.getByRole('separator', { name: '調整側欄寬度' })
  await sidebar.press('ArrowRight')
  await expectActionsPinned(grid)
  await sidebar.press('End')
  await expect(handle).toBeVisible()
  await expectActionsPinned(grid, true)
  await sidebar.press('Home')
  await page.setViewportSize({ width: 2560, height: 900 })
  await expect(handle).toHaveAttribute('aria-valuenow', '600')
  await expectActionsPinned(grid)
})

test('resizing still works when the browser blocks local preferences', async ({ page }) => {
  await page.setViewportSize({ width: 1600, height: 900 })
  await page.addInitScript(() => {
    Object.defineProperty(window, 'localStorage', {
      get() {
        throw new DOMException('Storage blocked', 'SecurityError')
      },
    })
  })
  await project(page)
  const handle = page.getByRole('separator', { name: '調整 Tool One 欄寬' })
  const initial = await handle.getAttribute('aria-valuenow')
  await handle.press('ArrowLeft')
  await expect(page.locator('.work-cell').first()).toHaveCSS('width', Number(initial) - 8 + 'px')
  await handle.press('Home')
  await handle.press('ArrowLeft')
  await expect(handle).toHaveAttribute('aria-valuenow', '320')
  await page.reload()
  await expect(handle).toHaveAttribute('aria-valuenow', initial!)
})

test('three tools share the same grid, with two independent dividers and a fixed outer edge', async ({
  page,
}, info) => {
  await page.setViewportSize({ width: 1920, height: 900 })
  await project(page, { toolCount: 3 })
  const grid = page.locator('.rev-grid')
  const headings = grid.locator('.work-heading')
  const handles = grid.getByRole('separator')
  const widths = () =>
    headings.evaluateAll((cells) => cells.map((cell) => cell.getBoundingClientRect().width))
  await expectToolLayout(grid, 3)
  await expect(headings.locator('strong')).toHaveText(['Tool One', 'Tool Two', 'Tool Three'])
  const initial = await widths()
  expect(Math.max(...initial) - Math.min(...initial)).toBeLessThanOrEqual(1)
  await page.screenshot({ path: info.outputPath('three-tools.png') })
  for (const index of [0, 1]) {
    const handle = handles.nth(index)
    const start = (await handle.boundingBox())!
    const room = Number(await handle.getAttribute('aria-valuemax')) - (await widths())[index]
    expect(room).toBeGreaterThan(0)
    await page.mouse.move(start.x + 6, start.y + 10)
    await page.mouse.down()
    await page.mouse.move(start.x + 22, start.y + 10)
    await expect
      .poll(async () => (await handle.boundingBox())!.x)
      .toBe(start.x + Math.min(16, room))
    await page.mouse.up()
    await expectToolLayout(grid, 3)
  }
  const edited = await widths()
  expect(edited[0]).toBe(initial[0] + 16)
  expect(edited[1]).toBeGreaterThan(initial[1])
  await page.reload()
  await expectToolLayout(grid, 3)
  expect(await widths()).toEqual(edited)
  const filter = page.getByLabel('篩選 EDA 工具')
  await filter.selectOption({ label: 'Tool Three' })
  await expectToolLayout(grid, 1)
  await filter.selectOption('')
  await expectToolLayout(grid, 3)
  expect(await widths()).toEqual(edited)

  await page.setViewportSize({ width: 1440, height: 900 })
  await expectActionsPinned(grid, true)
  await grid.evaluate((el) => {
    el.scrollLeft = el.scrollWidth
  })
  await expectActionsPinned(grid, true)
  await field(page, 'Tool Three 1st Owner').fill('Reviewer')
  await saved(page)
  await page.reload()
  await expect(field(page, 'Tool Three 1st Owner')).toHaveValue('Reviewer')
  await expect(field(page, 'Tool One 1st Owner')).toHaveValue('')
  await expect(field(page, 'Tool Two 1st Owner')).toHaveValue('')
  await expectActionsPinned(grid, true)
})
