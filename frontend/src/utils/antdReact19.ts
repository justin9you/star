/**
 * antd 5 默认按 React 18 的方式渲染 message.xxx、Modal.confirm 等直接调用的组件，
 * 在 React 19 下会静默失效：不显示，也不报错。这里按 antd 官方说明换成 createRoot。
 * 升级到 antd 6 后可删除。https://u.ant.design/v5-for-19
 */
import { unstableSetRender } from 'antd'
import { createRoot, type Root } from 'react-dom/client'

const roots = new WeakMap<Element | DocumentFragment, Root>()

unstableSetRender((node, container) => {
  const root = roots.get(container) ?? createRoot(container)
  roots.set(container, root)
  root.render(node)
  return async () => {
    // 等当前渲染结束再卸载，否则 React 会警告
    await new Promise(resolve => setTimeout(resolve, 0))
    root.unmount()
    roots.delete(container)
  }
})
