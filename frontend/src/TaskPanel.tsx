import { useEffect, useState } from 'react'
import { Archive, ArchiveRestore, Send, LockKeyhole } from 'lucide-react'
import {
  api,
  canEdit,
  keys,
  stages,
  categories,
  stamp,
  type Stage,
  type Task,
  type User,
  type Person,
  type Note,
  type Notify,
} from './model'
import { Modal, Confirm, Avatar } from './common'

type Props = {
  task?: Task
  stage: Stage
  me: User
  people: Person[]
  mine: boolean
  selectStage: (stage: Stage) => void
  close: () => void
  refresh: () => void
  notify: Notify
}
export function TaskPanel({
  task: t,
  stage,
  me,
  people,
  mine,
  selectStage,
  close,
  refresh,
  notify,
}: Props) {
  const [notes, setNotes] = useState<Note[]>()
  const [assigned, setAssigned] = useState(String(t ? (t.assignee_id ?? '') : mine ? me.id : ''))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [confirm, setConfirm] = useState(false)
  const editable = !t || canEdit(me, t)
  const url = '/tasks/' + t?.id
  const person = (id: number) => people.find((p) => p.id === id)
  useEffect(() => {
    if (t)
      api<Note[]>(url + '/comments')
        .then(setNotes)
        .catch((e) => setError(e.message))
  }, [url, t])
  async function submit(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  function finish(msg: string) {
    refresh()
    close()
    notify(msg)
  }
  return (
    <Modal drawer close={close} title={t ? 'Задача DR-' + t.id : 'Новая задача'}>
      {!editable && (
        <p className="notice">
          <LockKeyhole />
          {t?.archived
            ? 'Задача в архиве'
            : 'Изменять задачу могут автор, исполнитель и администратор'}
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const fields = Object.fromEntries(new FormData(e.currentTarget))
          if (!String(fields.title).trim()) return setError('Введите название задачи')
          submit(async () => {
            const values = {
              ...fields,
              assignee_id: Number(fields.assignee_id) || null,
              due_date: fields.due_date || null,
            }
            const patch = t
              ? Object.fromEntries(
                  Object.entries(values).filter(([key, value]) => t[key as keyof Task] !== value),
                )
              : values
            if (t && !Object.keys(patch).length) {
              close()
              return
            }
            const saved = await api<Task>(t ? url : '/tasks', t ? 'PATCH' : 'POST', patch)
            selectStage(saved.status)
            finish(t ? 'Изменения сохранены' : 'Задача создана')
          })
        }}
      >
        <fieldset disabled={!editable || busy}>
          {editable ? (
            <>
              <label>
                Название
                <input
                  name="title"
                  placeholder="Что нужно сделать?"
                  defaultValue={t?.title}
                  required
                  maxLength={160}
                  autoFocus
                />
              </label>
              <label>
                Описание
                <textarea
                  name="description"
                  rows={4}
                  defaultValue={t?.description}
                  maxLength={5000}
                  placeholder="Контекст и ожидаемый результат"
                />
              </label>
            </>
          ) : (
            <div>
              <h2>{t?.title}</h2>
              <p className="prose">{t?.description || 'Без описания'}</p>
            </div>
          )}
          <div className="fields">
            <label>
              Статус
              <select name="status" defaultValue={t?.status || stage}>
                {keys.map((k) => (
                  <option key={k} value={k}>
                    {stages[k]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Исполнитель
              <select
                name="assignee_id"
                value={assigned}
                onChange={(e) => setAssigned(e.target.value)}
              >
                <option value="">Не назначен</option>
                {t?.assignee_id && !person(t.assignee_id) && (
                  <option value={t.assignee_id}>Текущий исполнитель</option>
                )}
                {!t && mine && !person(me.id) && <option value={me.id}>{me.name}</option>}
                {people
                  .filter((p) => p.active || p.id === t?.assignee_id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Срок выполнения
              <input
                type="date"
                name="due_date"
                min="0001-01-01"
                max="9999-12-31"
                defaultValue={t?.due_date || ''}
              />
            </label>
            <label>
              Категория
              <select name="category" defaultValue={t?.category || ''}>
                <option value="">Без категории</option>
                {Array.from(new Set([...categories, t?.category]))
                  .filter(Boolean)
                  .map((c) => (
                    <option key={c}>{c}</option>
                  ))}
              </select>
            </label>
          </div>
        </fieldset>
        {t && (
          <div className="meta">
            Автор · {person(t.author_id)?.name}
            <br />
            Создана {stamp(t.created_at)} · Изменена {stamp(t.updated_at)}
          </div>
        )}
        {editable && (
          <footer>
            {t && (
              <button type="button" className="plain danger" onClick={() => setConfirm(true)}>
                <Archive />В архив
              </button>
            )}
            <button type="button" onClick={close}>
              Отмена
            </button>
            <button className="primary" disabled={busy}>
              {t ? 'Сохранить' : 'Создать задачу'}
            </button>
          </footer>
        )}
      </form>
      {t?.archived && (
        <button
          className="primary"
          disabled={busy}
          onClick={() =>
            submit(async () => {
              await api(url + '/restore', 'POST')
              finish('Задача восстановлена')
            })
          }
        >
          <ArchiveRestore />
          Восстановить
        </button>
      )}
      {error && <p role="alert">{error}</p>}
      {t && (
        <section className="notes">
          <h3>
            Комментарии <span className="count">{notes?.length ?? t.comment_count}</span>
          </h3>
          {notes?.map((n) => (
            <article key={n.id}>
              <Avatar person={person(n.author_id)} />
              <div>
                <b>{person(n.author_id)?.name}</b>
                <small>{stamp(n.created_at)}</small>
                <p className="prose">{n.text}</p>
              </div>
            </article>
          ))}
          {notes?.length === 0 && <p>Пока нет комментариев</p>}
          {!t.archived && (
            <form
              onSubmit={(e) => {
                e.preventDefault()
                const form = e.currentTarget,
                  text = String(new FormData(form).get('text')).trim()
                if (!text) return setError('Напишите комментарий')
                submit(async () => {
                  const note = await api<Note>(url + '/comments', 'POST', { text })
                  setNotes((prev) => [...(prev || []), note])
                  form.reset()
                  refresh()
                  notify('Комментарий добавлен')
                })
              }}
            >
              <textarea
                aria-label="Комментарий"
                placeholder="Написать комментарий…"
                required
                name="text"
                maxLength={2000}
              />
              <button className="primary icon" aria-label="Отправить" disabled={!notes || busy}>
                <Send />
              </button>
            </form>
          )}
        </section>
      )}
      {confirm && (
        <Confirm
          title="Перенести задачу в архив?"
          close={() => setConfirm(false)}
          accept={() =>
            submit(async () => {
              await api(url + '/archive', 'POST')
              finish('Задача в архиве')
            })
          }
        />
      )}
    </Modal>
  )
}
