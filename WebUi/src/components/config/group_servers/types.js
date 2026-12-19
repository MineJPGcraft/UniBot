/**
 * 群服配置接口中由多个组件共用的数据。
 * @typedef {{ id: string, name: string, online?: boolean, messages?: boolean, commands?: boolean }} TopologyNode
 * @typedef {{ group_id: string, server_id: string, routes: Record<string, string> }} TopologyLink
 * @typedef {{ field: string, changed: boolean, before?: boolean | string[], after?: boolean | string[] }} SettingChange
 * @typedef {{ kind: 'group' | 'server', key: string, node: TopologyNode, fields: SettingChange[] }} NodeChanges
 */

export {}
