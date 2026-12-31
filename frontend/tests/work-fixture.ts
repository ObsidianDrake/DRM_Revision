import { readFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import { expect, type Page } from '@playwright/test'

export const field = (page: Page, name: string) =>
  page.locator('tbody tr').filter({ hasText: 'M3.L.0.T' }).getByLabel(name, { exact: true })

export const toolButtons = (page: Page) => page.getByRole('group', { name: 'EDA 工具' })
export const toolButton = (page: Page, name: string) =>
  toolButtons(page).getByRole('button', { name, exact: true })

export const edit = (page: Page) => page.getByRole('button', { name: '編輯', exact: true }).click()
export const finishEditing = (page: Page) => page.getByRole('button', { name: '結束編輯' })

type Layout = { toolCount?: number; allowSecond?: boolean; report?: Buffer; visibleRows?: number }

export async function project(page: Page, options: Layout = {}) {
  const { toolCount = 2, allowSecond = toolCount > 1, report, visibleRows = 3 } = options
  const { nodes, tools } = await (await page.request.get('./api/v1/nodes')).json()
  const selected = tools.slice(0, toolCount)
  expect(selected).toHaveLength(toolCount)
  const node = await page.request.post('./api/v1/nodes', {
    data: {
      code: 'Demo-' + randomUUID().slice(0, 6),
      order: nodes.length + 1,
      tools: Object.fromEntries(selected.map((tool: { id: string }) => [tool.id, allowSecond])),
    },
  })
  expect(node.ok(), await node.text()).toBeTruthy()
  const target = {
    node_id: (await node.json()).id,
    project_name: 'Workspace',
    deadlines: Object.fromEntries(selected.map((tool: { id: string }) => [tool.id, '2027-02-01'])),
  }
  const response = await page.request.post('./api/v1/imports', {
    params: { filename: 'Demo.CPreport', target: JSON.stringify(target) },
    data: report ?? readFileSync('../samples/DRM.Next.CPreport'),
  })
  expect(response.ok(), await response.text()).toBeTruthy()
  const result = await response.json()
  await page.goto('./#/projects/' + result.project_id + '/revisions/' + result.revision_id)
  await expect(page.locator('tbody tr')).toHaveCount(visibleRows)
  return { ...result, nodeId: target.node_id }
}

export async function saved(page: Page) {
  await expect(page.locator('.rev-pages .work-feedback')).toHaveText('已儲存')
}
