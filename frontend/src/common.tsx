import { useEffect, useRef, type ReactNode } from 'react'
import { X, UserRound } from 'lucide-react'
import type { Person } from './model'
export function Logo() {
  return (
    <div className="logo">
      <img src="/mark.svg" width="36" alt="" />
      <div>
        Dreams<small>Task Board</small>
      </div>
    </div>
  )
}
export function Avatar({ person }: { person?: Person }) {
  return (
    <span
      aria-label={person?.name || 'Не назначен'}
      title={person?.name}
      className={'avatar tone' + ((person?.id || 0) % 6)}
    >
      {person ? (
        person.name
          .split(/\s+/)
          .slice(0, 2)
          .map((p) => p[0])
          .join('')
          .toUpperCase()
      ) : (
        <UserRound size={15} />
      )}
    </span>
  )
}
export function Modal({
  title,
  children,
  close,
  drawer = false,
}: {
  title: string
  children: ReactNode
  close: () => void
  drawer?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={drawer ? 'drawer' : ''}
      aria-label={title}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close()
      }}
    >
      <div className="inside">
        <header>
          <h2>{title}</h2>
          <button className="icon" aria-label="Закрыть" onClick={close}>
            <X />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  )
}
export function Confirm({
  title,
  close,
  accept,
}: {
  title: string
  close: () => void
  accept: () => void
}) {
  return (
    <Modal title={title} close={close}>
      <footer>
        <button onClick={close}>Отмена</button>
        <button
          className="primary"
          onClick={() => {
            close()
            accept()
          }}
        >
          Подтвердить
        </button>
      </footer>
    </Modal>
  )
}
