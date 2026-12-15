import { useState, useEffect } from 'react'
import { UserPlus, Search } from 'lucide-react'
import { api, type User, type Notify } from './model'
import { Modal, Confirm, Avatar } from './common'

export function Admin({ me, notify, refresh }: { me: User; notify: Notify; refresh: () => void }) {
  const [users, setUsers] = useState<User[]>()
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [change, setChange] = useState<{ title: string; user: User; patch: Partial<User> }>()
  function load() {
    api<User[]>('/admin/users')
      .then(setUsers)
      .catch((e) => setError(e.message))
  }
  useEffect(load, [me.name])
  async function save(data: object, id?: number) {
    setBusy(true)
    setError('')
    try {
      await api('/admin/users' + (id ? '/' + id : ''), id ? 'PATCH' : 'POST', data)
      setOpen(false)
      load()
      refresh()
      notify(id ? 'Изменения сохранены' : 'Пользователь создан')
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const visible = users?.filter((u) =>
    (u.name + ' ' + u.email).toLowerCase().includes(query.toLowerCase()),
  )
  return (
    <>
      <header className="headline">
        <h1>Пользователи</h1>
        <button
          className="primary"
          onClick={() => {
            setOpen(true)
            setError('')
          }}
        >
          <UserPlus />
          Добавить
        </button>
      </header>
      <div className="search">
        <Search />
        <input
          type="search"
          aria-label="Поиск пользователей"
          placeholder="Имя или email"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>
      {!open && error && <p role="alert">{error}</p>}
      <div className="table">
        <div className="tr labels">
          <span>Пользователь</span>
          <span>Роль</span>
          <span>Статус</span>
          <span>Действие</span>
        </div>
        {visible?.map((u) => (
          <div className="tr" key={u.id}>
            <div className="identity">
              <Avatar person={u} />
              <div>
                {u.name}
                {u.id === me.id ? ' (вы)' : ''}
                <small>{u.email}</small>
              </div>
            </div>
            <select
              aria-label={'Роль ' + u.name}
              value={u.role}
              disabled={me.id === u.id || busy}
              onChange={(e) =>
                setChange({
                  title: 'Изменить роль для ' + u.name + '?',
                  user: u,
                  patch: { role: e.target.value as User['role'] },
                })
              }
            >
              <option value="admin">Администратор</option>
              <option value="member">Участник</option>
            </select>
            <span className={'tag ' + (u.active ? 'green' : '')}>
              {u.active ? 'Активен' : 'Отключён'}
            </span>
            {me.id !== u.id ? (
              <button
                disabled={busy}
                onClick={() =>
                  setChange({
                    user: u,
                    title: (u.active ? 'Отключить ' : 'Активировать ') + u.name + '?',
                    patch: { active: !u.active },
                  })
                }
              >
                {u.active ? 'Отключить' : 'Активировать'}
              </button>
            ) : (
              <span className="muted">Ваш аккаунт</span>
            )}
          </div>
        ))}
        {!users && !error && <div className="skeleton" />}
        {visible?.length === 0 && <p className="empty">Никого не нашли</p>}
      </div>
      {change && (
        <Confirm
          title={change.title}
          close={() => setChange(undefined)}
          accept={() => save(change.patch, change.user.id)}
        />
      )}
      {open && (
        <Modal
          title="Новый пользователь"
          close={() => {
            setOpen(false)
            setError('')
          }}
        >
          <form
            onSubmit={(e) => {
              e.preventDefault()
              save(Object.fromEntries(new FormData(e.currentTarget)))
            }}
          >
            <label>
              Имя
              <input name="name" required maxLength={80} />
            </label>
            <label>
              Email
              <input type="email" name="email" autoComplete="username" required maxLength={254} />
            </label>
            <label>
              Пароль
              <input
                type="password"
                autoComplete="new-password"
                name="password"
                placeholder="Минимум 8 символов"
                required
                minLength={8}
                maxLength={128}
              />
            </label>
            <label>
              Роль
              <select name="role">
                <option value="member">Участник</option>
                <option value="admin">Администратор</option>
              </select>
            </label>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} className="primary">
              Создать пользователя
            </button>
          </form>
        </Modal>
      )}
    </>
  )
}
