export const stages = {
  todo: 'К выполнению',
  progress: 'В работе',
  review: 'На проверке',
  done: 'Готово',
}
export type Stage = keyof typeof stages
export const keys = Object.keys(stages) as Stage[]
export const categories = ['Дизайн', 'Разработка', 'Маркетинг', 'Аналитика', 'Контент']
export type Person = { id: number; name: string; active: boolean }
export type User = Person & { email: string; role: 'admin' | 'member' }
export type Task = {
  id: number
  title: string
  description: string
  status: Stage
  category: string
  assignee_id: number | null
  due_date: string | null
  author_id: number
  created_at: string
  updated_at: string
  archived: boolean
  comment_count: number
}
export type Note = { id: number; text: string; author_id: number; created_at: string }
export type Notify = (message: string) => void
export const roleName = (user: User) => (user.role === 'admin' ? 'Администратор' : 'Участник')
export const canEdit = (user: User, t: Task) =>
  !t.archived && (user.role === 'admin' || [t.author_id, t.assignee_id].includes(user.id))
export const stamp = (value: string) =>
  new Date(value).toLocaleString('ru', { dateStyle: 'medium', timeStyle: 'short' })
export function overdue(t: Task) {
  return !!t.due_date && t.status !== 'done' && new Date(t.due_date + 'T23:59:59.999') < new Date()
}
export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch('/api' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: JSON.stringify(body),
    })
  } catch {
    throw Error('Нет связи с сервером. Повторите попытку.')
  }
  if (res.status === 204) return undefined as T
  const data = await res.json()
  if (!res.ok) {
    if (res.status === 401 && path != '/auth/login') window.dispatchEvent(new Event('signedout'))
    throw Error(typeof data.detail === 'string' ? data.detail : 'Проверьте заполнение полей')
  }
  return data
}
