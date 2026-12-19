import { describe, expect, it } from 'vitest'
import { move_sidebar_item } from '@/utils/sidebar'

describe('move_sidebar_item 拖拽排序', () => {
  it('向下拖动后落在目标项的位置', () => {
    expect(move_sidebar_item(['a', 'b', 'c', 'd'], 'a', 'c')).toEqual(['b', 'c', 'a', 'd'])
  })

  it('向上拖动后落在目标项的位置', () => {
    expect(move_sidebar_item(['a', 'b', 'c', 'd'], 'd', 'b')).toEqual(['a', 'd', 'b', 'c'])
  })

  it('位置未变化或 id 不存在时返回原数组引用', () => {
    const order = ['a', 'b']
    expect(move_sidebar_item(order, 'a', 'a')).toBe(order)
    expect(move_sidebar_item(order, 'missing', 'b')).toBe(order)
  })
})
