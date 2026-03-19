import { describe, expect, it } from 'vitest'

import { parseInlineMarkdown } from './AnalysisRichText'

describe('AnalysisRichText', () => {
  it('treats unmatched markdown delimiters as literal text', () => {
    expect(parseInlineMarkdown('prefix **broken')).toEqual(['prefix ', '**', 'broken'])
    expect(parseInlineMarkdown('prefix `broken')).toEqual(['prefix ', '`', 'broken'])
  })
})
