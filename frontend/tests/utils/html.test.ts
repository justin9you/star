import { describe, it, expect } from 'vitest'
import { escapeHtml } from '../../src/utils/html'

describe('escapeHtml', () => {
  it('转义 HTML 特殊字符', () => {
    expect(escapeHtml(`<b a="1" b='2'>x & y</b>`))
      .toBe('&lt;b a=&quot;1&quot; b=&#39;2&#39;&gt;x &amp; y&lt;/b&gt;')
  })

  it.each([
    [null, ''],
    [undefined, ''],
    [0, '0'],
    [12.5, '12.5'],
    ['普通文本', '普通文本'],
  ])('%s → %s', (input, expected) => {
    expect(escapeHtml(input)).toBe(expected)
  })
})
