from datetime import date, datetime
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import pandas as pd
from tkcalendar import DateEntry

import database

# --- Configuration & Constants ---
APP_TITLE = "Vacation Planner System"
WINDOW_SIZE = "1200x800"

THEME = {
    "primary": "#2c3e50",
    "secondary": "#34495e",
    "accent": "#3498db",
    "success": "#27ae60",
    "danger": "#e74c3c",
    "bg": "#ecf0f1",
    "card_bg": "#ffffff",
    "text_dark": "#2c3e50",
    "text_light": "#ecf0f1",
}

FONTS = {
    "h1": ("Segoe UI", 24, "bold"),
    "h2": ("Segoe UI", 20, "bold"),
    "h3": ("Segoe UI", 14, "bold"),
    "body": ("Segoe UI", 11),
    "small": ("Segoe UI", 9),
}

STATUS_MAP = {
    "approved": "Одобрено",
    "rejected": "Отклонено",
    "pending": "На рассмотрении",
}

ROLE_MAP = {
    "employee": "Сотрудник",
    "manager": "Руководитель",
    "hr": "HR Менеджер",
}

ROLE_BY_LABEL = {
    "Сотрудник": "employee",
    "Руководитель": "manager",
    "HR": "hr",
}


# --- Utility Functions ---
def calculate_business_days(start_date: date, end_date: date) -> int:
    """Calculates number of business days (Mon-Fri) between two dates inclusive."""
    return database.calculate_business_days(start_date, end_date)


def format_date_display(date_str: str) -> str:
    """Converts YYYY-MM-DD to DD.MM.YYYY for display."""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return str(date_str)


# --- UI Components ---
class AppStyle:
    @staticmethod
    def configure():
        style = ttk.Style()
        style.theme_use("clam")

        # Frame Styles
        style.configure("Main.TFrame", background=THEME["bg"])
        style.configure("Sidebar.TFrame", background=THEME["primary"])
        style.configure("Card.TFrame", background=THEME["card_bg"], relief="flat")

        # Label Styles
        style.configure("Header.TLabel", background=THEME["bg"], foreground=THEME["text_dark"], font=FONTS["h1"])
        style.configure("SubHeader.TLabel", background=THEME["bg"], foreground=THEME["text_dark"], font=FONTS["h3"])
        style.configure("CardLabel.TLabel", background=THEME["card_bg"], foreground=THEME["text_dark"], font=FONTS["body"])
        style.configure("SidebarLabel.TLabel", background=THEME["primary"], foreground=THEME["text_light"], font=FONTS["body"])

        # Button Styles
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), borderwidth=0, padding=10)
        style.map("Accent.TButton", background=[("active", "#2980b9"), ("!disabled", THEME["accent"])], foreground=[("!disabled", "white")])

        style.configure("Success.TButton", font=("Segoe UI", 10, "bold"), borderwidth=0, padding=10)
        style.map("Success.TButton", background=[("active", "#219150"), ("!disabled", THEME["success"])], foreground=[("!disabled", "white")])

        style.configure("Danger.TButton", font=("Segoe UI", 10, "bold"), borderwidth=0, padding=10)
        style.map("Danger.TButton", background=[("active", "#c0392b"), ("!disabled", THEME["danger"])], foreground=[("!disabled", "white")])

        style.configure("Sidebar.TButton", font=("Segoe UI", 11), anchor="w", padding=(20, 10), borderwidth=0)
        style.map("Sidebar.TButton", background=[("active", THEME["secondary"]), ("!disabled", THEME["primary"])], foreground=[("!disabled", "white")])

        # Treeview
        style.configure("Treeview", font=FONTS["body"], rowheight=30)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background=THEME["secondary"], foreground="white")


class VacationApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry(WINDOW_SIZE)
        self.root.configure(bg=THEME["bg"])

        self.current_user = None
        self._stats_fig = None
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        AppStyle.configure()
        database.init_db()
        self.show_login_screen()

    def _close_stats_figure(self):
        if self._stats_fig is not None:
            try:
                plt.close(self._stats_fig)
            except Exception:
                pass
            self._stats_fig = None

    def on_close(self):
        self._close_stats_figure()
        self.root.destroy()

    def clear_root(self):
        self._close_stats_figure()
        for widget in self.root.winfo_children():
            widget.destroy()

    # --- Authentication ---
    def show_login_screen(self):
        self.clear_root()
        self.root.configure(bg=THEME["primary"])

        container = ttk.Frame(self.root, style="Card.TFrame", padding=40)
        container.place(relx=0.5, rely=0.5, anchor="center")

        ttk.Label(container, text="Вход в систему", font=FONTS["h2"], background=THEME["card_bg"], foreground=THEME["primary"]).pack(pady=(0, 20))

        ttk.Label(container, text="Логин", style="CardLabel.TLabel").pack(anchor="w")
        self.entry_user = ttk.Entry(container, font=FONTS["body"], width=30)
        self.entry_user.pack(pady=(5, 15))

        ttk.Label(container, text="Пароль", style="CardLabel.TLabel").pack(anchor="w")
        self.entry_pass = ttk.Entry(container, show="*", font=FONTS["body"], width=30)
        self.entry_pass.pack(pady=(5, 20))

        ttk.Button(container, text="Войти", style="Accent.TButton", command=self.attempt_login, width=30).pack()
        self.root.bind("<Return>", lambda e: self.attempt_login())

    def attempt_login(self):
        username = self.entry_user.get().strip()
        password = self.entry_pass.get()

        user = database.authenticate_user(username, password)
        if user:
            self.current_user = user
            self.root.unbind("<Return>")
            self.init_dashboard()
        else:
            messagebox.showerror("Ошибка", "Неверное имя пользователя или пароль")

    # --- Main Dashboard ---
    def init_dashboard(self):
        self.clear_root()
        self.root.configure(bg=THEME["bg"])

        # Sidebar
        sidebar = ttk.Frame(self.root, style="Sidebar.TFrame", width=260)
        sidebar.pack(side=tk.LEFT, fill=tk.Y)
        sidebar.pack_propagate(False)

        ttk.Label(sidebar, text="Vacation\nPlanner", font=("Segoe UI", 26, "bold"), background=THEME["primary"], foreground="white").pack(pady=40, padx=20, anchor="w")

        user_info_frame = ttk.Frame(sidebar, style="Sidebar.TFrame")
        user_info_frame.pack(fill=tk.X, padx=20, pady=(0, 30))
        ttk.Label(user_info_frame, text=self.current_user["full_name"], style="SidebarLabel.TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w")

        role_display = ROLE_MAP.get(self.current_user["role"], "User").upper()
        ttk.Label(user_info_frame, text=role_display, style="SidebarLabel.TLabel", foreground="#95a5a6", font=("Segoe UI", 9)).pack(anchor="w")

        # Navigation
        self.create_nav_button(sidebar, "Главная", self.route_home)
        self.create_nav_button(sidebar, "Выход", self.logout, is_bottom=True)

        # Content Area
        self.content_frame = ttk.Frame(self.root, style="Main.TFrame")
        self.content_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=30, pady=30)

        self.route_home()

    def create_nav_button(self, parent, text, command, is_bottom=False):
        btn = ttk.Button(parent, text=text, command=command, style="Sidebar.TButton")
        if is_bottom:
            btn.pack(side=tk.BOTTOM, fill=tk.X, pady=20)
        else:
            btn.pack(fill=tk.X, pady=2)

    def route_home(self):
        self._close_stats_figure()
        for widget in self.content_frame.winfo_children():
            widget.destroy()

        role = self.current_user["role"]
        if role == "employee":
            self.render_employee_dashboard()
        elif role == "manager":
            self.render_manager_dashboard()
        elif role == "hr":
            self.render_hr_dashboard()

    def logout(self):
        self.current_user = None
        self.show_login_screen()

    # --- Employee View ---
    def render_employee_dashboard(self):
        fresh_user = database.get_user_by_id(self.current_user["id"])
        if fresh_user:
            self.current_user = fresh_user

        header_frame = ttk.Frame(self.content_frame, style="Main.TFrame")
        header_frame.pack(fill=tk.X, pady=(0, 20))

        ttk.Label(header_frame, text="Мой отпуск", style="Header.TLabel").pack(side=tk.LEFT)
        ttk.Button(header_frame, text="+ Новая заявка", style="Accent.TButton", command=self.open_vacation_dialog).pack(side=tk.RIGHT)

        # Info Cards
        cards_frame = ttk.Frame(self.content_frame, style="Main.TFrame")
        cards_frame.pack(fill=tk.X, pady=(0, 30))

        self.create_stat_card(cards_frame, "Доступно дней", str(self.current_user["remaining_vacation_days"]), THEME["accent"])
        self.create_stat_card(cards_frame, "Всего дней", str(self.current_user["total_vacation_days"]), THEME["secondary"])

        # History Table
        ttk.Label(self.content_frame, text="История заявок", style="SubHeader.TLabel").pack(anchor="w", pady=(0, 10))

        cols = ("Начало", "Конец", "Статус")
        tree = self.create_treeview(self.content_frame, cols)

        for row in database.get_user_vacations(self.current_user["id"]):
            tree.insert(
                "",
                tk.END,
                values=(
                    format_date_display(row["start_date"]),
                    format_date_display(row["end_date"]),
                    STATUS_MAP.get(row["status"], row["status"]),
                ),
                tags=(row["status"],),
            )

    def create_stat_card(self, parent, title, value, color):
        card = ttk.Frame(parent, style="Card.TFrame", padding=20)
        card.pack(side=tk.LEFT, padx=(0, 20))
        ttk.Label(card, text=title, font=("Segoe UI", 10), background=THEME["card_bg"], foreground="#7f8c8d").pack(anchor="w")
        ttk.Label(card, text=value, font=("Segoe UI", 28, "bold"), background=THEME["card_bg"], foreground=color).pack(anchor="w")

    def open_vacation_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Заявка на отпуск")
        dialog.geometry("420x380")
        dialog.configure(bg="white")
        dialog.transient(self.root)
        dialog.grab_set()

        pad = 20
        ttk.Label(dialog, text="Даты отпуска", font=FONTS["h3"], background="white", foreground=THEME["primary"]).pack(pady=pad)

        form = ttk.Frame(dialog, padding=pad, style="Card.TFrame")
        form.pack()

        ttk.Label(form, text="С:", style="CardLabel.TLabel").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        start_entry = DateEntry(form, width=14, background=THEME["primary"], borderwidth=2, date_pattern="dd.mm.yyyy")
        start_entry.grid(row=0, column=1, padx=10)

        ttk.Label(form, text="По:", style="CardLabel.TLabel").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        end_entry = DateEntry(form, width=14, background=THEME["primary"], borderwidth=2, date_pattern="dd.mm.yyyy")
        end_entry.grid(row=1, column=1, padx=10)

        ttk.Label(form, text="Комментарий:", style="CardLabel.TLabel").grid(row=2, column=0, padx=10, pady=10, sticky="w")
        comment_entry = ttk.Entry(form, width=18, font=FONTS["body"])
        comment_entry.grid(row=2, column=1, padx=10)

        def submit():
            try:
                start = start_entry.get_date()
                end = end_entry.get_date()
                ok, msg = database.create_vacation_request(
                    self.current_user["id"],
                    start,
                    end,
                    comment_entry.get(),
                )
                if ok:
                    messagebox.showinfo("Успех", msg)
                    dialog.destroy()
                    self.route_home()
                else:
                    messagebox.showerror("Ошибка", msg)
            except Exception as e:
                messagebox.showerror("Ошибка", f"Не удалось создать заявку: {e}")

        ttk.Button(dialog, text="Отправить", style="Accent.TButton", command=submit).pack(pady=pad)

    # --- Manager View ---
    def render_manager_dashboard(self):
        ttk.Label(self.content_frame, text="Управление заявками", style="Header.TLabel").pack(anchor="w", pady=(0, 20))

        # Action Bar
        actions = ttk.Frame(self.content_frame, style="Main.TFrame")
        actions.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(actions, text="✓ Согласовать", style="Success.TButton", command=lambda: self.process_request("approved")).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(actions, text="✕ Отклонить", style="Danger.TButton", command=lambda: self.process_request("rejected")).pack(side=tk.LEFT)

        cols = ("ID", "Сотрудник", "Начало", "Конец", "Дней")
        self.mgr_tree = self.create_treeview(self.content_frame, cols)

        self.refresh_manager_table()

    def refresh_manager_table(self):
        for item in self.mgr_tree.get_children():
            self.mgr_tree.delete(item)

        for row in database.get_pending_vacations_for_department(self.current_user.get("department_id")):
            s_date = datetime.strptime(row["start_date"], "%Y-%m-%d").date()
            e_date = datetime.strptime(row["end_date"], "%Y-%m-%d").date()
            days = calculate_business_days(s_date, e_date)

            self.mgr_tree.insert(
                "",
                tk.END,
                values=(
                    row["id"],
                    row["full_name"],
                    format_date_display(row["start_date"]),
                    format_date_display(row["end_date"]),
                    days,
                ),
            )

    def process_request(self, decision: str):
        selection = self.mgr_tree.selection()
        if not selection:
            messagebox.showinfo("Инфо", "Выберите заявку из списка")
            return

        vacation_id = int(self.mgr_tree.item(selection[0])["values"][0])
        ok, msg = database.process_vacation_request(vacation_id, decision)
        if ok:
            self.refresh_manager_table()
        else:
            messagebox.showerror("Ошибка", msg)
            self.refresh_manager_table()

    # --- HR View ---
    def render_hr_dashboard(self):
        tabs = ttk.Notebook(self.content_frame)
        tabs.pack(fill=tk.BOTH, expand=True)

        tab_reports = ttk.Frame(tabs, style="Main.TFrame")
        tabs.add(tab_reports, text="  Отчеты  ")
        tab_users = ttk.Frame(tabs, style="Main.TFrame")
        tabs.add(tab_users, text="  Сотрудники  ")
        tab_stats = ttk.Frame(tabs, style="Main.TFrame")
        tabs.add(tab_stats, text="  Аналитика  ")

        self.build_hr_reports(tab_reports)
        self.build_hr_users(tab_users)
        self.build_hr_stats(tab_stats)

    def build_hr_reports(self, parent):
        toolbar = ttk.Frame(parent, style="Main.TFrame", padding=(0, 10))
        toolbar.pack(fill=tk.X)

        ttk.Button(toolbar, text="Экспорт в Excel", style="Success.TButton", command=self.export_excel).pack(side=tk.RIGHT)

        cols = ("Сотрудник", "Отдел", "Начало", "Конец", "Статус")
        tree = self.create_treeview(parent, cols)

        for row in database.get_vacations_for_report():
            tree.insert(
                "",
                tk.END,
                values=(
                    row["full_name"],
                    row["dept"],
                    format_date_display(row["start_date"]),
                    format_date_display(row["end_date"]),
                    STATUS_MAP.get(row["status"], row["status"]),
                ),
                tags=(row["status"],),
            )

    def build_hr_users(self, parent):
        toolbar = ttk.Frame(parent, style="Main.TFrame", padding=(0, 10))
        toolbar.pack(fill=tk.X)

        cols = ("ID", "ФИО", "Логин", "Роль", "Отдел", "Должность")
        ttk.Button(toolbar, text="+ Добавить сотрудника", style="Accent.TButton", command=lambda: self.add_user_dialog(tree)).pack(side=tk.LEFT)
        ttk.Button(toolbar, text="Удалить выбранного", style="Danger.TButton", command=lambda: self.delete_user_action(tree)).pack(side=tk.RIGHT)

        tree = self.create_treeview(parent, cols)
        self._refresh_hr_users_table(tree)

    def _refresh_hr_users_table(self, tree):
        for item in tree.get_children():
            tree.delete(item)

        role_labels = {"employee": "Сотрудник", "manager": "Руководитель", "hr": "HR"}
        for user in database.get_all_users_with_details():
            tree.insert(
                "",
                tk.END,
                values=(
                    user["id"],
                    user["full_name"],
                    user["username"],
                    role_labels.get(user["role"], user["role"]),
                    user["dept_name"] or "Без отдела",
                    user["pos_title"] or "—",
                ),
            )

    def add_user_dialog(self, users_tree=None):
        dialog = tk.Toplevel(self.root)
        dialog.title("Новый сотрудник")
        dialog.geometry("460x420")
        dialog.configure(bg="white")
        dialog.transient(self.root)
        dialog.grab_set()

        ttk.Label(dialog, text="Добавление сотрудника", font=FONTS["h3"], background="white", foreground=THEME["primary"]).pack(pady=(20, 10))

        form = ttk.Frame(dialog, padding=20, style="Card.TFrame")
        form.pack(fill=tk.X)

        ttk.Label(form, text="ФИО:", style="CardLabel.TLabel").grid(row=0, column=0, sticky="w", pady=6, padx=6)
        full_name_ent = ttk.Entry(form, width=28, font=FONTS["body"])
        full_name_ent.grid(row=0, column=1, pady=6, padx=6)

        ttk.Label(form, text="Логин:", style="CardLabel.TLabel").grid(row=1, column=0, sticky="w", pady=6, padx=6)
        username_ent = ttk.Entry(form, width=28, font=FONTS["body"])
        username_ent.grid(row=1, column=1, pady=6, padx=6)

        ttk.Label(form, text="Пароль:", style="CardLabel.TLabel").grid(row=2, column=0, sticky="w", pady=6, padx=6)
        password_ent = ttk.Entry(form, width=28, show="*", font=FONTS["body"])
        password_ent.grid(row=2, column=1, pady=6, padx=6)

        ttk.Label(form, text="Роль:", style="CardLabel.TLabel").grid(row=3, column=0, sticky="w", pady=6, padx=6)
        role_cb = ttk.Combobox(form, values=list(ROLE_BY_LABEL.keys()), state="readonly", width=26)
        role_cb.set("Сотрудник")
        role_cb.grid(row=3, column=1, pady=6, padx=6)

        departments = database.get_departments()
        dept_map = {name: did for did, name in departments}
        ttk.Label(form, text="Отдел:", style="CardLabel.TLabel").grid(row=4, column=0, sticky="w", pady=6, padx=6)
        dept_cb = ttk.Combobox(form, values=list(dept_map.keys()), state="readonly", width=26)
        if departments:
            dept_cb.current(0)
        dept_cb.grid(row=4, column=1, pady=6, padx=6)

        positions = database.get_positions()
        pos_map = {title: pid for pid, title in positions}
        ttk.Label(form, text="Должность:", style="CardLabel.TLabel").grid(row=5, column=0, sticky="w", pady=6, padx=6)
        pos_cb = ttk.Combobox(form, values=list(pos_map.keys()), state="readonly", width=26)
        if positions:
            pos_cb.current(0)
        pos_cb.grid(row=5, column=1, pady=6, padx=6)

        def save():
            full_name = full_name_ent.get().strip()
            username = username_ent.get().strip()
            password = password_ent.get()
            if not full_name or not username or not password:
                messagebox.showwarning("Внимание", "Заполните ФИО, логин и пароль")
                return

            role = ROLE_BY_LABEL.get(role_cb.get(), "employee")
            dept_id = dept_map.get(dept_cb.get())
            pos_id = pos_map.get(pos_cb.get())

            if database.create_user(username, password, role, full_name, dept_id, pos_id):
                messagebox.showinfo("Успех", "Сотрудник добавлен")
                dialog.destroy()
                if users_tree is not None:
                    self._refresh_hr_users_table(users_tree)
            else:
                messagebox.showerror("Ошибка", "Пользователь с таким логином уже существует")

        ttk.Button(dialog, text="Сохранить", style="Success.TButton", command=save).pack(pady=15)

    def delete_user_action(self, tree):
        sel = tree.selection()
        if not sel:
            return

        uid = int(tree.item(sel[0])["values"][0])
        if self.current_user and uid == self.current_user["id"]:
            messagebox.showwarning("Внимание", "Нельзя удалить текущую учетную запись")
            return

        if messagebox.askyesno("Подтверждение", "Удалить сотрудника и все его данные?"):
            database.delete_user(uid)
            tree.delete(sel[0])

    def build_hr_stats(self, parent):
        rows = database.get_approved_vacations_by_department()
        if not rows:
            ttk.Label(parent, text="Нет данных для статистики", style="SubHeader.TLabel").pack(pady=20)
            return

        df = pd.DataFrame(rows, columns=["name", "count"])
        self._close_stats_figure()
        fig, ax = plt.subplots(figsize=(8, 6), dpi=100)
        self._stats_fig = fig
        df.plot(kind="bar", x="name", y="count", ax=ax, color=THEME["accent"], legend=False)

        ax.set_title("Одобренные отпуска по отделам", fontsize=12)
        ax.set_xlabel("Отдел")
        ax.set_ylabel("Количество")
        fig.subplots_adjust(bottom=0.25)
        ax.tick_params(axis="x", rotation=45)

        canvas = FigureCanvasTkAgg(fig, master=parent)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=20, pady=20)

    def export_excel(self):
        default_name = f"report_{datetime.now().strftime('%Y%m%d')}.xlsx"
        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            initialfile=default_name,
            filetypes=[("Excel", "*.xlsx")],
        )
        if not filename:
            return

        try:
            rows = database.get_vacations_for_report()
            records = [
                {
                    "Сотрудник": database.neutralize_formula(row["full_name"]),
                    "Отдел": database.neutralize_formula(row["dept"]),
                    "Начало": row["start_date"],
                    "Конец": row["end_date"],
                    "Статус": STATUS_MAP.get(row["status"], row["status"]),
                    "Комментарий": database.neutralize_formula(row["comment"]),
                }
                for row in rows
            ]
            df = pd.DataFrame(
                records,
                columns=["Сотрудник", "Отдел", "Начало", "Конец", "Статус", "Комментарий"],
            )
            df.to_excel(filename, index=False)
            messagebox.showinfo("Успех", f"Отчет сохранен: {filename}")
        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка экспорта: {e}")

    def create_treeview(self, parent, columns):
        tree = ttk.Treeview(parent, columns=columns, show="headings", style="Treeview")
        for col in columns:
            tree.heading(col, text=col)
            tree.column(col, width=120)

        tree.tag_configure("approved", foreground=THEME["success"])
        tree.tag_configure("rejected", foreground=THEME["danger"])
        tree.tag_configure("pending", foreground="#d35400")

        scrollbar = ttk.Scrollbar(parent, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscroll=scrollbar.set)

        tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        return tree


if __name__ == "__main__":
    root = tk.Tk()
    app = VacationApp(root)
    root.mainloop()
