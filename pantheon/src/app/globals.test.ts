import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { afterEach, beforeEach, describe, expect, it } from 'vitest'

const css = readFileSync(resolve(process.cwd(), 'src/app/globals.css'), 'utf8')

describe('Pantheon theme styles', () => {
  let styleElement: HTMLStyleElement

  beforeEach(() => {
    styleElement = document.createElement('style')
    styleElement.textContent = css
    document.head.append(styleElement)
  })

  afterEach(() => {
    styleElement.remove()
    document.documentElement.removeAttribute('data-theme')
  })

  it('defines dark hall and story surfaces for embedded dark mode', () => {
    document.documentElement.setAttribute('data-theme', 'dark')

    const rootStyle = getComputedStyle(document.documentElement)

    expect(rootStyle.getPropertyValue('--fame-surface').trim()).toContain('rgba(10, 28, 53, 0.94)')
    expect(rootStyle.getPropertyValue('--same-surface').trim()).toContain('rgba(28, 21, 53, 0.94)')
    expect(rootStyle.getPropertyValue('--lame-surface').trim()).toContain('rgba(50, 18, 26, 0.94)')
    expect(rootStyle.getPropertyValue('--surface').trim()).toBe('rgba(11, 19, 34, 0.76)')
    expect(rootStyle.getPropertyValue('--muted-fg').trim()).toBe('#9fb4d3')
    expect(rootStyle.getPropertyValue('--detail-fg').trim()).toBe('#d4e2f8')
    expect(rootStyle.getPropertyValue('--chip-surface').trim()).toBe('rgba(17, 37, 63, 0.92)')
    expect(rootStyle.getPropertyValue('--chip-fg').trim()).toBe('#dbeafe')
  })
})
