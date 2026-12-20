from contextlib import closing
from datetime import date, datetime, timedelta
import hashlib
import hmac
import os
import random
import secrets
import sqlite3
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "vacation_planner.db")

# Legacy fallback salt kept only for verifying hashes created by older builds.
LEGACY_SALT = os.getenv("APP_SALT", "change_me_in_prod_v1")
PBKDF2_ITERATIONS = 100_000
FORMULA_PREFIXES = ("=", "+", "-", "@")


def get_connection() -> sqlite3.Connection:
    """Создает подключение к базе данных с поддержкой доступа по имени колонок."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = 1")
    return conn


def hash_password(password: str) -> str:
    """Хеширует пароль с помощью PBKDF2-HMAC-SHA256 и случайной соли."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Проверяет пароль (PBKDF2-HMAC-SHA256 или устаревший SHA-256 с солью)."""
    if not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$")
        if len(parts) != 4:
            return False
        _, iter_str, salt_hex, expected_hex = parts
        try:
            iterations = int(iter_str)
            salt_bytes = bytes.fromhex(salt_hex)
        except ValueError:
            return False
        actual_hex = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt_bytes,
            iterations,
        ).hex()
        return hmac.compare_digest(actual_hex, expected_hex)

    # Compatibility with hashes created by the initial version.
    legacy = hashlib.sha256(f"{password}{LEGACY_SALT}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def calculate_business_days(start_date: date, end_date: date) -> int:
    """Считает количество рабочих дней (пн-пт) между двумя датами включительно."""
    if end_date < start_date:
        return 0
    days = 0
    current = start_date
    while current <= end_date:
        if current.weekday() < 5:
            days += 1
        current += timedelta(days=1)
    return days


def neutralize_formula(value: Any) -> Any:
    """Предотвращает интерпретацию текстовых значений как формул Excel."""
    if isinstance(value, str) and value[:1] in FORMULA_PREFIXES:
        return "'" + value
    return value


def init_db() -> None:
    """Инициализирует схему базы данных и наполняет её демо-данными при первом запуске."""
    schema = [
        """CREATE TABLE IF NOT EXISTS departments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE
        )""",
        """CREATE TABLE IF NOT EXISTS positions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL UNIQUE
        )""",
        """CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL,
            full_name TEXT NOT NULL,
            department_id INTEGER,
            position_id INTEGER,
            total_vacation_days INTEGER DEFAULT 28,
            remaining_vacation_days INTEGER DEFAULT 28,
            FOREIGN KEY (department_id) REFERENCES departments (id),
            FOREIGN KEY (position_id) REFERENCES positions (id)
        )""",
        """CREATE TABLE IF NOT EXISTS vacations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            comment TEXT,
            FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        )""",
    ]

    with closing(get_connection()) as conn:
        with conn:
            cursor = conn.cursor()
            for statement in schema:
                cursor.execute(statement)

            cursor.execute("SELECT count(*) as cnt FROM users")
            if cursor.fetchone()["cnt"] == 0:
                _seed_demo_data(cursor)


def _seed_demo_data(cursor: sqlite3.Cursor) -> None:
    """Наполняет базу начальными демонстрационными данными."""
    departments = [
        "Администрация", "IT отдел", "Бухгалтерия", "Отдел продаж", "HR",
        "Маркетинг", "Логистика", "Юридический отдел",
    ]
    dept_map: Dict[str, int] = {}
    for dept in departments:
        cursor.execute("INSERT OR IGNORE INTO departments (name) VALUES (?)", (dept,))
        cursor.execute("SELECT id FROM departments WHERE name=?", (dept,))
        dept_map[dept] = cursor.fetchone()["id"]

    positions = [
        "Генеральный директор", "Разработчик", "Бухгалтер", "Менеджер", "HR-специалист",
        "Маркетолог", "Юрист", "Системный администратор",
    ]
    pos_map: Dict[str, int] = {}
    for pos in positions:
        cursor.execute("INSERT OR IGNORE INTO positions (title) VALUES (?)", (pos,))
        cursor.execute("SELECT id FROM positions WHERE title=?", (pos,))
        pos_map[pos] = cursor.fetchone()["id"]

    # Основные демонстрационные учетные записи
    base_users = [
        ("admin", "admin123", "hr", "Администратор Системы", "HR", "HR-специалист"),
        ("manager", "manager123", "manager", "Петр Руководитель", "IT отдел", "Генеральный директор"),
        ("user", "user123", "employee", "Иван Разработчик", "IT отдел", "Разработчик"),
    ]

    for login, pwd, role, name, dept, pos in base_users:
        cursor.execute(
            """INSERT INTO users (username, password_hash, role, full_name, department_id, position_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (login, hash_password(pwd), role, name, dept_map[dept], pos_map[pos]),
        )

    # Демонстрационные сотрудники
    first_names = ["Александр", "Мария", "Дмитрий", "Елена", "Сергей", "Ольга", "Андрей", "Анна"]
    last_names = ["Иванов", "Петров", "Сидоров", "Смирнов", "Кузнецов", "Попов", "Васильев", "Соколов"]

    for i in range(15):
        full_name = f"{random.choice(last_names)} {random.choice(first_names)}"
        username = f"user{i + 1}"
        role = random.choice(["employee", "manager"])
        dept_id = random.choice(list(dept_map.values()))
        pos_id = random.choice(list(pos_map.values()))

        try:
            cursor.execute(
                """INSERT INTO users (username, password_hash, role, full_name, department_id, position_id)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (username, hash_password("123"), role, full_name, dept_id, pos_id),
            )
        except sqlite3.IntegrityError:
            continue


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    """Возвращает пользователя при верных логине и пароле, иначе None."""
    with closing(get_connection()) as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row and verify_password(password, row["password_hash"]):
            return dict(row)
        return None


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    with closing(get_connection()) as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def get_departments() -> List[Tuple[int, str]]:
    with closing(get_connection()) as conn:
        rows = conn.execute("SELECT id, name FROM departments ORDER BY name").fetchall()
        return [(row["id"], row["name"]) for row in rows]


def get_positions() -> List[Tuple[int, str]]:
    with closing(get_connection()) as conn:
        rows = conn.execute("SELECT id, title FROM positions ORDER BY title").fetchall()
        return [(row["id"], row["title"]) for row in rows]


def create_user(username: str, password: str, role: str, full_name: str, dept_id: Optional[int], pos_id: Optional[int]) -> bool:
    username = (username or "").strip()
    full_name = (full_name or "").strip()
    if not username or not password or not full_name:
        return False
    try:
        with closing(get_connection()) as conn:
            with conn:
                conn.execute(
                    """INSERT INTO users (username, password_hash, role, full_name, department_id, position_id)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (username, hash_password(password), role, full_name, dept_id, pos_id),
                )
        return True
    except sqlite3.IntegrityError:
        return False


def get_all_users_with_details() -> List[sqlite3.Row]:
    with closing(get_connection()) as conn:
        return conn.execute(
            """
            SELECT u.id, u.full_name, u.username, u.role, d.name as dept_name, p.title as pos_title
            FROM users u
            LEFT JOIN departments d ON u.department_id = d.id
            LEFT JOIN positions p ON u.position_id = p.id
            ORDER BY u.full_name
            """
        ).fetchall()


def update_user(user_id: int, full_name: str, role: str, department_id: Optional[int], position_id: Optional[int]) -> None:
    with closing(get_connection()) as conn:
        with conn:
            conn.execute(
                """
                UPDATE users SET full_name = ?, role = ?, department_id = ?, position_id = ?
                WHERE id = ?
                """,
                (full_name, role, department_id, position_id, user_id),
            )


def delete_user(user_id: int) -> None:
    with closing(get_connection()) as conn:
        with conn:
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def create_vacation_request(user_id: int, start_date: date, end_date: date, comment: str = "") -> Tuple[bool, str]:
    """Создаёт заявку на отпуск после проверки дат и актуального остатка дней."""
    if end_date < start_date:
        return False, "Дата окончания не может быть раньше начала"

    duration = calculate_business_days(start_date, end_date)
    if duration <= 0:
        return False, "Выбранный период не содержит рабочих дней"

    with closing(get_connection()) as conn:
        with conn:
            user = conn.execute(
                "SELECT remaining_vacation_days FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if not user:
                return False, "Пользователь не найден"
            remaining = user["remaining_vacation_days"]
            if duration > remaining:
                return False, f"Недостаточно дней отпуска. Требуется: {duration}, Доступно: {remaining}"

            conn.execute(
                """INSERT INTO vacations (user_id, start_date, end_date, status, comment)
                   VALUES (?, ?, ?, 'pending', ?)""",
                (user_id, start_date.isoformat(), end_date.isoformat(), comment.strip() or None),
            )
    return True, "Заявка отправлена на согласование"


def get_user_vacations(user_id: int) -> List[sqlite3.Row]:
    with closing(get_connection()) as conn:
        return conn.execute(
            "SELECT start_date, end_date, status FROM vacations WHERE user_id = ? ORDER BY start_date DESC",
            (user_id,),
        ).fetchall()


def get_pending_vacations_for_department(department_id: Optional[int]) -> List[sqlite3.Row]:
    if department_id is None:
        return []
    with closing(get_connection()) as conn:
        return conn.execute(
            """
            SELECT v.id, u.full_name, v.start_date, v.end_date
            FROM vacations v
            JOIN users u ON v.user_id = u.id
            WHERE v.status = 'pending' AND u.department_id = ?
            ORDER BY v.start_date
            """,
            (department_id,),
        ).fetchall()


def process_vacation_request(vacation_id: int, decision: str) -> Tuple[bool, str]:
    """Атомарно согласует или отклоняет заявку со статусом pending."""
    if decision not in ("approved", "rejected"):
        return False, "Недопустимое решение"

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """
            SELECT v.id, v.user_id, v.start_date, v.end_date, v.status, u.remaining_vacation_days
            FROM vacations v
            JOIN users u ON v.user_id = u.id
            WHERE v.id = ?
            """,
            (vacation_id,),
        ).fetchone()
        if not row:
            conn.rollback()
            return False, "Заявка не найдена"
        if row["status"] != "pending":
            conn.rollback()
            return False, "Заявка уже обработана"

        if decision == "approved":
            start = datetime.strptime(row["start_date"], "%Y-%m-%d").date()
            end = datetime.strptime(row["end_date"], "%Y-%m-%d").date()
            days = calculate_business_days(start, end)
            if days > row["remaining_vacation_days"]:
                conn.rollback()
                return (
                    False,
                    f"Недостаточно дней отпуска у сотрудника. Требуется: {days}, доступно: {row['remaining_vacation_days']}",
                )
            conn.execute(
                "UPDATE users SET remaining_vacation_days = remaining_vacation_days - ? WHERE id = ?",
                (days, row["user_id"]),
            )

        updated = conn.execute(
            "UPDATE vacations SET status = ? WHERE id = ? AND status = 'pending'",
            (decision, vacation_id),
        )
        if updated.rowcount != 1:
            conn.rollback()
            return False, "Не удалось обновить статус заявки"

        conn.commit()
        return True, "Заявка одобрена" if decision == "approved" else "Заявка отклонена"
    except Exception as exc:
        conn.rollback()
        return False, str(exc)
    finally:
        conn.close()


def get_vacations_for_report() -> List[sqlite3.Row]:
    with closing(get_connection()) as conn:
        return conn.execute(
            """
            SELECT u.full_name, COALESCE(d.name, 'Без отдела') as dept,
                   v.start_date, v.end_date, v.status, COALESCE(v.comment, '') as comment
            FROM vacations v
            JOIN users u ON v.user_id = u.id
            LEFT JOIN departments d ON u.department_id = d.id
            ORDER BY v.start_date DESC
            """
        ).fetchall()


def get_approved_vacations_by_department() -> List[Tuple[str, int]]:
    with closing(get_connection()) as conn:
        rows = conn.execute(
            """
            SELECT COALESCE(d.name, 'Без отдела') as name, COUNT(v.id) as count
            FROM vacations v
            JOIN users u ON v.user_id = u.id
            LEFT JOIN departments d ON u.department_id = d.id
            WHERE v.status = 'approved'
            GROUP BY COALESCE(d.name, 'Без отдела')
            ORDER BY count DESC
            """
        ).fetchall()
        return [(row["name"], row["count"]) for row in rows]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Initialize the VacationPlanner SQLite database.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Remove the existing database before initializing with fresh demo data.",
    )
    args = parser.parse_args()
    if args.reset and os.path.exists(DB_NAME):
        os.remove(DB_NAME)
    init_db()
    print(f"Database initialized successfully: {DB_NAME}")
