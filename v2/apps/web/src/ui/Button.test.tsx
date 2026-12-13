import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { Button } from './Button'

describe('Button', () => {
  it('renders its label', () => {
    const html = renderToStaticMarkup(<Button>保存</Button>)
    expect(html).toContain('保存')
  })

  it('is disabled while loading', () => {
    const html = renderToStaticMarkup(<Button loading>保存</Button>)
    expect(html).toContain('disabled')
    expect(html).toContain('aria-busy="true"')
  })
})
