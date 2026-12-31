import { expect, test, type Page } from '@playwright/test'
import { project } from './work-fixture'

const divider = (page: Page) => page.getByRole('separator', { name: '調整側欄寬度' })

async function startDrag(page: Page) {
  const bar = (await divider(page).boundingBox())!
  await page.mouse.move(bar.x + bar.width / 2, 300)
  await page.mouse.down()
}

test('collapsing a long revision list keeps the project visible and preserves the worksheet', async ({
  page,
}) => {
  await page.route('**/api/v1/projects/*/revisions', async (route) => {
    const response = await route.fetch()
    const data = await response.json()
    const [original] = data.revisions
    data.revisions.unshift(
      ...Array.from({ length: 50 }, (_, i) => ({
        ...original,
        id: String(10000 + i),
        to_label: 'Version ' + i,
      })),
    )
    data.current = data.revisions[0].id
    await route.fulfill({ response, json: data })
  })
  const { revision_id } = await project(page)
  const url = page.url()
  const nav = page.getByRole('navigation', { name: '專案列表' })
  const current = nav.locator('.project[aria-current]')
  const links = nav.locator('.rev-links button')
  await page.getByLabel('搜尋 Rule').fill('PAD')
  await expect(page.locator('tbody tr')).toHaveCount(1)
  await expect(links).toHaveCount(51)
  await links.nth(35).scrollIntoViewIfNeeded()
  await expect(current).toBeInViewport()
  await current.click()
  await expect(links).toHaveCount(0)
  await expect(current).toBeInViewport()
  await expect(current).toHaveAttribute('aria-expanded', 'false')
  await expect(current).toHaveAttribute('aria-current', 'page')
  await expect(page).toHaveURL(url)
  await expect(page.locator('#revision')).toHaveValue(revision_id)
  await expect(page.getByLabel('搜尋 Rule')).toHaveValue('PAD')

  await page.getByLabel('搜尋專案').fill('Workspace')
  await current.press('Enter')
  await expect(current).toHaveAttribute('aria-expanded', 'true')
  await expect(links.last()).toHaveAttribute('aria-current', 'page')
  await current.press('Space')
  await expect(links).toHaveCount(0)
  await page.getByLabel('搜尋專案').clear()
  await current.click()
  await expect(links).toHaveCount(51)
  await expect(page).toHaveURL(url)
  await expect(page.locator('tbody tr')).toHaveCount(1)
})

test('sidebar follows the pointer, collapses and restores the preferred width', async ({
  page,
}) => {
  await page.goto('./')
  const aside = page.locator('xpath=/html/body/div/div/aside')
  await expect(aside).toHaveCSS('width', '288px')
  await page.getByLabel('搜尋專案').fill('Project')
  await startDrag(page)
  await page.mouse.move(510, 450)
  await expect(aside).toHaveCSS('width', '510px')
  await page.mouse.move(900, 400)
  await expect(aside).toHaveCSS('width', '720px')
  await page.mouse.move(450, 250)
  await page.mouse.up()
  await expect(aside).toHaveCSS('width', '450px')
  await startDrag(page)
  await page.mouse.move(200, 300)
  await expect(aside).toHaveCSS('width', '200px')
  await page.mouse.move(190, 300)
  await expect(aside).toBeHidden()
  await page.mouse.move(250, 300)
  await expect(aside).toHaveCSS('width', '250px')
  await page.mouse.move(45, 300)
  await page.mouse.up()
  await expect(divider(page)).toBeHidden()
  await expect(page.locator('main')).toHaveCSS('width', '1440px')
  await page.getByLabel('展開側欄').click()
  await expect(aside).toHaveCSS('width', '450px')
  await expect(page.getByLabel('搜尋專案')).toHaveValue('Project')
  await page.reload()
  await expect(aside).toHaveCSS('width', '450px')
  await page.setViewportSize({ width: 800, height: 720 })
  await expect(aside).toHaveCSS('width', '400px')
  await page.setViewportSize({ width: 1440, height: 900 })
  await expect(aside).toHaveCSS('width', '450px')
})

test('sidebar supports keyboard resizing and stays within half a narrow viewport', async ({
  page,
}) => {
  await page.goto('./')
  const aside = page.locator('aside')
  const bar = divider(page)
  await bar.press('ArrowRight')
  await expect(aside).toHaveCSS('width', '304px')
  await bar.press('ArrowLeft')
  await expect(aside).toHaveCSS('width', '288px')
  await bar.press('End')
  await expect(aside).toHaveCSS('width', '720px')
  await bar.press('Home')
  await page.getByLabel('展開側欄').click()
  await expect(aside).toHaveCSS('width', '720px')
  await page.setViewportSize({ width: 375, height: 720 })
  await expect(aside).toBeHidden()
  await page.getByLabel('展開側欄').click()
  await expect(aside).toHaveCSS('width', '187px')
  await expect(page.locator('main')).toHaveCSS('width', '375px')
  await startDrag(page)
  await page.mouse.move(160, 300)
  await page.mouse.up()
  await expect(aside).toHaveCSS('width', '160px')
  expect(await aside.evaluate((e) => e.scrollWidth <= e.clientWidth)).toBeTruthy()
  await page.getByLabel('收合側欄').click()
  await page.getByLabel('展開側欄').click()
  await expect(aside).toHaveCSS('width', '160px')
})
