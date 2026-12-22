import { expect, type Page } from '@playwright/test'
import { signInAtKeycloak } from './keycloak'

const jitsiHost = process.env.E2E_JITSI_HOST

// Signs in through openDesk's Jitsi OIDC Adapter (as Jitsi's own Log-in
// button does) and joins from the prejoin page, which creates the local
// tracks. The adapter reads the room from `state` JSON, not from the old
// Keycloak-adapter `path` query. p2p off: with two participants Jitsi would
// otherwise bypass the bridge.
export async function joinJitsiRoom(page: Page, room: string, username: string, password: string): Promise<void> {
  const state = encodeURIComponent(JSON.stringify({ room, 'config.p2p.enabled': false }))
  await page.goto(`https://${jitsiHost}/oidc/auth?state=${state}`)
  const form = page.locator('input[name="username"]')
  const join = page.getByRole('button', { name: /^join meeting$/i })
  // A Keycloak session from an earlier hop can skip the form and land on
  // prejoin, so this waits for either outcome.
  await expect.poll(async () => (await form.count()) > 0 || (await join.count()) > 0, { timeout: 60_000 }).toBe(true)
  if (await form.count()) await signInAtKeycloak(page, username, password)
  await join.waitFor({ timeout: 60_000 })
  await join.click()
  await page.waitForFunction(() => (window as any).APP?.conference?.isJoined?.())
}
