import { useState, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Archive,
  Users,
  Settings2,
  PanelLeft,
  LogOut,
  ChevronRight,
  LayoutGrid,
  SquareCheckBig,
  Eye,
  EyeOff,
  ArrowRight,
  Menu,
  X,
  PanelsTopLeft,
} from 'lucide-react'
import { api, roleName, type User, type Person } from './model'
import { Logo, Modal, Avatar } from './common'
import { Board } from './Board'
import { Admin } from './Admin'
import './styles.css'

function Login({ enter }: { enter: (u: User) => void }) {
  const [email, setEmail] = useState(''),
    [password, setPassword] = useState('')
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [show, setShow] = useState(false)
  function demo(admin: boolean) {
    setEmail(admin ? 'admin@example.com' : 'member@example.com')
    setPassword(admin ? 'Admin123!' : 'Member123!')
    setError('')
  }
  return (
    <main className="login">
      <div className="landscape">
        <Logo />
        <div>
          <h1>
            Задачи команды
            <br />в одном месте
          </h1>
          <p>
            Планируйте работу, обсуждайте детали
            <br />и следите за прогрессом на доске.
          </p>
        </div>
      </div>
      <div className="login-body">
        <Logo />
        <form
          onSubmit={async (e) => {
            e.preventDefault()
            setBusy(true)
            setError('')
            try {
              enter(await api<User>('/auth/login', 'POST', { email, password }))
            } catch (e) {
              setError((e as Error).message)
            } finally {
              setBusy(false)
            }
          }}
        >
          <div>
            <h1>Вход в аккаунт</h1>
            <p>Введите данные для входа в Dreams</p>
          </div>
          <label>
            Email
            <input
              type="email"
              placeholder="name@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="username"
            />
          </label>
          <label>
            Пароль
            <span className="password">
              <input
                type={show ? 'text' : 'password'}
                placeholder="Введите пароль"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
              />
              <button
                type="button"
                className="icon"
                aria-label={show ? 'Скрыть пароль' : 'Показать пароль'}
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </span>
          </label>
          {error && <div role="alert">{error}</div>}
          <button disabled={busy} className="primary">
            {busy ? 'Входим…' : 'Войти'}
            <ArrowRight />
          </button>
          <div className="demo">Заполнить демоданные</div>
          <div className="fields">
            <button type="button" onClick={() => demo(true)}>
              Администратор
            </button>
            <button type="button" onClick={() => demo(false)}>
              Участник
            </button>
          </div>
        </form>
      </div>
    </main>
  )
}
const pages = {
  'Все задачи': LayoutGrid,
  'Мои задачи': SquareCheckBig,
  Архив: Archive,
  Пользователи: Users,
}
type Page = keyof typeof pages
function Workspace({ me, change }: { me: User; change: (u: User | null) => void }) {
  const [page, setPage] = useState<Page>('Все задачи')
  const [people, setPeople] = useState<Person[]>([])
  const [toast, setToast] = useState('')
  const [profile, setProfile] = useState(false),
    [error, setError] = useState('')
  const [menu, setMenu] = useState(false),
    [collapsed, setCollapsed] = useState(false)
  function refresh() {
    api<Person[]>('/users')
      .then(setPeople)
      .catch((e) => setToast(e.message))
  }
  useEffect(refresh, [])
  useEffect(() => {
    const timer = setTimeout(() => setToast(''), 3500)
    return () => clearTimeout(timer)
  }, [toast])
  const active = people.filter((p) => p.active)
  const sidebar = (
    <>
      <div className="brand">
        <Logo />
        <button className="icon mobile" aria-label="Закрыть меню" onClick={() => setMenu(false)}>
          <X />
        </button>
      </div>
      <nav>
        <small>Рабочее пространство</small>
        {(Object.keys(pages) as Page[]).map((name) => {
          if (me.role !== 'admin' && (name === 'Архив' || name === 'Пользователи')) return null
          const Icon = pages[name]
          return (
            <button
              key={name}
              aria-current={page === name ? 'page' : undefined}
              onClick={() => {
                setPage(name)
                setMenu(false)
              }}
            >
              <Icon />
              {name}
            </button>
          )
        })}
      </nav>
      <div className="bottom">
        <button
          className="plain"
          onClick={() => {
            setError('')
            setMenu(false)
            setProfile(true)
          }}
        >
          <Settings2 />
          Настройки профиля
        </button>
        <div className="identity">
          <Avatar person={me} />
          <div>
            {me.name}
            <small>{roleName(me)}</small>
          </div>
          <button
            className="icon"
            aria-label="Выйти"
            title="Выйти"
            onClick={() =>
              api('/auth/logout', 'POST')
                .then(() => change(null))
                .catch((e) => setToast(e.message))
            }
          >
            <LogOut />
          </button>
        </div>
      </div>
    </>
  )
  return (
    <div className={'shell' + (collapsed ? ' collapsed' : '')}>
      <aside>{sidebar}</aside>
      {menu && (
        <Modal title="Меню" close={() => setMenu(false)}>
          <div className="navigation">{sidebar}</div>
        </Modal>
      )}
      <main className="workspace">
        <div className="top">
          <button
            className="icon desktop"
            aria-label="Переключить боковую панель"
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeft />
          </button>
          <button className="icon mobile" aria-label="Открыть меню" onClick={() => setMenu(true)}>
            <Menu />
          </button>
          <span className="crumb">
            <PanelsTopLeft />
            Команда Dreams
          </span>
          <ChevronRight size={14} />
          <b>{page}</b>
          <div className="team">
            {active.slice(0, 4).map((p) => (
              <Avatar key={p.id} person={p} />
            ))}
            {active.length > 4 && <span className="avatar">+{active.length - 4}</span>}
          </div>
        </div>
        <div className="content">
          {page === 'Пользователи' ? (
            <Admin me={me} notify={setToast} refresh={refresh} />
          ) : (
            <Board key={page} page={page} me={me} people={people} notify={setToast} />
          )}
        </div>
      </main>
      {profile && (
        <Modal title="Настройки профиля" close={() => setProfile(false)}>
          <form
            onSubmit={async (e) => {
              e.preventDefault()
              try {
                change(
                  await api<User>(
                    '/auth/me',
                    'PATCH',
                    Object.fromEntries(new FormData(e.currentTarget)),
                  ),
                )
                refresh()
                setProfile(false)
                setToast('Профиль обновлён')
              } catch (e) {
                setError((e as Error).message)
              }
            }}
          >
            <div className="identity">
              <Avatar person={me} />
              <div>
                {me.email}
                <small>{roleName(me)}</small>
              </div>
            </div>
            <label>
              Имя
              <input name="name" required maxLength={80} defaultValue={me.name} />
            </label>
            {error && <p role="alert">{error}</p>}
            <button className="primary">Сохранить</button>
          </form>
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  )
}
function App() {
  const [me, setMe] = useState<User | null>()
  useEffect(() => {
    const reset = () => setMe(null)
    window.addEventListener('signedout', reset)
    api<User>('/auth/me').then(setMe).catch(reset)
    return () => window.removeEventListener('signedout', reset)
  }, [])
  if (me === undefined) return <div className="skeleton" />
  return me ? <Workspace me={me} change={setMe} /> : <Login enter={setMe} />
}
createRoot(document.getElementById('root')!).render(<App />)
