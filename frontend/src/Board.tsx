import { useEffect, useState } from 'react'
import {
  CalendarDays,
  MessageSquare,
  Plus,
  Search,
  SlidersHorizontal,
  Columns3,
  List,
  Check,
  CircleDashed,
  CircleDot,
  Clock3,
  CircleCheck,
  Inbox,
} from 'lucide-react'
import {
  api,
  canEdit,
  keys,
  stages,
  categories,
  overdue,
  type Stage,
  type Task,
  type User,
  type Person,
  type Notify,
} from './model'
import { Avatar, Modal } from './common'
import { TaskPanel } from './TaskPanel'

const icons = { todo: CircleDashed, progress: CircleDot, review: Clock3, done: CircleCheck }
type BoardProps = {
  me: User
  people: Person[]
  page: 'Все задачи' | 'Мои задачи' | 'Архив'
  notify: Notify
}
export function Board({ me, people, page, notify }: BoardProps) {
  const archive = page === 'Архив',
    mine = page === 'Мои задачи'
  const [tasks, setTasks] = useState<Task[]>()
  const [reload, setReload] = useState(0)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [assignee, setAssignee] = useState('')
  const [late, setLate] = useState(false)
  const [filter, setFilter] = useState(false)
  const [list, setList] = useState(archive)
  const [mobile, setMobile] = useState<Stage>('todo')
  const [panel, setPanel] = useState<{ task?: Task; stage: Stage }>()
  const [drag, setDrag] = useState<Task>()
  const [target, setTarget] = useState<Stage>()
  const refresh = () => setReload((n) => n + 1)
  useEffect(() => {
    let current = true
    setError('')
    api<Task[]>('/tasks?archived=' + archive)
      .then((items) => {
        if (current) setTasks(items)
      })
      .catch((e) => {
        if (current) setError(e.message)
      })
    return () => {
      current = false
    }
  }, [reload, archive])
  const visible = (tasks || []).filter(
    (t) =>
      (!mine || t.assignee_id === me.id) &&
      t.title.toLowerCase().includes(query.trim().toLowerCase()) &&
      (!assignee || Number(assignee) === (t.assignee_id || 0)) &&
      (!late || overdue(t)),
  )
  const group = (s: Stage) => visible.filter((t) => t.status === s)
  function endDrag() {
    setDrag(undefined)
    setTarget(undefined)
  }
  async function move(status: Stage) {
    endDrag()
    if (!drag || drag.status === status) return
    try {
      const changed = await api<Task>('/tasks/' + drag.id, 'PATCH', { status })
      setTasks((items) => items?.map((t) => (t.id === changed.id ? changed : t)))
      notify('Перемещено в «' + stages[status] + '»')
    } catch (e) {
      notify((e as Error).message)
      refresh()
    }
  }
  function card(t: Task) {
    const who = people.find((p) => p.id === t.assignee_id)
    const Icon = icons[t.status]
    const date = t.due_date
      ? new Date(t.due_date + 'T12:00')
          .toLocaleDateString('ru', { day: 'numeric', month: 'short' })
          .replace('.', '')
      : 'Без срока'
    return (
      <button
        key={t.id}
        className={'card ' + (drag?.id === t.id ? 'moving' : '')}
        draggable={canEdit(me, t) && !list}
        onDragStart={(e) => {
          e.dataTransfer.effectAllowed = 'move'
          e.dataTransfer.setData('text/plain', String(t.id))
          setDrag(t)
        }}
        onDragEnd={endDrag}
        onClick={() => setPanel({ task: t, stage: t.status })}
      >
        <span className="cardtop">
          <span className={'tag cat' + categories.indexOf(t.category)}>
            {t.category || 'Задача'}
          </span>
          <span className={'code ' + t.status} title={stages[t.status]}>
            <Icon size={14} aria-label={stages[t.status]} />
            {list ? stages[t.status] : 'DR-' + t.id}
          </span>
        </span>
        <strong>{t.title}</strong>
        <span className="cardfoot">
          <Avatar person={who} />
          <span className={overdue(t) ? 'due late' : 'due'} title={t.due_date || ''}>
            <CalendarDays />
            {date}
          </span>
          <span className="comments">
            <MessageSquare />
            {t.comment_count}
          </span>
        </span>
      </button>
    )
  }
  return (
    <>
      <header className="headline">
        <h1>
          {page} {tasks && <span className="count">{visible.length}</span>}
        </h1>
        {!archive && (
          <button className="primary" onClick={() => setPanel({ stage: mobile })}>
            <Plus />
            Новая задача
          </button>
        )}
      </header>
      <div className="toolbar">
        <div className="switch">
          {(['Доска', 'Список'] as const).map((text, i) => (
            <button key={text} aria-pressed={list === !!i} onClick={() => setList(!!i)}>
              {i ? <List /> : <Columns3 />}
              {text}
            </button>
          ))}
        </div>
        <div className="search">
          <Search />
          <input
            aria-label="Поиск задач"
            placeholder="Поиск задач"
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <button className={assignee || late ? 'selected' : ''} onClick={() => setFilter(true)}>
          <SlidersHorizontal />
          Фильтры{(!!assignee || late) && <Check />}
        </button>
      </div>
      {filter && (
        <Modal title="Фильтры" close={() => setFilter(false)}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              const f = new FormData(e.currentTarget)
              setAssignee(String(f.get('who') || ''))
              setLate(f.has('late'))
              setFilter(false)
            }}
          >
            {!mine && (
              <label>
                Исполнитель
                <select name="who" defaultValue={assignee}>
                  <option value="">Все исполнители</option>
                  <option value="0">Не назначен</option>
                  {people.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label className="check">
              <input type="checkbox" name="late" defaultChecked={late} />
              Только просроченные
            </label>
            <footer>
              <button
                type="button"
                onClick={() => {
                  setAssignee('')
                  setLate(false)
                  setFilter(false)
                }}
              >
                Сбросить
              </button>
              <button className="primary">Применить</button>
            </footer>
          </form>
        </Modal>
      )}
      {error ? (
        <p role="alert">
          {error} <button onClick={refresh}>Повторить</button>
        </p>
      ) : !tasks ? (
        <div className="board" aria-label="Загрузка">
          {keys.map((k) => (
            <div key={k} className="skeleton" />
          ))}
        </div>
      ) : !visible.length && (archive || late || assignee || query) ? (
        <div className="empty large">
          <Inbox />
          {archive && !query && !assignee && !late ? 'Архив пуст' : 'По этим условиям задач нет'}
        </div>
      ) : list ? (
        <div className="list">
          {visible.length ? visible.map(card) : <p className="empty">Нет задач</p>}
        </div>
      ) : (
        <>
          <select
            className="mobile-stage"
            aria-label="Колонка"
            value={mobile}
            onChange={(e) => setMobile(e.target.value as Stage)}
          >
            {keys.map((k) => (
              <option key={k} value={k}>
                {stages[k]} · {group(k).length}
              </option>
            ))}
          </select>
          <div className="board">
            {keys.map((k) => {
              const items = group(k),
                Icon = icons[k]
              return (
                <section
                  key={k}
                  className={
                    'lane ' + k + (mobile === k ? ' current' : '') + (target === k ? ' target' : '')
                  }
                  onDragOver={(e) => {
                    if (drag && drag.status !== k) {
                      e.preventDefault()
                      e.dataTransfer.dropEffect = 'move'
                      setTarget(k)
                    }
                  }}
                  onDragLeave={(e) => {
                    if (!e.currentTarget.contains(e.relatedTarget as Node | null))
                      setTarget(undefined)
                  }}
                  onDrop={(e) => {
                    e.preventDefault()
                    move(k)
                  }}
                >
                  <header>
                    <Icon />
                    <h2>{stages[k]}</h2>
                    <span className="count">{items.length}</span>
                    {!archive && (
                      <button
                        className="icon"
                        aria-label={'Добавить в ' + stages[k]}
                        onClick={() => setPanel({ stage: k })}
                      >
                        <Plus />
                      </button>
                    )}
                  </header>
                  {items.map(card)}
                  {target === k ? (
                    <div className="drop">Переместить сюда</div>
                  ) : (
                    !items.length && (
                      <div className="empty">
                        <Inbox />
                        Нет задач
                      </div>
                    )
                  )}
                </section>
              )
            })}
          </div>
        </>
      )}
      {panel && (
        <TaskPanel
          {...panel}
          selectStage={setMobile}
          me={me}
          mine={mine}
          people={people}
          refresh={refresh}
          notify={notify}
          close={() => setPanel(undefined)}
        />
      )}
    </>
  )
}
