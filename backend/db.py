import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASSWORD_ITERATIONS = 600_000
SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'member')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions(user_id);
CREATE INDEX IF NOT EXISTS sessions_expires_idx ON sessions(expires_at);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('todo', 'progress', 'review', 'done')),
    assignee_id INTEGER REFERENCES users(id),
    due_date TEXT,
    author_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1))
);
CREATE INDEX IF NOT EXISTS tasks_archived_idx ON tasks(archived);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY,
    task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    author_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS comments_task_idx ON comments(task_id);
"""

DEMO_USERS = [
    ("Елена Ветрова", "admin@example.com", "Admin123!", "admin"),
    ("Алексей Орлов", "member@example.com", "Member123!", "member"),
    ("Мария Белова", "maria@example.com", None, "member"),
    ("Антон Крылов", "anton@example.com", None, "member"),
    ("Софья Лебедева", "sofia@example.com", None, "member"),
]

# Сроки привязаны к дате первого запуска, чтобы доска оставалась пригодной для демонстрации.
DEMO_TASKS = [
    ("Подготовить экран первого запуска", "Собрать сценарий знакомства с продуктом и согласовать тексты подсказок.", "Дизайн", "todo", 3, 5, 1,
     [(3, "Подготовлю два варианта для короткого сценария.")]),
    ("Собрать обратную связь по фильтрам", "Разобрать обращения за последние две недели и выделить частые запросы.", "Маркетинг", "todo", 5, 9, 2, []),
    ("Уточнить критерии отчёта об использовании", "Согласовать события, период измерения и владельцев метрик.", "Аналитика", "todo", None, None, 1, []),
    ("Обновить экран настроек команды", "Объединить управление уведомлениями и участниками в одной навигации.", "Разработка", "progress", 2, 2, 1,
     [(2, "Основная форма готова, проверяю состояния сохранения."),
      (1, "Добавим подсказку для обязательных полей.")]),
    ("Оптимизировать загрузку списка проектов", "Измерить время первого отображения и убрать повторный запрос справочника.", "Разработка", "progress", 4, 4, 3,
     [(4, "Замерил базовое время загрузки. Сравню результаты после изменения.")]),
    ("Описать сценарий приглашения команды", "Проверить получение приглашения и описать шаги присоединения к рабочему пространству.", "Контент", "progress", 5, 7, 2, []),
    ("Проверить мобильную навигацию", "Пройти основные сценарии на узком экране и проверить доступность кнопок.", "Дизайн", "review", 3, -1, 2,
     [(2, "На узком экране все кнопки доступны. Нужна проверка на iOS."),
      (3, "На iOS проверила меню и возврат назад.")]),
    ("Согласовать тексты пустых состояний", "Проверить формулировки в разделах задач, архива и участников.", "Контент", "review", 5, 1, 1,
     [(5, "Обновлённые версии готовы к согласованию.")]),
    ("Добавить цветовые метки статусов", "Согласовать контраст меток и проверить их на светлом фоне.", "Дизайн", "done", 3, -4, 1,
     [(3, "Проверила читаемость. Подписи статусов остаются видимыми.")]),
    ("Настроить сбор событий регистрации", "Проверить события завершения регистрации и первого входа в рабочую область.", "Аналитика", "done", 4, -3, 2, []),
]


def now() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"{PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    iterations, salt, digest = stored_hash.split("$")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    return hmac.compare_digest(candidate, bytes.fromhex(digest))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=10, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as connection, connection:
        connection.executescript(SCHEMA)
        task_columns = {column["name"] for column in connection.execute("PRAGMA table_info(tasks)")}
        if "category" not in task_columns:
            connection.execute("ALTER TABLE tasks ADD COLUMN category TEXT NOT NULL DEFAULT ''")
        if connection.execute("SELECT id FROM users LIMIT 1").fetchone():
            return

        user_ids = []
        for name, email, password, role in DEMO_USERS:
            user = connection.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                (name, email, hash_password(password or secrets.token_urlsafe(24)), role),
            )
            user_ids.append(user.lastrowid)

        today = datetime.now().astimezone().date()
        created_at = now() - timedelta(days=5)
        for title, description, category, status, assignee, due_in, author, comments in DEMO_TASKS:
            assignee_id = user_ids[assignee - 1] if assignee else None
            due_date = (today + timedelta(days=due_in)).isoformat() if due_in is not None else None
            task = connection.execute(
                """
                INSERT INTO tasks
                    (title, description, category, status, assignee_id, due_date, author_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (title, description, category, status, assignee_id, due_date, user_ids[author - 1],
                 created_at.isoformat(), (created_at + timedelta(days=2)).isoformat()),
            )
            for index, (commenter, message) in enumerate(comments):
                comment_time = created_at + timedelta(days=1, hours=index * 4)
                connection.execute(
                    "INSERT INTO comments (task_id, text, author_id, created_at) VALUES (?, ?, ?, ?)",
                    (task.lastrowid, message, user_ids[commenter - 1], comment_time.isoformat()),
                )
