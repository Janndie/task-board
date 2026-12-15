import os
import secrets
import sqlite3
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import db, schemas

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
SESSION_COOKIE = "dreams_session"
SESSION_SECONDS = 7 * 24 * 60 * 60
PathId = Annotated[int, ApiPath(ge=1, le=schemas.MAX_SQLITE_ID)]
DUMMY_PASSWORD_HASH = f"{db.PASSWORD_ITERATIONS}$00000000000000000000000000000000$" + "0" * 64
TASK_SELECT = """
    SELECT t.*,
        (SELECT COUNT(*) FROM comments AS c WHERE c.task_id = t.id) AS comment_count
    FROM tasks AS t
"""

FIELD_LABELS = {
    "active": "Активность",
    "archived": "Архив",
    "assignee_id": "Исполнитель",
    "category": "Категория",
    "description": "Описание",
    "due_date": "Срок",
    "email": "Email",
    "name": "Имя",
    "password": "Пароль",
    "q": "Поисковый запрос",
    "role": "Роль",
    "status": "Статус",
    "task_id": "ID задачи",
    "text": "Комментарий",
    "title": "Название",
    "user_id": "ID пользователя",
}


def validation_detail(error: dict) -> str:
    field = error["loc"][-1]
    label = FIELD_LABELS.get(field)
    if error["type"] == "extra_forbidden":
        return "Запрос содержит неподдерживаемые поля."
    if label is None:
        return "Проверьте формат запроса."
    if field in {"assignee_id", "task_id", "user_id"}:
        return f"Значение поля «{label}» должно быть целым числом от 1 до {schemas.MAX_SQLITE_ID}."
    if error["type"] == "string_too_long":
        return f"«{label}» должно содержать не более {error['ctx']['max_length']} символов."
    if field == "password" and error["type"] == "string_too_short":
        return f"Пароль должен содержать не менее {error['ctx']['min_length']} символов."
    if error["type"] in {"missing", "string_too_short"}:
        return f"Заполните поле «{label}»."
    return f"Проверьте значение поля «{label}»."


def create_app(db_path: str | Path | None = None) -> FastAPI:
    database = Path(db_path if db_path is not None else os.environ.get(
        "DREAMS_DB_PATH", ROOT / ".local" / "dreams.sqlite3",
    )).resolve()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        db.initialize(database)
        yield

    app = FastAPI(title="Dreams Task Board", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError):
        return JSONResponse(status_code=422, content={"detail": validation_detail(error.errors()[0])})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, error: StarletteHTTPException):
        detail = {"Not Found": "Страница не найдена.", "Method Not Allowed": "Метод не поддерживается."}
        return JSONResponse(
            status_code=error.status_code,
            content={"detail": detail.get(error.detail, error.detail)},
            headers=error.headers,
        )

    @app.middleware("http")
    async def prevent_api_caching(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def get_db(request: Request):
        with closing(db.connect(database)) as connection, connection:
            # Права и последующее изменение проверяются в одной транзакции.
            connection.execute("BEGIN" if request.method == "GET" else "BEGIN IMMEDIATE")
            yield connection

    Connection = Annotated[sqlite3.Connection, Depends(get_db)]

    def authenticated(request: Request, connection: Connection) -> dict:
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            actor = connection.execute(
                """
                SELECT u.id, u.name, u.email, u.role, u.active
                FROM sessions AS s JOIN users AS u ON u.id = s.user_id
                WHERE s.token_hash = ? AND s.expires_at > ? AND u.active = 1
                """,
                (db.hash_token(token), int(db.now().timestamp())),
            ).fetchone()
            if actor is not None:
                return dict(actor)
        raise HTTPException(401, "Войдите в аккаунт.")

    Actor = Annotated[dict, Depends(authenticated)]

    def require_admin(actor: Actor) -> dict:
        if actor["role"] != "admin":
            raise HTTPException(403, "Требуются права администратора.")
        return actor

    Admin = Annotated[dict, Depends(require_admin)]

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.post("/api/auth/login", response_model=schemas.User)
    def login(payload: schemas.Login, request: Request, response: Response, connection: Connection):
        user = connection.execute("SELECT * FROM users WHERE email = ?", (payload.email,)).fetchone()
        stored_hash = user["password_hash"] if user is not None else DUMMY_PASSWORD_HASH
        valid = db.verify_password(payload.password, stored_hash)
        if user is None or not user["active"] or not valid:
            raise HTTPException(401, "Неверный email или пароль.")
        current_time = int(db.now().timestamp())
        connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (current_time,))
        previous = request.cookies.get(SESSION_COOKIE)
        if previous:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (db.hash_token(previous),))
        token = secrets.token_urlsafe(32)
        connection.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (db.hash_token(token), user["id"], current_time + SESSION_SECONDS),
        )
        response.set_cookie(
            SESSION_COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
            secure=request.url.scheme == "https", samesite="lax",
        )
        return dict(user)

    @app.post("/api/auth/logout", status_code=204)
    def logout(request: Request, connection: Connection):
        token = request.cookies.get(SESSION_COOKIE)
        if token:
            connection.execute("DELETE FROM sessions WHERE token_hash = ?", (db.hash_token(token),))
        response = Response(status_code=204)
        response.delete_cookie(
            SESSION_COOKIE, httponly=True, secure=request.url.scheme == "https", samesite="lax",
        )
        return response

    @app.get("/api/auth/me", response_model=schemas.User)
    def profile(actor: Actor):
        return actor

    @app.patch("/api/auth/me", response_model=schemas.User)
    def update_profile(payload: schemas.ProfileUpdate, actor: Actor, connection: Connection):
        connection.execute("UPDATE users SET name = ? WHERE id = ?", (payload.name, actor["id"]))
        return {**actor, "name": payload.name}

    @app.get("/api/users", response_model=list[schemas.UserSummary])
    def list_users(_: Actor, connection: Connection):
        return [dict(row) for row in connection.execute("SELECT id, name, active FROM users ORDER BY id")]

    @app.get("/api/admin/users", response_model=list[schemas.User])
    def list_admin_users(_: Admin, connection: Connection):
        users = connection.execute("SELECT id, name, email, role, active FROM users ORDER BY id")
        return [dict(row) for row in users]

    @app.post("/api/admin/users", status_code=201, response_model=schemas.User)
    def create_user(payload: schemas.UserCreate, _: Admin, connection: Connection):
        if connection.execute("SELECT 1 FROM users WHERE email = ?", (payload.email,)).fetchone():
            raise HTTPException(409, "У пользователя с таким email уже есть аккаунт.")
        result = connection.execute(
            "INSERT INTO users (name, email, password_hash, role, active) VALUES (?, ?, ?, ?, ?)",
            (payload.name, payload.email, db.hash_password(payload.password), payload.role, payload.active),
        )
        return {"id": result.lastrowid, **payload.model_dump(exclude={"password"})}

    @app.patch("/api/admin/users/{user_id}", response_model=schemas.User)
    def update_user(user_id: PathId, payload: schemas.UserUpdate, actor: Admin, connection: Connection):
        target = connection.execute(
            "SELECT id, name, email, role, active FROM users WHERE id = ?", (user_id,),
        ).fetchone()
        if target is None:
            raise HTTPException(404, "Пользователь не найден.")
        updated = {**dict(target), **payload.model_dump(exclude_unset=True)}
        if user_id == actor["id"] and updated["role"] != "admin":
            raise HTTPException(409, "Нельзя снять с себя роль администратора.")
        if target["role"] == "admin" and target["active"] and (updated["role"] != "admin" or not updated["active"]):
            another_admin = connection.execute(
                "SELECT 1 FROM users WHERE role = 'admin' AND active = 1 AND id <> ? LIMIT 1", (user_id,),
            ).fetchone()
            if another_admin is None:
                raise HTTPException(409, "Должен остаться хотя бы один активный администратор.")
        connection.execute(
            "UPDATE users SET role = ?, active = ? WHERE id = ?",
            (updated["role"], updated["active"], user_id),
        )
        if not updated["active"]:
            connection.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        return updated

    def fetch_task(connection: sqlite3.Connection, task_id: int, actor: dict) -> dict:
        task = connection.execute(TASK_SELECT + " WHERE t.id = ?", (task_id,)).fetchone()
        if task is None:
            raise HTTPException(404, "Задача не найдена.")
        if task["archived"] and actor["role"] != "admin":
            raise HTTPException(403, "Архив доступен администратору.")
        return dict(task)

    def require_task_edit(task: dict, actor: dict):
        if task["archived"]:
            raise HTTPException(409, "Сначала восстановите задачу из архива.")
        if actor["role"] != "admin" and actor["id"] not in (task["author_id"], task["assignee_id"]):
            raise HTTPException(403, "Вы можете изменять задачи, которые создали или которые вам назначены.")

    def validate_assignee(connection: sqlite3.Connection, user_id: int | None):
        if user_id is not None and not connection.execute(
            "SELECT 1 FROM users WHERE id = ? AND active = 1", (user_id,),
        ).fetchone():
            raise HTTPException(422, "Выберите активного исполнителя.")

    @app.get("/api/tasks", response_model=list[schemas.Task])
    def list_tasks(
        actor: Actor, connection: Connection, archived: bool = False,
        q: Annotated[str, Query(max_length=160)] = "",
    ):
        if archived and actor["role"] != "admin":
            raise HTTPException(403, "Архив доступен администратору.")
        tasks = connection.execute(TASK_SELECT + " WHERE t.archived = ? ORDER BY t.id DESC", (archived,))
        query = q.strip().casefold()
        return [dict(task) for task in tasks if query in task["title"].casefold()]

    @app.post("/api/tasks", status_code=201, response_model=schemas.Task)
    def create_task(payload: schemas.TaskCreate, actor: Actor, connection: Connection):
        validate_assignee(connection, payload.assignee_id)
        created_at = db.now().isoformat()
        task = connection.execute(
            """
            INSERT INTO tasks
                (title, description, category, status, assignee_id, due_date, author_id, created_at, updated_at)
            VALUES
                (:title, :description, :category, :status, :assignee_id, :due_date, :author_id, :created_at, :created_at)
            """,
            {**payload.model_dump(mode="json"), "author_id": actor["id"], "created_at": created_at},
        )
        return fetch_task(connection, task.lastrowid, actor)

    @app.get("/api/tasks/{task_id}", response_model=schemas.Task)
    def task_details(task_id: PathId, actor: Actor, connection: Connection):
        return fetch_task(connection, task_id, actor)

    @app.patch("/api/tasks/{task_id}", response_model=schemas.Task)
    def update_task(task_id: PathId, payload: schemas.TaskUpdate, actor: Actor, connection: Connection):
        task = fetch_task(connection, task_id, actor)
        require_task_edit(task, actor)
        changes = payload.model_dump(exclude_unset=True, mode="json")
        if not changes:
            return task
        updated = {**task, **changes, "updated_at": db.now().isoformat()}
        if updated["assignee_id"] != task["assignee_id"]:
            validate_assignee(connection, updated["assignee_id"])
        connection.execute(
            """
            UPDATE tasks SET title = :title, description = :description, category = :category, status = :status,
                assignee_id = :assignee_id, due_date = :due_date, updated_at = :updated_at
            WHERE id = :id
            """,
            updated,
        )
        return updated

    @app.post("/api/tasks/{task_id}/archive", response_model=schemas.Task)
    def archive_task(task_id: PathId, actor: Actor, connection: Connection):
        task = fetch_task(connection, task_id, actor)
        require_task_edit(task, actor)
        updated_at = db.now().isoformat()
        connection.execute("UPDATE tasks SET archived = 1, updated_at = ? WHERE id = ?", (updated_at, task_id))
        return {**task, "archived": True, "updated_at": updated_at}

    @app.post("/api/tasks/{task_id}/restore", response_model=schemas.Task)
    def restore_task(task_id: PathId, actor: Admin, connection: Connection):
        task = fetch_task(connection, task_id, actor)
        if not task["archived"]:
            raise HTTPException(409, "Задача не находится в архиве.")
        updated_at = db.now().isoformat()
        connection.execute("UPDATE tasks SET archived = 0, updated_at = ? WHERE id = ?", (updated_at, task_id))
        return {**task, "archived": False, "updated_at": updated_at}

    @app.get("/api/tasks/{task_id}/comments", response_model=list[schemas.Comment])
    def list_comments(task_id: PathId, actor: Actor, connection: Connection):
        fetch_task(connection, task_id, actor)
        comments = connection.execute(
            "SELECT id, text, author_id, created_at FROM comments WHERE task_id = ? ORDER BY id", (task_id,),
        )
        return [dict(comment) for comment in comments]

    @app.post("/api/tasks/{task_id}/comments", status_code=201, response_model=schemas.Comment)
    def add_comment(task_id: PathId, payload: schemas.CommentCreate, actor: Actor, connection: Connection):
        task = fetch_task(connection, task_id, actor)
        if task["archived"]:
            raise HTTPException(409, "Сначала восстановите задачу из архива.")
        created_at = db.now().isoformat()
        comment = connection.execute(
            "INSERT INTO comments (task_id, text, author_id, created_at) VALUES (?, ?, ?, ?)",
            (task_id, payload.text, actor["id"], created_at),
        )
        return {"id": comment.lastrowid, "text": payload.text, "author_id": actor["id"], "created_at": created_at}

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str):
        if path.split("/", 1)[0] == "api":
            raise HTTPException(404, "Маршрут API не найден.")
        dist = DIST.resolve()
        requested = (dist / path).resolve()
        if not requested.is_relative_to(dist):
            raise HTTPException(404, "Страница не найдена.")
        if requested.is_file():
            return FileResponse(requested)
        if path.startswith("assets/") or requested.suffix:
            raise HTTPException(404, "Файл не найден.")
        index = dist / "index.html"
        if index.is_file():
            return FileResponse(index)
        raise HTTPException(503, "Интерфейс не собран. Запустите npm run start.")

    return app


app = create_app()
