"""Start Screen / Backstage for SolidSheets (desktop and mobile)."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from solidsheets import display_version
from solidsheets.core.cell import cell_from_raw
from solidsheets.core.document import Document
from solidsheets.core.formatting import CellFormat
from solidsheets.core.settings import AppSettings
from solidsheets.core.sheet import Sheet
from solidsheets.ui.about_help import _THIRD_PARTY_LIBS, _find_repo_file, _read_legal_text
from solidsheets.ui.backstage_print import BackstagePrintPage
from solidsheets.ui.backstage_recover import BackstageRecoverPage
from solidsheets.ui.icons import line_icon
from solidsheets.ui.settings_view import SettingsView
from solidsheets.ui.theme import LIGHT, ThemeTokens
from solidsheets.ui.toggle_switch import MaterialSwitch
from solidsheets.ui.touch_scroll import install_touch_scroll

_ICON_BASE_PIXMAP: QPixmap | None = None
_ICON_SCALED_CACHE: dict[tuple[int, str], QPixmap] = {}
_LICENSE_CACHE: str | None = None
_TEMPLATE_DOC_PREVIEW_CACHE: dict[str, list[list[str]]] = {}


@dataclass(frozen=True, slots=True)
class WorkbookTemplate:
    """Built-in starter workbook definition."""

    id: str
    title_key: str
    title_fallback: str
    desc_key: str
    desc_fallback: str


WORKBOOK_TEMPLATES: tuple[WorkbookTemplate, ...] = (
    WorkbookTemplate("blank", "tpl_blank_title", "Blank Workbook", "tpl_blank_desc", "Start with an empty spreadsheet."),
    WorkbookTemplate("budget", "tpl_budget_title", "Monthly Budget", "tpl_budget_desc", "Income, expenses, and automatic balance."),
    WorkbookTemplate("expenses", "tpl_expenses_title", "Expense Tracker", "tpl_expenses_desc", "Log purchases by date, category, and amount."),
    WorkbookTemplate("schedule", "tpl_schedule_title", "Project Schedule", "tpl_schedule_desc", "Tasks, owners, status, and due dates."),
    WorkbookTemplate("stats", "tpl_stats_title", "Data & Statistics", "tpl_stats_desc", "Sample dataset with summary formulas."),
    WorkbookTemplate("invoice", "tpl_invoice_title", "Invoice & Billing", "tpl_invoice_desc", "Line items, quantities, rates, and totals."),
    WorkbookTemplate("sales", "tpl_sales_title", "Sales Pipeline", "tpl_sales_desc", "Track deals, probabilities, and weighted values."),
    WorkbookTemplate("inventory", "tpl_inventory_title", "Inventory Tracker", "tpl_inventory_desc", "Stock levels, reorder points, and item value."),
    WorkbookTemplate("payroll", "tpl_payroll_title", "Payroll Register", "tpl_payroll_desc", "Hours, rates, tax, and net pay."),
    WorkbookTemplate("cashflow", "tpl_cashflow_title", "Cash Flow Forecast", "tpl_cashflow_desc", "Monthly opening balance, income, and closing cash."),
    WorkbookTemplate("savings", "tpl_savings_title", "Savings Planner", "tpl_savings_desc", "Track goals, contributions, and projected months."),
    WorkbookTemplate("debt", "tpl_debt_title", "Debt Payoff Tracker", "tpl_debt_desc", "Compare balances, rates, payments, and payoff time."),
    WorkbookTemplate("loan", "tpl_loan_title", "Loan Amortization", "tpl_loan_desc", "Payment schedule with interest and principal."),
    WorkbookTemplate("timesheet", "tpl_timesheet_title", "Weekly Timesheet", "tpl_timesheet_desc", "Log daily project hours and billable totals."),
    WorkbookTemplate("mileage", "tpl_mileage_title", "Mileage Log", "tpl_mileage_desc", "Record trips, distances, and reimbursements."),
    WorkbookTemplate("habit", "tpl_habit_title", "Habit Tracker", "tpl_habit_desc", "Weekly habit grid with completion counts."),
    WorkbookTemplate("fitness", "tpl_fitness_title", "Workout Log", "tpl_fitness_desc", "Exercises, sets, reps, and training volume."),
    WorkbookTemplate("meal_plan", "tpl_meal_plan_title", "Weekly Meal Planner", "tpl_meal_plan_desc", "Plan breakfast, lunch, dinner, and snacks."),
    WorkbookTemplate("grocery", "tpl_grocery_title", "Grocery List", "tpl_grocery_desc", "Shopping list with quantities and estimated totals."),
    WorkbookTemplate("travel", "tpl_travel_title", "Travel Budget", "tpl_travel_desc", "Estimated versus actual trip costs."),
    WorkbookTemplate("event", "tpl_event_title", "Event Planner", "tpl_event_desc", "Tasks, owners, budgets, payments, and balances."),
    WorkbookTemplate("gradebook", "tpl_gradebook_title", "Gradebook", "tpl_gradebook_desc", "Weighted student scores with class statistics."),
    WorkbookTemplate("study", "tpl_study_title", "Study Planner", "tpl_study_desc", "Topics, target hours, and progress tracking."),
    WorkbookTemplate("reading", "tpl_reading_title", "Reading List", "tpl_reading_desc", "Books, pages read, and completion progress."),
    WorkbookTemplate("contacts", "tpl_contacts_title", "Contact Directory", "tpl_contacts_desc", "Names, companies, roles, and follow-up dates."),
    WorkbookTemplate("crm", "tpl_crm_title", "Client Pipeline", "tpl_crm_desc", "Client stages, deal values, and weighted forecast."),
    WorkbookTemplate("campaign", "tpl_campaign_title", "Marketing Campaigns", "tpl_campaign_desc", "Spend, reach, clicks, CTR, and cost per click."),
    WorkbookTemplate("kpi", "tpl_kpi_title", "KPI Dashboard", "tpl_kpi_desc", "Targets, actuals, variance, and achievement."),
    WorkbookTemplate("attendance", "tpl_attendance_title", "Attendance Tracker", "tpl_attendance_desc", "Classes, attendance totals, and attendance rate."),
    WorkbookTemplate("renovation", "tpl_renovation_title", "Renovation Budget", "tpl_renovation_desc", "Room budgets, quotes, deposits, and remaining costs."),
)

_TITLES = {tpl.id: tpl.title_fallback for tpl in WORKBOOK_TEMPLATES}

# (sheet name, title, subtitle, headers, rows, widths, numeric/currency/percent/date cols, total cols, summary)
_TEMPLATE_SPECS: dict[str, dict[str, object]] = {
    "budget": {
        "sheet": "Budget",
        "title": "Monthly Budget",
        "subtitle": "Plan income and expenses, then compare the difference.",
        "headers": ("Category", "Planned", "Actual", "Difference", "Notes"),
        "rows": (
            ("Housing", "1200", "1200", "=B{r}-C{r}", "Rent"),
            ("Groceries", "450", "410", "=B{r}-C{r}", "Weekly shop"),
            ("Utilities", "180", "165", "=B{r}-C{r}", "Power & water"),
            ("Transport", "150", "140", "=B{r}-C{r}", "Commute"),
            ("Insurance", "95", "95", "=B{r}-C{r}", "Monthly policy"),
            ("Savings", "300", "300", "=B{r}-C{r}", "Emergency fund"),
        ),
        "widths": (150, 110, 110, 110, 190),
        "currency": (1, 2, 3),
        "total": (1, 2, 3),
        "summary": (
            ("Categories", "=COUNTA(A{first}:A{last})"),
            ("Average planned", "=AVERAGE(B{first}:B{last})"),
            ("Largest actual", "=MAX(C{first}:C{last})"),
        ),
        "show_title": False,
    },
    "expenses": {
        "sheet": "Expenses",
        "title": "Expense Tracker",
        "subtitle": "Log purchases by date, category, and amount.",
        "headers": ("Date", "Item", "Category", "Amount", "Notes"),
        "rows": (
            ("2026-12-01", "Coffee & snacks", "Food", "12.50", "Team meeting"),
            ("2026-12-02", "City transit pass", "Transport", "45.00", "Monthly pass"),
            ("2026-12-03", "Notebook & pens", "Office", "18.90", "Supplies"),
            ("2026-12-04", "Lunch", "Food", "14.25", "Client visit"),
            ("2026-12-05", "Cloud storage", "Software", "9.99", "Monthly plan"),
        ),
        "widths": (115, 190, 120, 110, 200),
        "currency": (3,),
        "date": (0,),
        "total": (3,),
        "summary": (
            ("Entries", "=COUNT(D{first}:D{last})"),
            ("Average purchase", "=AVERAGE(D{first}:D{last})"),
            ("Largest purchase", "=MAX(D{first}:D{last})"),
        ),
        "show_title": False,
    },
    "schedule": {
        "sheet": "Schedule",
        "title": "Project Schedule",
        "subtitle": "Tasks, owners, status, and due dates.",
        "headers": ("Task", "Owner", "Status", "Start", "Due", "Progress"),
        "rows": (
            ("Scope requirements", "Team", "Done", "2026-12-01", "2026-12-03", "1.0"),
            ("Prepare data sheet", "Analyst", "In Progress", "2026-12-04", "2026-12-08", "0.65"),
            ("Review & export PDF", "Lead", "Pending", "2026-12-09", "2026-12-12", "0.25"),
            ("Stakeholder sign-off", "Team", "Done", "2026-12-13", "2026-12-14", "1.0"),
            ("Launch checklist", "Lead", "Pending", "2026-12-15", "2026-12-18", "0.1"),
        ),
        "widths": (210, 100, 120, 110, 110, 90),
        "date": (3, 4),
        "percent": (5,),
        "total": (),
        "summary": (
            ("Tasks", "=COUNTA(A{first}:A{last})"),
            ("Average progress", "=AVERAGE(F{first}:F{last})"),
            ("Completed", "=COUNT(F{first}:F{last})"),
        ),
        "show_title": False,
    },
    "stats": {
        "sheet": "Data",
        "title": "Data & Statistics",
        "subtitle": "Sample dataset with summary formulas.",
        "headers": ("Sample", "Value", "Score", "Metric", "Result"),
        "rows": (
            ("Item 1", "12", "0.60", "Count", "=COUNT(B{first}:B{last})"),
            ("Item 2", "18", "0.68", "Sum", "=SUM(B{first}:B{last})"),
            ("Item 3", "15", "0.74", "Average", "=AVERAGE(B{first}:B{last})"),
            ("Item 4", "22", "0.82", "Minimum", "=MIN(B{first}:B{last})"),
            ("Item 5", "19", "0.71", "Maximum", "=MAX(B{first}:B{last})"),
            ("Item 6", "25", "0.88", "Std dev", "=ROUND(STDEV(B{first}:B{last}),2)"),
            ("Item 7", "21", "0.79", "", ""),
        ),
        "widths": (130, 100, 100, 120, 130),
        "percent": (2,),
        "numeric": (1, 2),
        "total": (1,),
        "summary": (),
        "show_title": False,
    },
    "invoice": {
        "sheet": "Invoice",
        "title": "Invoice & Billing",
        "subtitle": "Invoice #INV-2026-014  |  Due 2026-12-30",
        "headers": ("Description", "Quantity", "Rate", "Amount", "Tax", "Total"),
        "rows": (
            ("Design consultation", "8", "95", "=B{r}*C{r}", "=ROUND(D{r}*0.08,2)", "=D{r}+E{r}"),
            ("Layout system", "1", "1200", "=B{r}*C{r}", "=ROUND(D{r}*0.08,2)", "=D{r}+E{r}"),
            ("Editorial review", "4", "110", "=B{r}*C{r}", "=ROUND(D{r}*0.08,2)", "=D{r}+E{r}"),
            ("Print production", "2", "340", "=B{r}*C{r}", "=ROUND(D{r}*0.08,2)", "=D{r}+E{r}"),
            ("Launch support", "6", "85", "=B{r}*C{r}", "=ROUND(D{r}*0.08,2)", "=D{r}+E{r}"),
        ),
        "widths": (220, 95, 100, 120, 100, 120),
        "currency": (2, 3, 4, 5),
        "numeric": (1, 2, 3, 4, 5),
        "total": (3, 4, 5),
        "summary": (
            ("Line items", "=COUNT(D{first}:D{last})"),
            ("Average line", "=AVERAGE(F{first}:F{last})"),
            ("Largest line", "=MAX(F{first}:F{last})"),
        ),
    },
    "sales": {
        "sheet": "Pipeline",
        "title": "Sales Pipeline",
        "subtitle": "Active opportunities weighted by probability.",
        "headers": ("Deal", "Owner", "Stage", "Value", "Probability", "Weighted"),
        "rows": (
            ("Alpine", "Alex", "Proposal", "48000", "0.65", "=ROUND(D{r}*E{r},2)"),
            ("Boreal", "Jordan", "Discovery", "32500", "0.35", "=ROUND(D{r}*E{r},2)"),
            ("Cinder", "Alex", "Negotiation", "61000", "0.80", "=ROUND(D{r}*E{r},2)"),
            ("Dune", "Casey", "Qualified", "27500", "0.50", "=ROUND(D{r}*E{r},2)"),
            ("Estuary", "Jordan", "Closed Won", "54000", "1.0", "=ROUND(D{r}*E{r},2)"),
            ("Fjord", "Casey", "Discovery", "39000", "0.25", "=ROUND(D{r}*E{r},2)"),
        ),
        "widths": (180, 100, 130, 115, 120, 130),
        "currency": (3, 5),
        "percent": (4,),
        "total": (3, 5),
        "summary": (("Opportunities", "=COUNTA(A{first}:A{last})"), ("Average deal", "=AVERAGE(D{first}:D{last})")),
    },
    "inventory": {
        "sheet": "Inventory",
        "title": "Inventory Tracker",
        "subtitle": "Stock on hand, reorder levels, and inventory value.",
        "headers": ("SKU", "Item", "Category", "On Hand", "Reorder Level", "Unit Cost", "Value"),
        "rows": (
            ("SW-100", "Notebook", "Office", "42", "15", "4.50", "=ROUND(D{r}*F{r},2)"),
            ("SW-101", "Desk lamp", "Lighting", "12", "8", "28.00", "=ROUND(D{r}*F{r},2)"),
            ("SW-102", "USB-C cable", "Accessories", "25", "10", "9.50", "=ROUND(D{r}*F{r},2)"),
            ("SW-103", "Keyboard", "Electronics", "7", "5", "46.00", "=ROUND(D{r}*F{r},2)"),
            ("SW-104", "Shipping box", "Packing", "110", "40", "1.25", "=ROUND(D{r}*F{r},2)"),
            ("SW-105", "Label roll", "Packing", "60", "20", "6.20", "=ROUND(D{r}*F{r},2)"),
        ),
        "widths": (100, 160, 130, 90, 125, 110, 120),
        "currency": (5, 6),
        "numeric": (3, 4, 5, 6),
        "total": (3, 6),
        "summary": (("SKUs", "=COUNTA(A{first}:A{last})"), ("Average unit cost", "=AVERAGE(F{first}:F{last})")),
    },
    "payroll": {
        "sheet": "Payroll",
        "title": "Payroll Register",
        "subtitle": "Pay period 2026-12-01 to 2026-12-15.",
        "headers": ("Employee", "Role", "Hours", "Rate", "Gross", "Tax", "Net"),
        "rows": (
            ("Alex Morgan", "Designer", "80", "38", "=ROUND(C{r}*D{r},2)", "=ROUND(E{r}*0.18,2)", "=E{r}-F{r}"),
            ("Jordan Lee", "Engineer", "84", "46", "=ROUND(C{r}*D{r},2)", "=ROUND(E{r}*0.22,2)", "=E{r}-F{r}"),
            ("Casey Chen", "Analyst", "76", "34", "=ROUND(C{r}*D{r},2)", "=ROUND(E{r}*0.16,2)", "=E{r}-F{r}"),
            ("Riley Brooks", "Writer", "72", "31", "=ROUND(C{r}*D{r},2)", "=ROUND(E{r}*0.15,2)", "=E{r}-F{r}"),
            ("Taylor Reed", "Support", "78", "29", "=ROUND(C{r}*D{r},2)", "=ROUND(E{r}*0.14,2)", "=E{r}-F{r}"),
        ),
        "widths": (160, 120, 85, 90, 115, 100, 115),
        "currency": (3, 4, 5, 6),
        "numeric": (2, 3, 4, 5, 6),
        "total": (2, 4, 5, 6),
        "summary": (("Employees", "=COUNTA(A{first}:A{last})"), ("Average hours", "=AVERAGE(C{first}:C{last})")),
    },
    "cashflow": {
        "sheet": "Cash Flow",
        "title": "Cash Flow Forecast",
        "subtitle": "Twelve-month opening balance, income, expenses, and closing cash.",
        "headers": ("Month", "Opening", "Income", "Expenses", "Net", "Closing"),
        "rows": (
            ("Jan", "12000", "8500", "6200", "=C{r}-D{r}", "=B{r}+E{r}"),
            ("Feb", "=F{prev}", "9000", "6400", "=C{r}-D{r}", "=B{r}+E{r}"),
            ("Mar", "=F{prev}", "8700", "7100", "=C{r}-D{r}", "=B{r}+E{r}"),
            ("Apr", "=F{prev}", "9500", "6800", "=C{r}-D{r}", "=B{r}+E{r}"),
            ("May", "=F{prev}", "10200", "7300", "=C{r}-D{r}", "=B{r}+E{r}"),
            ("Jun", "=F{prev}", "11000", "7600", "=C{r}-D{r}", "=B{r}+E{r}"),
        ),
        "widths": (100, 120, 115, 115, 110, 120),
        "currency": (1, 2, 3, 4, 5),
        "total": (2, 3, 4),
        "summary": (("Months", "=COUNTA(A{first}:A{last})"), ("Average net", "=AVERAGE(E{first}:E{last})")),
    },
    "savings": {
        "sheet": "Savings",
        "title": "Savings Planner",
        "subtitle": "Track progress toward each goal and monthly contribution.",
        "headers": ("Goal", "Target", "Saved", "Monthly", "Remaining", "Progress"),
        "rows": (
            ("Emergency fund", "15000", "6400", "450", "=B{r}-C{r}", "=ROUND(C{r}/B{r},2)"),
            ("New laptop", "2200", "950", "180", "=B{r}-C{r}", "=ROUND(C{r}/B{r},2)"),
            ("Vacation", "4800", "2100", "260", "=B{r}-C{r}", "=ROUND(C{r}/B{r},2)"),
            ("Home office", "1800", "600", "150", "=B{r}-C{r}", "=ROUND(C{r}/B{r},2)"),
            ("Training", "1200", "800", "100", "=B{r}-C{r}", "=ROUND(C{r}/B{r},2)"),
        ),
        "widths": (170, 115, 115, 105, 120, 105),
        "currency": (1, 2, 3, 4),
        "percent": (5,),
        "total": (1, 2, 3, 4),
        "summary": (("Goals", "=COUNTA(A{first}:A{last})"), ("Average progress", "=AVERAGE(F{first}:F{last})")),
    },
    "debt": {
        "sheet": "Debt Payoff",
        "title": "Debt Payoff Tracker",
        "subtitle": "Prioritize balances by rate and monthly payment.",
        "headers": ("Creditor", "Balance", "Rate", "Minimum", "Payment", "Months"),
        "rows": (
            ("Credit card", "4200", "0.24", "150", "260", "=ROUND(B{r}/E{r},1)"),
            ("Car loan", "9800", "0.08", "240", "320", "=ROUND(B{r}/E{r},1)"),
            ("Student loan", "14500", "0.06", "210", "350", "=ROUND(B{r}/E{r},1)"),
            ("Store card", "1600", "0.22", "75", "140", "=ROUND(B{r}/E{r},1)"),
            ("Personal loan", "6400", "0.12", "180", "250", "=ROUND(B{r}/E{r},1)"),
        ),
        "widths": (155, 115, 95, 105, 110, 90),
        "currency": (1, 3, 4),
        "percent": (2,),
        "total": (1, 3, 4),
        "summary": (("Debts", "=COUNTA(A{first}:A{last})"), ("Average balance", "=AVERAGE(B{first}:B{last})")),
    },
    "loan": {
        "sheet": "Amortization",
        "title": "Loan Amortization",
        "subtitle": "Sample loan: 12,000 principal at 6% annual rate.",
        "headers": ("Period", "Opening", "Payment", "Interest", "Principal", "Closing"),
        "rows": (
            ("1", "12000", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
            ("2", "=F{prev}", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
            ("3", "=F{prev}", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
            ("4", "=F{prev}", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
            ("5", "=F{prev}", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
            ("6", "=F{prev}", "220", "=ROUND(B{r}*0.06/12,2)", "=C{r}-D{r}", "=B{r}-E{r}"),
        ),
        "widths": (85, 120, 110, 100, 110, 120),
        "currency": (1, 2, 3, 4, 5),
        "total": (2, 3, 4),
        "summary": (("Payments", "=COUNT(C{first}:C{last})"), ("Average interest", "=AVERAGE(D{first}:D{last})")),
    },
    "timesheet": {
        "sheet": "Timesheet",
        "title": "Weekly Timesheet",
        "subtitle": "Week of 2026-12-07  |  Billable hours by project.",
        "headers": ("Day", "Date", "Project", "Hours", "Rate", "Total"),
        "rows": (
            ("Monday", "2026-12-07", "Client portal", "6.5", "55", "=ROUND(D{r}*E{r},2)"),
            ("Tuesday", "2026-12-08", "Client portal", "7", "55", "=ROUND(D{r}*E{r},2)"),
            ("Wednesday", "2026-12-09", "Design review", "5.5", "60", "=ROUND(D{r}*E{r},2)"),
            ("Thursday", "2026-12-10", "Development", "8", "65", "=ROUND(D{r}*E{r},2)"),
            ("Friday", "2026-12-11", "Documentation", "4", "50", "=ROUND(D{r}*E{r},2)"),
        ),
        "widths": (110, 115, 180, 95, 100, 120),
        "currency": (4, 5),
        "date": (1,),
        "numeric": (3, 4, 5),
        "total": (3, 5),
        "summary": (("Entries", "=COUNTA(A{first}:A{last})"), ("Average hours", "=AVERAGE(D{first}:D{last})")),
    },
    "mileage": {
        "sheet": "Mileage",
        "title": "Mileage Log",
        "subtitle": "Business travel distance and reimbursement.",
        "headers": ("Date", "Purpose", "From", "To", "Distance", "Rate", "Reimbursement"),
        "rows": (
            ("2026-12-01", "Client meeting", "Office", "Alpine Park", "18.5", "0.67", "=ROUND(E{r}*F{r},2)"),
            ("2026-12-02", "Site survey", "Office", "Harbor Park", "24.0", "0.67", "=ROUND(E{r}*F{r},2)"),
            ("2026-12-04", "Supplier visit", "Office", "Westfield", "32.2", "0.67", "=ROUND(E{r}*F{r},2)"),
            ("2026-12-05", "Delivery", "Warehouse", "Downtown", "14.8", "0.67", "=ROUND(E{r}*F{r},2)"),
        ),
        "widths": (115, 150, 120, 120, 95, 85, 130),
        "currency": (5, 6),
        "date": (0,),
        "numeric": (4, 5, 6),
        "total": (4, 6),
        "summary": (("Trips", "=COUNTA(A{first}:A{last})"), ("Average distance", "=AVERAGE(E{first}:E{last})")),
    },
    "habit": {
        "sheet": "Habits",
        "title": "Habit Tracker",
        "subtitle": "Mark completed days with x; totals count active days.",
        "headers": ("Habit", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun", "Done"),
        "rows": (
            ("Drink water", "x", "x", "x", "x", "x", "", "x", "=COUNTA(B{r}:H{r})"),
            ("Walk 30 min", "x", "", "x", "x", "", "x", "x", "=COUNTA(B{r}:H{r})"),
            ("Read", "x", "x", "", "x", "x", "x", "", "=COUNTA(B{r}:H{r})"),
            ("Stretch", "x", "x", "x", "", "x", "x", "x", "=COUNTA(B{r}:H{r})"),
            ("Journal", "x", "", "x", "x", "x", "x", "x", "=COUNTA(B{r}:H{r})"),
        ),
        "widths": (150, 60, 60, 60, 60, 60, 60, 60, 85),
        "numeric": (8,),
        "total": (8,),
        "summary": (("Habits", "=COUNTA(A{first}:A{last})"), ("Average days", "=AVERAGE(I{first}:I{last})")),
    },
    "fitness": {
        "sheet": "Workout",
        "title": "Workout Log",
        "subtitle": "Track strength sessions and training volume.",
        "headers": ("Exercise", "Sets", "Reps", "Weight", "Volume", "Notes"),
        "rows": (
            ("Squat", "4", "8", "60", "=B{r}*C{r}*D{r}", "Focus on depth"),
            ("Bench press", "4", "8", "45", "=B{r}*C{r}*D{r}", "Controlled tempo"),
            ("Row", "4", "10", "35", "=B{r}*C{r}*D{r}", "Pause at chest"),
            ("Overhead press", "3", "10", "25", "=B{r}*C{r}*D{r}", "Core braced"),
            ("Deadlift", "3", "6", "80", "=B{r}*C{r}*D{r}", "Reset each rep"),
        ),
        "widths": (170, 75, 75, 90, 105, 190),
        "numeric": (1, 2, 3, 4),
        "total": (4,),
        "summary": (("Exercises", "=COUNTA(A{first}:A{last})"), ("Average volume", "=AVERAGE(E{first}:E{last})")),
    },
    "meal_plan": {
        "sheet": "Meal Plan",
        "title": "Weekly Meal Planner",
        "subtitle": "Plan breakfast, lunch, dinner, and snacks for the week.",
        "headers": ("Day", "Breakfast", "Lunch", "Dinner", "Snacks"),
        "rows": (
            ("Monday", "Oats & berries", "Chicken wrap", "Salmon & rice", "Apple"),
            ("Tuesday", "Yogurt & granola", "Lentil soup", "Stir-fry", "Almonds"),
            ("Wednesday", "Eggs & toast", "Quinoa bowl", "Pasta primavera", "Orange"),
            ("Thursday", "Smoothie", "Tuna salad", "Chicken curry", "Carrots"),
            ("Friday", "Pancakes", "Vegetable soup", "Homemade pizza", "Popcorn"),
            ("Saturday", "Avocado toast", "Couscous salad", "Grilled fish", "Berries"),
            ("Sunday", "Omelette", "Roast vegetables", "Family dinner", "Yogurt"),
        ),
        "widths": (105, 170, 170, 170, 110),
        "numeric": (),
        "total": (),
        "summary": (("Planned days", "=COUNTA(A{first}:A{last})"),),
    },
    "grocery": {
        "sheet": "Grocery List",
        "title": "Grocery List",
        "subtitle": "Estimated shopping list with quantities and totals.",
        "headers": ("Item", "Category", "Quantity", "Unit Price", "Total", "Store"),
        "rows": (
            ("Milk", "Dairy", "2", "1.40", "=C{r}*D{r}", "Market"),
            ("Bread", "Bakery", "1", "2.30", "=C{r}*D{r}", "Bakery"),
            ("Tomatoes", "Produce", "6", "0.65", "=C{r}*D{r}", "Market"),
            ("Olive oil", "Pantry", "1", "8.90", "=C{r}*D{r}", "Market"),
            ("Chicken", "Meat", "2", "5.80", "=C{r}*D{r}", "Butcher"),
            ("Rice", "Pantry", "2", "2.10", "=C{r}*D{r}", "Market"),
        ),
        "widths": (155, 120, 95, 100, 110, 120),
        "currency": (3, 4),
        "numeric": (2, 3, 4),
        "total": (4,),
        "summary": (("Items", "=COUNTA(A{first}:A{last})"), ("Average price", "=AVERAGE(D{first}:D{last})")),
    },
    "travel": {
        "sheet": "Travel Budget",
        "title": "Travel Budget",
        "subtitle": "Trip estimate versus actual spending.",
        "headers": ("Category", "Estimated", "Actual", "Difference", "Notes"),
        "rows": (
            ("Flights", "420", "455", "=B{r}-C{r}", "Round trip"),
            ("Hotel", "560", "540", "=B{r}-C{r}", "3 nights"),
            ("Transport", "140", "125", "=B{r}-C{r}", "Rail pass"),
            ("Food", "240", "268", "=B{r}-C{r}", "Daily meals"),
            ("Activities", "180", "150", "=B{r}-C{r}", "Museum pass"),
        ),
        "widths": (145, 115, 110, 115, 190),
        "currency": (1, 2, 3),
        "total": (1, 2, 3),
        "summary": (("Categories", "=COUNTA(A{first}:A{last})"), ("Average actual", "=AVERAGE(C{first}:C{last})")),
    },
    "event": {
        "sheet": "Event Plan",
        "title": "Event Planner",
        "subtitle": "Coordinate tasks, owners, budgets, and payments.",
        "headers": ("Task", "Owner", "Due", "Budget", "Paid", "Balance", "Status"),
        "rows": (
            ("Venue booking", "Alex", "2026-12-05", "1200", "600", "=D{r}-E{r}", "In Progress"),
            ("Catering", "Jordan", "2026-12-12", "900", "0", "=D{r}-E{r}", "Pending"),
            ("Audio & lights", "Casey", "2026-12-14", "650", "325", "=D{r}-E{r}", "In Progress"),
            ("Print materials", "Riley", "2026-12-16", "300", "300", "=D{r}-E{r}", "Done"),
            ("Guest gifts", "Alex", "2026-12-18", "220", "0", "=D{r}-E{r}", "Pending"),
        ),
        "widths": (165, 100, 115, 105, 100, 105, 125),
        "currency": (3, 4, 5),
        "date": (2,),
        "total": (3, 4, 5),
        "summary": (("Tasks", "=COUNTA(A{first}:A{last})"), ("Average budget", "=AVERAGE(D{first}:D{last})")),
    },
    "gradebook": {
        "sheet": "Grades",
        "title": "Gradebook",
        "subtitle": "Weighted scores: homework 20%, quiz 20%, midterm 25%, final 35%.",
        "headers": ("Student", "Homework", "Quiz", "Midterm", "Final", "Overall"),
        "rows": (
            ("Alex Morgan", "92", "88", "90", "94", "=ROUND(B{r}*0.2+C{r}*0.2+D{r}*0.25+E{r}*0.35,1)"),
            ("Jordan Lee", "84", "79", "86", "81", "=ROUND(B{r}*0.2+C{r}*0.2+D{r}*0.25+E{r}*0.35,1)"),
            ("Casey Chen", "78", "85", "80", "88", "=ROUND(B{r}*0.2+C{r}*0.2+D{r}*0.25+E{r}*0.35,1)"),
            ("Riley Brooks", "95", "93", "91", "96", "=ROUND(B{r}*0.2+C{r}*0.2+D{r}*0.25+E{r}*0.35,1)"),
            ("Taylor Reed", "70", "74", "69", "77", "=ROUND(B{r}*0.2+C{r}*0.2+D{r}*0.25+E{r}*0.35,1)"),
        ),
        "widths": (170, 115, 95, 100, 95, 100),
        "numeric": (1, 2, 3, 4, 5),
        "total": (),
        "summary": (
            ("Students", "=COUNTA(A{first}:A{last})"),
            ("Class average", "=AVERAGE(F{first}:F{last})"),
            ("Highest overall", "=MAX(F{first}:F{last})"),
        ),
    },
    "study": {
        "sheet": "Study Plan",
        "title": "Study Planner",
        "subtitle": "Plan target hours and track progress by topic.",
        "headers": ("Topic", "Target Hours", "Hours Done", "Progress", "Next Review", "Notes"),
        "rows": (
            ("Algebra", "8", "5", "=ROUND(C{r}/B{r},2)", "2026-12-10", "Practice sets"),
            ("Physics", "10", "6", "=ROUND(C{r}/B{r},2)", "2026-12-11", "Chapter 4"),
            ("History", "6", "4", "=ROUND(C{r}/B{r},2)", "2026-12-12", "Timeline cards"),
            ("Literature", "5", "5", "=ROUND(C{r}/B{r},2)", "2026-12-13", "Essay draft"),
            ("Chemistry", "7", "3", "=ROUND(C{r}/B{r},2)", "2026-12-14", "Lab notes"),
        ),
        "widths": (150, 120, 115, 100, 125, 180),
        "percent": (3,),
        "date": (4,),
        "numeric": (1, 2, 3),
        "total": (1, 2),
        "summary": (("Topics", "=COUNTA(A{first}:A{last})"), ("Average progress", "=AVERAGE(D{first}:D{last})")),
    },
    "reading": {
        "sheet": "Reading",
        "title": "Reading List",
        "subtitle": "Track books, pages read, and completion progress.",
        "headers": ("Title", "Author", "Pages", "Read", "Progress", "Status"),
        "rows": (
            ("The Pragmatic Programmer", "Hunt & Thomas", "352", "220", "=ROUND(D{r}/C{r},2)", "Reading"),
            ("Clean Architecture", "Robert Martin", "432", "432", "=ROUND(D{r}/C{r},2)", "Finished"),
            ("Designing Data-Intensive Apps", "Martin Kleppmann", "616", "180", "=ROUND(D{r}/C{r},2)", "Reading"),
            ("Atomic Habits", "James Clear", "320", "320", "=ROUND(D{r}/C{r},2)", "Finished"),
            ("The Creative Act", "Rick Rubin", "432", "96", "=ROUND(D{r}/C{r},2)", "Reading"),
        ),
        "widths": (240, 160, 90, 90, 100, 110),
        "percent": (4,),
        "numeric": (2, 3, 4),
        "total": (2, 3),
        "summary": (("Books", "=COUNTA(A{first}:A{last})"), ("Average pages", "=AVERAGE(C{first}:C{last})")),
    },
    "contacts": {
        "sheet": "Contacts",
        "title": "Contact Directory",
        "subtitle": "Key contacts, roles, and next follow-up dates.",
        "headers": ("Name", "Company", "Role", "Phone", "Email", "Follow-up"),
        "rows": (
            ("Alex Morgan", "Alpine", "Product Lead", "555-0101", "alex@example.com", "2026-12-15"),
            ("Jordan Lee", "Boreal", "Engineer", "555-0102", "jordan@example.com", "2026-12-16"),
            ("Casey Chen", "Cinder", "Analyst", "555-0103", "casey@example.com", "2026-12-18"),
            ("Riley Brooks", "Dune", "Writer", "555-0104", "riley@example.com", "2026-12-20"),
            ("Taylor Reed", "Estuary", "Support", "555-0105", "taylor@example.com", "2026-12-22"),
        ),
        "widths": (155, 130, 140, 110, 190, 120),
        "date": (5,),
        "total": (),
        "summary": (("Contacts", "=COUNTA(A{first}:A{last})"),),
    },
    "crm": {
        "sheet": "Clients",
        "title": "Client Pipeline",
        "subtitle": "Track client stages, deal values, and probability.",
        "headers": ("Client", "Contact", "Stage", "Value", "Probability", "Weighted", "Next Step"),
        "rows": (
            ("Alpine", "Alex", "Proposal", "48000", "0.65", "=ROUND(D{r}*E{r},2)", "Follow up"),
            ("Boreal", "Jordan", "Discovery", "32500", "0.35", "=ROUND(D{r}*E{r},2)", "Demo"),
            ("Cinder", "Casey", "Negotiation", "61000", "0.80", "=ROUND(D{r}*E{r},2)", "Contract"),
            ("Dune", "Riley", "Qualified", "27500", "0.50", "=ROUND(D{r}*E{r},2)", "Call"),
            ("Estuary", "Taylor", "Closed Won", "54000", "1.0", "=ROUND(D{r}*E{r},2)", "Onboarding"),
        ),
        "widths": (140, 100, 110, 110, 110, 120, 180),
        "currency": (3, 5),
        "percent": (4,),
        "total": (3, 5),
        "summary": (("Clients", "=COUNTA(A{first}:A{last})"), ("Average value", "=AVERAGE(D{first}:D{last})")),
    },
    "campaign": {
        "sheet": "Campaigns",
        "title": "Marketing Campaigns",
        "subtitle": "Compare reach, clicks, and cost efficiency.",
        "headers": ("Channel", "Budget", "Spend", "Impressions", "Clicks", "CTR", "CPC"),
        "rows": (
            ("Search ads", "2500", "2380", "120000", "3600", "=ROUND(E{r}/D{r},4)", "=ROUND(C{r}/E{r},2)"),
            ("Social", "1800", "1760", "95000", "1900", "=ROUND(E{r}/D{r},4)", "=ROUND(C{r}/E{r},2)"),
            ("Email", "600", "540", "42000", "1260", "=ROUND(E{r}/D{r},4)", "=ROUND(C{r}/E{r},2)"),
            ("Events", "3200", "3050", "18000", "420", "=ROUND(E{r}/D{r},4)", "=ROUND(C{r}/E{r},2)"),
            ("Partners", "1500", "1420", "56000", "980", "=ROUND(E{r}/D{r},4)", "=ROUND(C{r}/E{r},2)"),
        ),
        "widths": (130, 100, 100, 115, 85, 95, 95),
        "currency": (1, 2, 6),
        "percent": (5,),
        "numeric": (1, 2, 3, 4, 5, 6),
        "total": (1, 2, 3, 4),
        "summary": (("Channels", "=COUNTA(A{first}:A{last})"), ("Average CPC", "=AVERAGE(G{first}:G{last})")),
    },
    "kpi": {
        "sheet": "KPIs",
        "title": "KPI Dashboard",
        "subtitle": "Track targets, actuals, variance, and achievement.",
        "headers": ("Metric", "Target", "Actual", "Variance", "Achievement", "Owner"),
        "rows": (
            ("Monthly revenue", "120000", "132500", "=C{r}-B{r}", "=ROUND(C{r}/B{r},2)", "Alex"),
            ("New customers", "250", "286", "=C{r}-B{r}", "=ROUND(C{r}/B{r},2)", "Jordan"),
            ("Retention", "0.92", "0.95", "=C{r}-B{r}", "=ROUND(C{r}/B{r},2)", "Casey"),
            ("Gross margin", "0.58", "0.61", "=C{r}-B{r}", "=ROUND(C{r}/B{r},2)", "Riley"),
            ("Support response", "0.85", "0.89", "=C{r}-B{r}", "=ROUND(C{r}/B{r},2)", "Taylor"),
        ),
        "widths": (175, 110, 110, 110, 120, 110),
        "currency": (1, 2, 3),
        "percent": (4,),
        "total": (),
        "summary": (("KPIs", "=COUNTA(A{first}:A{last})"), ("Average achievement", "=AVERAGE(E{first}:E{last})")),
    },
    "attendance": {
        "sheet": "Attendance",
        "title": "Attendance Tracker",
        "subtitle": "Class attendance totals and attendance rate.",
        "headers": ("Student", "Classes", "Present", "Absent", "Rate"),
        "rows": (
            ("Alex Morgan", "20", "19", "1", "=ROUND(C{r}/B{r},2)"),
            ("Jordan Lee", "20", "18", "2", "=ROUND(C{r}/B{r},2)"),
            ("Casey Chen", "20", "20", "0", "=ROUND(C{r}/B{r},2)"),
            ("Riley Brooks", "20", "17", "3", "=ROUND(C{r}/B{r},2)"),
            ("Taylor Reed", "20", "16", "4", "=ROUND(C{r}/B{r},2)"),
        ),
        "widths": (165, 100, 100, 100, 100),
        "percent": (4,),
        "numeric": (1, 2, 3, 4),
        "total": (1, 2, 3),
        "summary": (("Students", "=COUNTA(A{first}:A{last})"), ("Average rate", "=AVERAGE(E{first}:E{last})")),
    },
    "renovation": {
        "sheet": "Renovation",
        "title": "Renovation Budget",
        "subtitle": "Room-by-room budget, quotes, deposits, and remaining costs.",
        "headers": ("Room", "Item", "Budget", "Quote", "Deposit", "Remaining"),
        "rows": (
            ("Kitchen", "Cabinets", "4800", "4620", "2000", "=D{r}-E{r}"),
            ("Kitchen", "Countertop", "2200", "2350", "800", "=D{r}-E{r}"),
            ("Bathroom", "Tiles", "1400", "1280", "500", "=D{r}-E{r}"),
            ("Living room", "Paint", "650", "620", "0", "=D{r}-E{r}"),
            ("Bedroom", "Wardrobe", "1900", "1750", "700", "=D{r}-E{r}"),
        ),
        "widths": (130, 150, 110, 110, 110, 120),
        "currency": (2, 3, 4, 5),
        "total": (2, 3, 4, 5),
        "summary": (("Items", "=COUNTA(A{first}:A{last})"), ("Average quote", "=AVERAGE(D{first}:D{last})")),
    },
}


def _column_letter(index: int) -> str:
    """Return spreadsheet column letters for a zero-based index."""
    result = ""
    current = index + 1
    while current:
        current, rem = divmod(current - 1, 26)
        result = chr(65 + rem) + result
    return result


def build_template_document(template_id: str) -> Document:
    """Create a real, ready-to-edit Document for a built-in template id."""
    doc = Document()
    sheet: Sheet = doc.active_sheet
    if template_id not in _TEMPLATE_SPECS:
        sheet.name = "Sheet1"
        doc.dirty = False
        return doc

    spec = _TEMPLATE_SPECS[template_id]
    sheet.name = str(spec["sheet"])
    title_fmt = CellFormat(bold=True, fg_color=LIGHT.base, bg_color=LIGHT.accent)
    subtitle_fmt = CellFormat(italic=True, fg_color=LIGHT.subtext)
    header_fmt = CellFormat(bold=True, fg_color=LIGHT.header_text, bg_color=LIGHT.header_bg, align="center")
    section_fmt = CellFormat(bold=True, fg_color=LIGHT.accent, bg_color=LIGHT.selection_bg)
    total_fmt = CellFormat(bold=True, fg_color=LIGHT.text, bg_color=LIGHT.match_bg)
    label_fmt = CellFormat(bold=True)
    band_color = LIGHT.alt_base

    def put(row_idx: int, col_idx: int, value: object, fmt: CellFormat | None = None) -> None:
        cell = cell_from_raw(str(value))
        if fmt is not None:
            cell = replace(cell, fmt=fmt)
        sheet.set(row_idx, col_idx, cell)

    def col_format(col_idx: int, *, bold: bool = False, bg_color: str | None = None) -> CellFormat:
        fmt = CellFormat(bold=bold, bg_color=bg_color)
        if col_idx in currency_cols:
            fmt = fmt.merged(number_format="currency")
        if col_idx in percent_cols:
            fmt = fmt.merged(number_format="percent")
        if col_idx in date_cols:
            fmt = fmt.merged(number_format="date")
        if col_idx in numeric_cols:
            fmt = fmt.merged(align="right")
        return fmt

    headers = tuple(str(v) for v in spec["headers"])
    raw_rows = tuple(tuple(str(v) for v in row) for row in spec["rows"])
    widths = tuple(int(v) for v in spec["widths"])
    numeric_cols = set(spec.get("numeric", ()))
    numeric_cols.update(spec.get("currency", ()))
    numeric_cols.update(spec.get("percent", ()))
    numeric_cols.update(spec.get("date", ()))
    currency_cols = set(spec.get("currency", ()))
    percent_cols = set(spec.get("percent", ()))
    date_cols = set(spec.get("date", ()))
    total_cols = tuple(spec.get("total", ()))
    summary = tuple(spec.get("summary", ()))
    show_title = bool(spec.get("show_title", True))
    sheet.col_widths = {idx: width for idx, width in enumerate(widths)}

    row = 0
    if show_title:
        put(row, 0, str(spec["title"]), title_fmt)
        row += 1
        put(row, 0, str(spec["subtitle"]), subtitle_fmt)
        row += 2
    header_row = row
    for col_idx, header in enumerate(headers):
        put(header_row, col_idx, header, header_fmt)
    row += 1
    first_data = row + 1
    last_data = row + len(raw_rows)
    for data_idx, values in enumerate(raw_rows):
        band = band_color if data_idx % 2 else None
        current_row = row + 1
        for col_idx, value in enumerate(values):
            if "{" in value:
                value = value.format(
                    r=current_row,
                    prev=current_row - 1,
                    first=first_data,
                    last=last_data,
                )
            fmt = col_format(col_idx, bg_color=band)
            put(row, col_idx, value, fmt)
        row += 1

    if total_cols:
        put(row, 0, "Total", total_fmt)
        for col_idx in total_cols:
            if col_idx == 0 or col_idx >= len(headers):
                continue
            letter = _column_letter(col_idx)
            formula = f"=SUM({letter}{first_data}:{letter}{last_data})"
            fmt = col_format(col_idx, bold=True, bg_color=LIGHT.match_bg)
            put(row, col_idx, formula, fmt)
        row += 2
    else:
        row += 1

    if summary:
        put(row, 0, "Summary", section_fmt)
        row += 1
        for label, formula in summary:
            resolved = str(formula).format(first=first_data, last=last_data)
            put(row, 0, label, label_fmt)
            put(row, 1, resolved, CellFormat(align="right"))
            row += 1

    doc.dirty = False
    return doc

_EXPORT_FORMATS: tuple[tuple[str, str, str], ...] = (
    ("xlsx", "export_fmt_xlsx", "export_desc_xlsx"),
    ("csv", "export_fmt_csv", "export_desc_csv"),
    ("ssfs", "export_fmt_ssfs", "export_desc_ssfs"),
    ("json", "export_fmt_json", "export_desc_json"),
    ("md", "export_fmt_md", "export_desc_md"),
    ("pdf", "export_fmt_pdf", "export_desc_pdf"),
)




def _recent_timestamp(path: str, cache: dict[str, str] | None = None) -> str:
    """Return numeric DD-MM-YYYY modified date, optionally memoized per refresh pass."""
    if cache is not None and path in cache:
        return cache[path]
    result = ""
    if path and not path.startswith("content://"):
        try:
            result = datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d-%m-%Y")
        except OSError:
            result = ""
    if cache is not None:
        cache[path] = result
    return result


def _friendly_folder(path: str) -> str:
    if path.startswith("content://"):
        return "Device storage"
    norm = path.replace("\\", "/")
    parts = [p for p in norm.rsplit("/", 1)[0].split("/") if p]
    if len(parts) > 2:
        return ".../" + "/".join(parts[-2:])
    return "/".join(parts) or path


def _app_icon_pixmap(size: int, tokens: ThemeTokens = LIGHT) -> QPixmap:
    """Cached app icon decoder - reads PNG from disk at most once per process."""
    global _ICON_BASE_PIXMAP
    key = (size, tokens.accent)
    if key in _ICON_SCALED_CACHE:
        return _ICON_SCALED_CACHE[key]
    if _ICON_BASE_PIXMAP is None:
        pkg_icon = Path(__file__).resolve().parents[1] / "assets" / "icons" / "solidsheets.png"
        icon_file = pkg_icon if pkg_icon.is_file() else _find_repo_file(os.path.join("assets", "icons", "solidsheets.png"))
        if icon_file is not None:
            pix = QPixmap(str(icon_file))
            if not pix.isNull():
                _ICON_BASE_PIXMAP = pix
    if _ICON_BASE_PIXMAP is not None:
        scaled = _ICON_BASE_PIXMAP.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        _ICON_SCALED_CACHE[key] = scaled
        return scaled
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(QColor(tokens.accent))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawRoundedRect(0, 0, size, size, size * 0.22, size * 0.22)
    painter.setPen(QColor(255, 255, 255))
    font = painter.font()
    font.setPixelSize(max(10, int(size * 0.44)))
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pix.rect(), int(Qt.AlignmentFlag.AlignCenter), "SS")
    painter.end()
    _ICON_SCALED_CACHE[key] = pix
    return pix


def _load_license_text() -> str:
    global _LICENSE_CACHE
    if _LICENSE_CACHE is None:
        _LICENSE_CACHE = _read_legal_text()
    return _LICENSE_CACHE


def _template_preview_rows(template_id: str) -> list[list[str]]:
    """Extract a real 5x4 cell grid snapshot from the actual template Document (cached)."""
    if template_id in _TEMPLATE_DOC_PREVIEW_CACHE:
        return _TEMPLATE_DOC_PREVIEW_CACHE[template_id]
    doc = build_template_document(template_id)
    sheet = doc.active_sheet
    rows: list[list[str]] = []
    for r in range(5):
        row_vals: list[str] = []
        for c in range(4):
            raw = sheet.raw_at(r, c)
            if raw.startswith("="):
                raw = "fx"
            row_vals.append(raw[:10])
        rows.append(row_vals)
    _TEMPLATE_DOC_PREVIEW_CACHE[template_id] = rows
    return rows


def _personal_templates_dir() -> Path:
    return Path.home() / "Documents" / "SolidSheets Templates"


def _scan_personal_templates() -> list[Path]:
    folder = _personal_templates_dir()
    if not folder.is_dir():
        return []
    exts = {".xlsx", ".xls", ".ssfs", ".ssfs64", ".csv"}
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts),
        key=lambda p: p.name.casefold(),
    )


class _TemplatePreviewThumb(QWidget):
    """Authentic mini-spreadsheet preview rendered from the template's real cells."""

    def __init__(self, template_id: str, tokens: ThemeTokens, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._template_id = template_id
        self._tokens = tokens
        self.setFixedHeight(84)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        t = self._tokens
        rect = self.rect().adjusted(1, 1, -1, -1)
        p.setBrush(QColor(t.base))
        p.setPen(QPen(QColor(t.border), 1.0))
        p.drawRoundedRect(rect, 4.0, 4.0)

        # Mini column header bar (A, B, C, D)
        hdr_h = 11
        row_h = 11
        cols = 4
        col_w = max(24, (rect.width() - 4) // cols)
        p.fillRect(rect.left() + 2, rect.top() + 2, rect.width() - 4, hdr_h, QColor(t.header_bg))
        tiny = QFont(self.font())
        tiny.setPixelSize(7)
        p.setFont(tiny)
        p.setPen(QColor(t.subtext))
        for c in range(cols):
            x = rect.left() + 2 + c * col_w
            p.drawText(x, rect.top() + 2, col_w, hdr_h, int(Qt.AlignmentFlag.AlignCenter), chr(65 + c))

        rows_data = _template_preview_rows(self._template_id)
        for r_idx, row_vals in enumerate(rows_data):
            y = rect.top() + 2 + hdr_h + r_idx * row_h
            if y + row_h > rect.bottom() - 1:
                break
            if r_idx == 0 and any(row_vals):
                p.fillRect(rect.left() + 2, y, rect.width() - 4, row_h, QColor(t.selection_bg))
            elif r_idx % 2 == 1:
                p.fillRect(rect.left() + 2, y, rect.width() - 4, row_h, QColor(t.alt_base))
            p.setPen(QPen(QColor(t.border), 0.6))
            p.drawLine(rect.left() + 2, y, rect.right() - 2, y)
            if r_idx == 0 and any(row_vals):
                tiny.setWeight(QFont.Weight.Bold)
                p.setFont(tiny)
                p.setPen(QColor(t.selection_text))
            else:
                tiny.setWeight(QFont.Weight.Normal)
                p.setFont(tiny)
                p.setPen(QColor(t.text))
            for c_idx, cell_txt in enumerate(row_vals):
                x = rect.left() + 4 + c_idx * col_w
                if cell_txt:
                    p.drawText(
                        x,
                        y,
                        col_w - 4,
                        row_h,
                        int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                        cell_txt,
                    )
        p.setPen(QPen(QColor(t.border), 0.6))
        for c in range(1, cols):
            x = rect.left() + 2 + c * col_w
            p.drawLine(x, rect.top() + 2, x, rect.bottom() - 2)
        p.end()


class _TemplateCard(QPushButton):
    """Clickable workbook template card."""

    def __init__(
        self,
        tpl: WorkbookTemplate,
        translator: Callable[[str], str],
        tokens: ThemeTokens,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.template = tpl
        self._t = translator
        self.setObjectName("StartTemplateCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(148, 190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(4)
        self._thumb = _TemplatePreviewThumb(tpl.id, tokens, self)
        lay.addWidget(self._thumb)

        self._title_lbl = QLabel(self._label(tpl.title_key, tpl.title_fallback), self)
        tf = QFont(self.font())
        tf.setPixelSize(12)
        tf.setWeight(QFont.Weight.DemiBold)
        self._title_lbl.setFont(tf)
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._title_lbl)

        self._desc_lbl = QLabel(self._label(tpl.desc_key, tpl.desc_fallback), self)
        df = QFont(self.font())
        df.setPixelSize(11)
        self._desc_lbl.setFont(df)
        self._desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._desc_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        lay.addWidget(self._desc_lbl)
        lay.addStretch(1)
        self.set_tokens(tokens)

    def _label(self, key: str, fallback: str) -> str:
        val = self._t(key)
        return fallback if val == key else val

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._thumb.set_tokens(tokens)
        self._title_lbl.setStyleSheet(f"color: {tokens.text}; background: transparent; border: none;")
        self._desc_lbl.setStyleSheet(f"color: {tokens.subtext}; background: transparent; border: none;")

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self._title_lbl.setText(self._label(self.template.title_key, self.template.title_fallback))
        self._desc_lbl.setText(self._label(self.template.desc_key, self.template.desc_fallback))


class _ExportFormatRow(QPushButton):
    """Slim full-row selectable export card matching  Backstage Export 1:1."""

    def __init__(self, fmt_id: str, title: str, desc: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.fmt_id = fmt_id
        self.setObjectName("ExportFormatRow")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)

        self._row_lay = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._row_lay.setContentsMargins(12, 7, 12, 7)
        self._row_lay.setSpacing(14)

        self._title_lbl = QLabel(title, self)
        self._title_lbl.setObjectName("ExportFormatTitle")
        self._title_lbl.setFixedWidth(215)
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._row_lay.addWidget(self._title_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        self._desc_lbl = QLabel(desc, self)
        self._desc_lbl.setObjectName("ExportFormatDesc")
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._row_lay.addWidget(self._desc_lbl, 1, Qt.AlignmentFlag.AlignVCenter)

    def set_compact(self, compact: bool) -> None:
        if compact:
            self._row_lay.setDirection(QBoxLayout.Direction.TopToBottom)
            self._row_lay.setSpacing(2)
            self._title_lbl.setMinimumWidth(0)
            self._title_lbl.setMaximumWidth(16777215)
            self.setMinimumHeight(52)
        else:
            self._row_lay.setDirection(QBoxLayout.Direction.LeftToRight)
            self._row_lay.setSpacing(14)
            self._title_lbl.setFixedWidth(215)
            self.setMinimumHeight(38)

    def set_texts(self, title: str, desc: str) -> None:
        self._title_lbl.setText(title)
        self._desc_lbl.setText(desc)

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        for w in (self, self._title_lbl, self._desc_lbl):
            w.setProperty("active", active)
            w.style().unpolish(w)
            w.style().polish(w)


class _RecentRowDelegate(QStyledItemDelegate):
    """Paint 2-row recent file items directly in option.rect (1:1 desktop layout parity)."""

    def __init__(self, owner: StartScreenView, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._owner = owner

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # noqa: N802
        del option
        if not index.data(Qt.ItemDataRole.UserRole):
            return QSize(0, 44)
        return QSize(0, 52)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # noqa: N802
        t = self._owner._tokens
        rect = option.rect
        raw_path = index.data(Qt.ItemDataRole.UserRole)
        if not isinstance(raw_path, str) or not raw_path:
            painter.save()
            painter.fillRect(rect, QColor(t.base))
            painter.setPen(QColor(t.subtext))
            ef = QFont(option.font)
            ef.setPixelSize(13)
            painter.setFont(ef)
            painter.drawText(
                rect.adjusted(12, 0, -12, 0),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
            )
            painter.restore()
            return

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if selected:
            bg = QColor(t.selection_bg)
            ink = QColor(t.selection_text)
            muted = QColor(t.selection_text)
        elif hovered:
            bg = QColor(t.button_hover)
            ink = QColor(t.text)
            muted = QColor(t.subtext)
        else:
            bg = QColor(t.base)
            ink = QColor(t.text)
            muted = QColor(t.subtext)
        painter.fillRect(rect, bg)
        painter.setPen(QPen(QColor(t.border), 1))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        name = str(index.data(Qt.ItemDataRole.UserRole + 1) or os.path.basename(raw_path) or raw_path)
        ext = str(index.data(Qt.ItemDataRole.UserRole + 2) or "FILE")
        folder = str(index.data(Qt.ItemDataRole.UserRole + 3) or "")
        date_str = str(index.data(Qt.ItemDataRole.UserRole + 4) or "")
        pinned = bool(index.data(Qt.ItemDataRole.UserRole + 5))

        left = rect.left() + 12
        right = rect.right() - 12

        ext_f = QFont(option.font)
        ext_f.setPixelSize(10)
        ext_f.setWeight(QFont.Weight.DemiBold)
        painter.setFont(ext_f)
        right_top_txt = f"PIN  {ext}" if pinned else ext
        ext_w = QFontMetrics(ext_f).horizontalAdvance(right_top_txt)
        painter.setPen(QColor(t.accent) if (pinned and not selected) else muted)
        painter.drawText(
            QRectF(right - ext_w, rect.top() + 8, ext_w, 16),
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            right_top_txt,
        )

        name_f = QFont(option.font)
        name_f.setPixelSize(13)
        name_f.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(name_f)
        name_w = max(24, int(right - left - ext_w - 10))
        painter.setPen(ink)
        painter.drawText(
            QRectF(left, rect.top() + 7, name_w, 19),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            QFontMetrics(name_f).elidedText(name, Qt.TextElideMode.ElideRight, name_w),
        )

        sub_f = QFont(option.font)
        sub_f.setPixelSize(11)
        painter.setFont(sub_f)
        painter.setPen(muted)
        dt_w = QFontMetrics(sub_f).horizontalAdvance(date_str) if date_str else 0
        if date_str:
            painter.drawText(
                QRectF(right - dt_w, rect.top() + 28, dt_w, 16),
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                date_str,
            )
        if folder:
            loc_w = max(24, int(right - left - (dt_w + 10 if dt_w else 0)))
            painter.drawText(
                QRectF(left, rect.top() + 28, loc_w, 16),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                QFontMetrics(sub_f).elidedText(folder, Qt.TextElideMode.ElideMiddle, loc_w),
            )
        painter.restore()


class StartScreenView(QWidget):
    """Unified Backstage / Start Screen matching  ecosystem design."""

    templateSelected = Signal(str)
    openFileRequested = Signal()
    openRecentRequested = Signal(str)
    togglePinRecentRequested = Signal(str)
    removeRecentRequested = Signal(str)
    clearRecentsRequested = Signal()
    backRequested = Signal()
    saveRequested = Signal()
    saveAsRequested = Signal()
    printRequested = Signal()
    directPrintRequested = Signal(dict)
    savePdfRequested = Signal(dict)
    exportFormatRequested = Signal(str)
    closeWorkbookRequested = Signal()
    settingsRequested = Signal()
    settingsChanged = Signal(object)
    shortcutsRequested = Signal()
    recoverDocumentRequested = Signal(object)  # Document

    def __init__(
        self,
        translator: Callable[[str], str],
        tokens: ThemeTokens = LIGHT,
        current_settings: AppSettings | None = None,
        bridge_endpoint: str = "",
        on_clear_bridge_history: Callable[[], None] | None = None,
        on_view_bridge_history: Callable[[], None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._t = translator
        self._tokens = tokens
        self._compact = False
        self._has_document = False
        self._recent_files: list[str] = []
        self._pinned_files: set[str] = set()
        self._active_doc: Document | None = None
        self._current_page = "home"
        self._selected_export_fmt: str | None = None
        self._license_loaded = False
        self._template_cards: list[_TemplateCard] = []
        self._license_pills: list[QLabel] = []
        self._info_values: dict[str, QLabel] = {}
        self._info_labels: dict[str, QLabel] = {}
        self._export_rows: dict[str, _ExportFormatRow] = {}

        self.setObjectName("StartScreenRoot")
        self._root_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

        self._build_rail()
        self._stack = QStackedWidget(self)
        self._pages: dict[str, int] = {}
        self._pages["home"] = self._stack.addWidget(self._build_home_page())
        self._pages["new"] = self._stack.addWidget(self._build_new_page())
        self._pages["open"] = self._stack.addWidget(self._build_open_page())
        self._pages["info"] = self._stack.addWidget(self._build_info_page())
        self.recover_page = BackstageRecoverPage(translator, tokens, parent=self)
        self.recover_page.restoreRequested.connect(self.recoverDocumentRequested.emit)
        self._pages["recover"] = self._stack.addWidget(self.recover_page)
        self.print_page = BackstagePrintPage(translator, tokens, self)
        self.print_page.printRequested.connect(self.directPrintRequested.emit)
        self.print_page.savePdfRequested.connect(self.savePdfRequested.emit)
        self._pages["print"] = self._stack.addWidget(self.print_page)
        self._pages["export"] = self._stack.addWidget(self._build_export_page())

        self.settings_view = SettingsView(
            current=(current_settings or AppSettings()),
            translator=translator,
            bridge_endpoint=bridge_endpoint,
            on_clear_bridge_history=on_clear_bridge_history,
            on_view_bridge_history=on_view_bridge_history,
            tokens=tokens,
            live_apply=True,
            embedded=True,
            parent=self,
        )
        self.settings_view.settingsChanged.connect(self.settingsChanged.emit)
        self.settings_view.shortcutsRequested.connect(self.shortcutsRequested.emit)
        self._pages["options"] = self._stack.addWidget(self.settings_view)
        self._pages["about"] = self._stack.addWidget(self._build_about_page())
        self._root_layout.addWidget(self._stack, 1)

        self.set_tokens(tokens)
        self.select_page("home")

    def _tr(self, key: str, fallback: str) -> str:
        val = self._t(key)
        return fallback if val == key else val

    def _build_rail(self) -> None:
        self._rail = QFrame(self)
        self._rail.setObjectName("StartScreenRail")
        self._rail.setFixedWidth(216)
        self._rail_outer = QVBoxLayout(self._rail)
        self._rail_outer.setContentsMargins(12, 18, 12, 18)
        self._rail_outer.setSpacing(6)

        # Wrapper switching between vertical stack (desktop) and single horizontal bar (mobile)
        self._rail_header_box = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self._rail_header_box.setSpacing(6)
        self._rail_header_box.setContentsMargins(0, 0, 0, 6)

        # Centered brand header matching desktop layout top alignment (22px icon + 4px bottom margin)
        self._brand_host = QWidget(self._rail)
        self._brand_row = QHBoxLayout(self._brand_host)
        self._brand_row.setContentsMargins(6, 0, 6, 4)
        self._brand_row.setSpacing(8)
        self._brand_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._brand_icon = QLabel(self._brand_host)
        self._brand_icon.setPixmap(_app_icon_pixmap(22, self._tokens))
        self._brand_icon.setFixedSize(22, 22)
        self._brand_row.addWidget(self._brand_icon)
        self._brand_title = QLabel("SolidSheets", self._brand_host)
        self._brand_title.setObjectName("RailBrandTitle")
        bf = QFont(self.font())
        bf.setPixelSize(14)
        bf.setWeight(QFont.Weight.DemiBold)
        self._brand_title.setFont(bf)
        self._brand_row.addWidget(self._brand_title)
        self._rail_header_box.addWidget(self._brand_host)

        # Full-width Back button (ALWAYS visible AND enabled like desktop layout: returns to Home if no workbook)
        self._back_btn = QPushButton("", self._rail)
        self._back_btn.setObjectName("StartBackBtn")
        self._back_btn.setIcon(line_icon("back_undo", self._tokens.rail_text, 16))
        self._back_btn.setMinimumHeight(34)
        self._back_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._back_btn.setToolTip(self._t("start_back"))
        self._back_btn.setAccessibleName(self._t("start_back"))
        self._back_btn.clicked.connect(self._on_back_clicked)
        self._back_btn.setEnabled(True)
        self._rail_header_box.addWidget(self._back_btn)
        self._rail_outer.addLayout(self._rail_header_box)

        self._nav_scroll = QScrollArea(self._rail)
        self._nav_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._nav_scroll.setWidgetResizable(True)
        self._nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._nav_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        install_touch_scroll(self._nav_scroll, horizontal=True, vertical=False)
        nav_host = QWidget(self._nav_scroll)
        nav_host.setObjectName("StartNavHost")
        self._nav_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, nav_host)
        self._nav_layout.setContentsMargins(0, 2, 0, 0)
        self._nav_layout.setSpacing(6)

        self._nav_btns: dict[str, QPushButton] = {}
        self._nav_icon_names: dict[str, str] = {
            "home": "home",
            "new": "new",
            "open": "open",
            "info": "info",
            "recover": "recalc",
            "save": "save",
            "save_as": "save_as",
            "print": "print",
            "export": "share",
            "close": "clear_fmt",
            "settings": "settings",
            "about": "info",
        }
        primary_entries = (
            ("home", "start_home", lambda: self.select_page("home")),
            ("new", "start_new", lambda: self.select_page("new")),
            ("open", "start_open", lambda: self.select_page("open")),
            ("info", "start_info", lambda: self.select_page("info")),
            ("recover", "start_recover", lambda: self.select_page("recover")),
            ("save", "save", self.saveRequested.emit),
            ("save_as", "save_as", self.saveAsRequested.emit),
            ("print", "print_action", lambda: self.select_page("print")),
            ("export", "start_export", lambda: self.select_page("export")),
            ("close", "start_close", self.closeWorkbookRequested.emit),
        )
        for page_id, key, handler in primary_entries:
            btn = QPushButton(self._t(key).replace("&", "").rstrip("."), nav_host)
            btn.setObjectName("StartNavBtn")
            btn.setMinimumHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(handler)
            self._nav_layout.addWidget(btn)
            self._nav_btns[page_id] = btn

        self._nav_layout.addStretch(1)

        # AutoSave switch centered above Options (matching desktop reference layout)
        self._autosave_row = QWidget(nav_host)
        asr = QHBoxLayout(self._autosave_row)
        asr.setContentsMargins(0, 4, 0, 4)
        asr.setSpacing(8)
        asr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rail_autosave_sw = MaterialSwitch(self._tokens, self._autosave_row, compact=True)
        self.rail_autosave_sw.setAccessibleName(self._t("start_autosave"))
        self.rail_autosave_lbl = QLabel(self._t("start_autosave"), self._autosave_row)
        self.rail_autosave_lbl.setObjectName("RailAutosaveLabel")
        asr.addWidget(self.rail_autosave_sw)
        asr.addWidget(self.rail_autosave_lbl)
        self._nav_layout.addWidget(self._autosave_row)

        for page_id, key, handler in (
            ("settings", "start_options", lambda: self.select_page("options")),
            ("about", "start_about", lambda: self.select_page("about")),
        ):
            btn = QPushButton(self._t(key).replace("&", "").rstrip("."), nav_host)
            btn.setObjectName("StartNavBtn")
            btn.setMinimumHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(handler)
            self._nav_layout.addWidget(btn)
            self._nav_btns[page_id] = btn

        self._nav_scroll.setWidget(nav_host)
        self._rail_outer.addWidget(self._nav_scroll, 1)
        self._root_layout.addWidget(self._rail)

    def _on_back_clicked(self) -> None:
        if self._has_document:
            self.backRequested.emit()
        else:
            self.select_page("home")

    def _greeting_text(self) -> str:
        hour = datetime.now().hour
        if hour < 12:
            return self._t("start_good_morning")
        if hour < 18:
            return self._t("start_good_afternoon")
        return self._t("start_good_evening")

    def _wrap_page_scroll(self, inner: QWidget) -> QScrollArea:
        area = QScrollArea(self)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inner)
        install_touch_scroll(area, horizontal=False, vertical=True)
        return area

    def _build_home_page(self) -> QWidget:
        inner = QWidget(self)
        self._home_layout = QVBoxLayout(inner)
        lay = self._home_layout
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        self._greeting_lbl = QLabel(self._greeting_text(), inner)
        gf = QFont(self.font())
        gf.setPixelSize(22)
        gf.setWeight(QFont.Weight.Bold)
        self._greeting_lbl.setFont(gf)
        lay.addWidget(self._greeting_lbl)

        tpl_hdr = QHBoxLayout()
        self._home_tpl_lbl = QLabel(self._tr("start_templates", "Templates"), inner)
        hf = QFont(self.font())
        hf.setPixelSize(13)
        hf.setWeight(QFont.Weight.Bold)
        self._home_tpl_lbl.setFont(hf)
        tpl_hdr.addWidget(self._home_tpl_lbl)
        tpl_hdr.addStretch(1)
        self._home_open_btn = QPushButton(self._tr("start_open", "Open"), inner)
        self._home_open_btn.setObjectName("StartActionBtn")
        self._home_open_btn.setMinimumSize(96, 30)
        self._home_open_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_open_btn.setIcon(line_icon("open", self._tokens.text, 15))
        self._home_open_btn.clicked.connect(self.openFileRequested.emit)
        tpl_hdr.addWidget(self._home_open_btn)
        lay.addLayout(tpl_hdr)

        # Full-width Search templates bar + All button (exact desktop layout layout)
        tpl_search_row = QHBoxLayout()
        tpl_search_row.setSpacing(8)
        self._home_tpl_filter = QLineEdit(inner)
        self._home_tpl_filter.setMinimumHeight(30)
        self._home_tpl_filter.setPlaceholderText(self._tr("start_search_templates", "Search templates..."))
        self._home_tpl_filter.setClearButtonEnabled(True)
        self._home_tpl_filter.textChanged.connect(self._filter_home_templates)
        tpl_search_row.addWidget(self._home_tpl_filter, 1)
        self._home_all_btn = QPushButton(self._tr("start_all_templates", "All"), inner)
        self._home_all_btn.setObjectName("StartActionBtn")
        self._home_all_btn.setMinimumHeight(30)
        self._home_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_all_btn.clicked.connect(lambda: self.select_page("new"))
        tpl_search_row.addWidget(self._home_all_btn, 0)
        lay.addLayout(tpl_search_row)

        tpl_scroll = QScrollArea(inner)
        tpl_scroll.setFrameShape(QFrame.Shape.NoFrame)
        tpl_scroll.setWidgetResizable(True)
        tpl_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        tpl_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tpl_scroll.setFixedHeight(192)
        install_touch_scroll(tpl_scroll, horizontal=True, vertical=False)
        tpl_host = QWidget(tpl_scroll)
        tpl_row = QHBoxLayout(tpl_host)
        tpl_row.setContentsMargins(0, 0, 0, 0)
        tpl_row.setSpacing(10)
        self._home_cards: list[_TemplateCard] = []
        for tpl in WORKBOOK_TEMPLATES[:10]:
            card = _TemplateCard(tpl, self._t, self._tokens, tpl_host)
            card.setFixedSize(164, 168)
            card.clicked.connect(lambda _c=False, tid=tpl.id: self.templateSelected.emit(tid))
            tpl_row.addWidget(card)
            self._home_cards.append(card)
            self._template_cards.append(card)
        # Subtle grey dashed "All" CTA card matching SolidWriting Start Screen
        self._more_tpl_card = QPushButton(self._tr("start_all_templates", "All"), tpl_host)
        self._more_tpl_card.setObjectName("StartMoreTemplatesCard")
        self._more_tpl_card.setCursor(Qt.CursorShape.PointingHandCursor)
        self._more_tpl_card.setFixedSize(118, 168)
        self._more_tpl_card.clicked.connect(lambda: self.select_page("new"))
        tpl_row.addWidget(self._more_tpl_card)
        tpl_row.addStretch(1)
        tpl_scroll.setWidget(tpl_host)
        lay.addWidget(tpl_scroll)

        # Subtle grey Recent workbooks panel wrapping white list (exact desktop layout Home panel!)
        recent_card = QFrame(inner)
        recent_card.setObjectName("StartRecentPanel")
        rc_lay = QVBoxLayout(recent_card)
        rc_lay.setContentsMargins(10, 10, 10, 10)
        rc_lay.setSpacing(8)

        # Header row: title left, compact search input right
        self._home_recent_hdr = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._home_recent_hdr.setSpacing(8)
        self._home_recent_lbl = QLabel(self._tr("start_recent", "Recent workbooks"), recent_card)
        self._home_recent_lbl.setFont(hf)
        self._home_recent_hdr.addWidget(self._home_recent_lbl, 1)
        self._home_recent_filter = QLineEdit(recent_card)
        self._home_recent_filter.setPlaceholderText(self._tr("start_search_recent", "Search recent files..."))
        self._home_recent_filter.setMinimumHeight(28)
        self._home_recent_filter.setMinimumWidth(140)
        self._home_recent_filter.setMaximumWidth(260)
        self._home_recent_filter.textChanged.connect(self._populate_recent_lists)
        self._home_recent_hdr.addWidget(self._home_recent_filter, 0)
        rc_lay.addLayout(self._home_recent_hdr, 0)

        # Action bar row: Pin + Remove + Clear left, primary Open right (exact desktop layout!)
        action_bar = QHBoxLayout()
        action_bar.setSpacing(6)
        self._home_pin_btn = QPushButton(self._tr("start_pin", "Pin"), recent_card)
        self._home_pin_btn.setObjectName("StartActionBtn")
        self._home_pin_btn.setMinimumHeight(30)
        self._home_pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_pin_btn.clicked.connect(self._toggle_pin_home_recent)
        action_bar.addWidget(self._home_pin_btn)
        self._home_remove_btn = QPushButton(self._tr("start_remove", "Remove"), recent_card)
        self._home_remove_btn.setObjectName("StartActionBtn")
        self._home_remove_btn.setMinimumHeight(30)
        self._home_remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_remove_btn.clicked.connect(self._remove_home_recent)
        action_bar.addWidget(self._home_remove_btn)
        self._home_clear_btn = QPushButton(self._tr("start_clear", "Clear"), recent_card)
        self._home_clear_btn.setObjectName("StartActionBtn")
        self._home_clear_btn.setMinimumHeight(30)
        self._home_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_clear_btn.clicked.connect(self.clearRecentsRequested.emit)
        action_bar.addWidget(self._home_clear_btn)
        action_bar.addStretch(1)
        self._home_open_sel_btn = QPushButton(self._tr("start_open", "Open"), recent_card)
        self._home_open_sel_btn.setObjectName("StartPrimaryBtn")
        self._home_open_sel_btn.setMinimumHeight(30)
        self._home_open_sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._home_open_sel_btn.setEnabled(False)
        self._home_open_sel_btn.clicked.connect(self._open_home_selected_recent)
        action_bar.addWidget(self._home_open_sel_btn)
        rc_lay.addLayout(action_bar)

        self._home_recent_list = QListWidget(recent_card)
        self._home_recent_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._home_recent_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._home_recent_list.setMouseTracking(True)
        self._home_recent_list.setItemDelegate(_RecentRowDelegate(self, self._home_recent_list))
        self._home_recent_list.setMinimumHeight(180)
        self._home_recent_list.currentItemChanged.connect(lambda *_: self._sync_home_recent_actions())
        self._home_recent_list.itemActivated.connect(self._on_recent_activated)
        self._home_recent_list.itemClicked.connect(self._on_recent_item_clicked)
        install_touch_scroll(self._home_recent_list, horizontal=False, vertical=True)
        rc_lay.addWidget(self._home_recent_list, 1)
        lay.addWidget(recent_card, 1)
        return self._wrap_page_scroll(inner)

    def _build_new_page(self) -> QWidget:
        inner = QWidget(self)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(10)

        self._new_title_lbl = QLabel(self._tr("start_templates", "Templates"), inner)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._new_title_lbl.setFont(tf)
        lay.addWidget(self._new_title_lbl)

        # Exact desktop layout New top row: Search templates... | Open template | Refresh
        top = QHBoxLayout()
        top.setSpacing(8)
        self._new_filter = QLineEdit(inner)
        self._new_filter.setPlaceholderText(self._tr("start_search_templates", "Search templates..."))
        self._new_filter.setClearButtonEnabled(True)
        self._new_filter.setMinimumHeight(32)
        self._new_filter.textChanged.connect(self._reflow_new_grid)
        top.addWidget(self._new_filter, 1)
        self._new_browse_btn = QPushButton(self._t("new_open_template"), inner)
        self._new_browse_btn.setMinimumHeight(32)
        self._new_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_browse_btn.clicked.connect(self.openFileRequested.emit)
        top.addWidget(self._new_browse_btn, 0)
        self._new_refresh_btn = QPushButton(self._t("recover_refresh"), inner)
        self._new_refresh_btn.setMinimumHeight(32)
        self._new_refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._new_refresh_btn.clicked.connect(self._refresh_personal_templates)
        top.addWidget(self._new_refresh_btn, 0)
        lay.addLayout(top)

        self._new_folder_lbl = QLabel(
            f"{self._t('new_templates_folder')}: {_personal_templates_dir()}", inner
        )
        self._new_folder_lbl.setObjectName("SettingsRowHint")
        self._new_folder_lbl.setWordWrap(True)
        lay.addWidget(self._new_folder_lbl)

        # Section 1: Built-in templates + counter + horizontal fixed-width scroll strip
        bi_hdr = QHBoxLayout()
        bi_hdr.setSpacing(6)
        self._new_builtin_lbl = QLabel(self._t("new_builtin_templates"), inner)
        shf = QFont(self.font())
        shf.setPixelSize(13)
        shf.setWeight(QFont.Weight.DemiBold)
        self._new_builtin_lbl.setFont(shf)
        self._new_builtin_count = QLabel("", inner)
        self._new_builtin_count.setObjectName("SettingsRowHint")
        bi_hdr.addWidget(self._new_builtin_lbl)
        bi_hdr.addWidget(self._new_builtin_count)
        bi_hdr.addStretch(1)
        lay.addLayout(bi_hdr)

        self._new_grid_host = QWidget(inner)
        self._new_grid = QGridLayout(self._new_grid_host)
        self._new_grid.setContentsMargins(0, 2, 0, 2)
        self._new_grid.setHorizontalSpacing(10)
        self._new_grid.setVerticalSpacing(10)
        self._new_cards: list[_TemplateCard] = []
        for tpl in WORKBOOK_TEMPLATES:
            card = _TemplateCard(tpl, self._t, self._tokens, self._new_grid_host)
            card.setFixedSize(164, 168)
            card.clicked.connect(lambda _c=False, tid=tpl.id: self.templateSelected.emit(tid))
            self._new_cards.append(card)
            self._template_cards.append(card)
        lay.addWidget(self._new_grid_host)

        # Section 2: My templates + counter + horizontal scroll strip (desktop layout parity!)
        my_hdr = QHBoxLayout()
        my_hdr.setContentsMargins(0, 6, 0, 0)
        my_hdr.setSpacing(6)
        self._new_personal_lbl = QLabel(self._t("new_my_templates"), inner)
        self._new_personal_lbl.setFont(shf)
        self._new_personal_count = QLabel("", inner)
        self._new_personal_count.setObjectName("SettingsRowHint")
        my_hdr.addWidget(self._new_personal_lbl)
        my_hdr.addWidget(self._new_personal_count)
        my_hdr.addStretch(1)
        lay.addLayout(my_hdr)

        self._new_personal_status = QLabel("", inner)
        self._new_personal_status.setObjectName("SettingsRowHint")
        self._new_personal_status.setWordWrap(True)
        lay.addWidget(self._new_personal_status)

        self._new_personal_scroll = QScrollArea(inner)
        self._new_personal_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._new_personal_scroll.setWidgetResizable(True)
        self._new_personal_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._new_personal_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._new_personal_scroll.setFixedHeight(110)
        install_touch_scroll(self._new_personal_scroll, horizontal=True, vertical=False)
        self._new_personal_host = QWidget(self._new_personal_scroll)
        self._new_personal_lay = QHBoxLayout(self._new_personal_host)
        self._new_personal_lay.setContentsMargins(0, 2, 0, 2)
        self._new_personal_lay.setSpacing(10)
        self._new_personal_scroll.setWidget(self._new_personal_host)
        lay.addWidget(self._new_personal_scroll)

        lay.addStretch(1)
        self._refresh_personal_templates()
        self._reflow_new_grid()
        return self._wrap_page_scroll(inner)

    def _refresh_personal_templates(self) -> None:
        while self._new_personal_lay.count():
            item = self._new_personal_lay.takeAt(0)
            if (w := item.widget()) is not None:
                w.hide()
                w.deleteLater()
        files = _scan_personal_templates()
        query = self._new_filter.text().strip().casefold() if hasattr(self, "_new_filter") else ""
        matches = [p for p in files if not query or query in p.name.casefold()]
        self._new_personal_count.setText(self._t("new_template_count").format(count=len(matches)))
        if not matches:
            self._new_personal_status.setText(self._t("new_no_personal_templates"))
            self._new_personal_status.setVisible(True)
            self._new_personal_scroll.setVisible(False)
            return
        self._new_personal_status.setVisible(False)
        self._new_personal_scroll.setVisible(True)
        for path in matches:
            btn = QPushButton(path.stem, self._new_personal_host)
            btn.setObjectName("StartTemplateCard")
            btn.setFixedSize(168, 92)
            btn.setToolTip(str(path))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _c=False, p=str(path): self.openRecentRequested.emit(p))
            self._new_personal_lay.addWidget(btn)
        self._new_personal_lay.addStretch(1)

    def _build_open_page(self) -> QWidget:
        inner = QWidget(self)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(12)

        self._open_title_lbl = QLabel(self._t("open_page_title"), inner)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._open_title_lbl.setFont(tf)
        lay.addWidget(self._open_title_lbl)

        # Exact desktop layout Open top row: primary Browse (left) + Search recent files... (right)
        top = QHBoxLayout()
        top.setSpacing(8)
        self._open_browse_btn = QPushButton(self._tr("start_browse", "Browse"), inner)
        self._open_browse_btn.setObjectName("StartPrimaryBtn")
        self._open_browse_btn.setIcon(line_icon("open", self._tokens.text, 15))
        self._open_browse_btn.setMinimumSize(118, 34)
        self._open_browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_browse_btn.clicked.connect(self.openFileRequested.emit)
        top.addWidget(self._open_browse_btn, 0)

        self._open_filter = QLineEdit(inner)
        self._open_filter.setPlaceholderText(self._tr("start_search_recent", "Search recent files..."))
        self._open_filter.setClearButtonEnabled(True)
        self._open_filter.setMinimumHeight(34)
        self._open_filter.textChanged.connect(self._populate_recent_lists)
        top.addWidget(self._open_filter, 1)
        lay.addLayout(top)

        # Panel card with count left + Remove/Clear right + list/empty state
        card = QFrame(inner)
        card.setObjectName("StartRecentPanel")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(10, 10, 10, 10)
        c_lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        self._open_count_lbl = QLabel("", card)
        self._open_count_lbl.setObjectName("SettingsRowHint")
        head.addWidget(self._open_count_lbl, 1)
        self._open_remove_btn = QPushButton(self._tr("start_remove", "Remove"), card)
        self._open_remove_btn.setObjectName("StartActionBtn")
        self._open_remove_btn.setMinimumHeight(30)
        self._open_remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_remove_btn.clicked.connect(self._remove_selected_recent)
        head.addWidget(self._open_remove_btn)
        self._open_clear_btn = QPushButton(self._tr("start_clear", "Clear"), card)
        self._open_clear_btn.setObjectName("StartActionBtn")
        self._open_clear_btn.setMinimumHeight(30)
        self._open_clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._open_clear_btn.clicked.connect(self.clearRecentsRequested.emit)
        head.addWidget(self._open_clear_btn)
        c_lay.addLayout(head)

        self._open_recent_list = QListWidget(card)
        self._open_recent_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._open_recent_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self._open_recent_list.setMouseTracking(True)
        self._open_recent_list.setItemDelegate(_RecentRowDelegate(self, self._open_recent_list))
        self._open_recent_list.setMinimumHeight(220)
        self._open_recent_list.itemActivated.connect(self._on_recent_activated)
        self._open_recent_list.itemClicked.connect(self._on_recent_item_clicked)
        self._open_recent_list.currentItemChanged.connect(lambda *_: self._sync_open_selected_btn())
        install_touch_scroll(self._open_recent_list, horizontal=False, vertical=True)
        c_lay.addWidget(self._open_recent_list, 1)
        lay.addWidget(card, 1)

        # Bottom right primary Open button (exact the desktop reference layout)
        open_row = QHBoxLayout()
        open_row.addStretch(1)
        self._open_sel_btn = QPushButton(self._tr("start_open", "Open"), inner)
        self._open_sel_btn.setObjectName("StartPrimaryBtn")
        self._open_sel_btn.setMinimumSize(104, 34)
        self._open_sel_btn.setEnabled(False)
        self._open_sel_btn.clicked.connect(self._open_selected_open_item)
        open_row.addWidget(self._open_sel_btn)
        lay.addLayout(open_row)
        return self._wrap_page_scroll(inner)

    def _sync_open_selected_btn(self) -> None:
        item = self._open_recent_list.currentItem()
        ok = item is not None and isinstance(item.data(Qt.ItemDataRole.UserRole), str)
        self._open_sel_btn.setEnabled(ok)

    def _open_selected_open_item(self) -> None:
        item = self._open_recent_list.currentItem()
        if item is not None and isinstance((p := item.data(Qt.ItemDataRole.UserRole)), str) and p:
            self.openRecentRequested.emit(p)

    def _build_info_section(
        self, parent: QWidget, rows: tuple[tuple[str, str], ...]
    ) -> QFrame:
        card = QFrame(parent)
        card.setObjectName("StartScreenCard")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(14, 10, 14, 10)
        c_lay.setSpacing(6)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(6)
        for row_idx, (field_id, key) in enumerate(rows):
            k_lbl = QLabel(self._t(key), card)
            k_lbl.setObjectName("SettingsRowHint")
            kf = QFont(self.font())
            kf.setPixelSize(12)
            kf.setWeight(QFont.Weight.DemiBold)
            k_lbl.setFont(kf)
            k_lbl.setMinimumWidth(148)
            v_lbl = QLabel("-", card)
            v_lbl.setWordWrap(True)
            v_lbl.setMinimumWidth(0)
            v_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            grid.addWidget(k_lbl, row_idx, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(v_lbl, row_idx, 1, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self._info_labels[field_id] = k_lbl
            self._info_values[field_id] = v_lbl
        grid.setColumnStretch(1, 1)
        c_lay.addLayout(grid)
        return card

    def _build_info_page(self) -> QWidget:
        inner = QWidget(self)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(10)

        self._info_title_lbl = QLabel(self._t("info_page_title"), inner)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._info_title_lbl.setFont(tf)
        lay.addWidget(self._info_title_lbl)

        self._info_doc_lbl = QLabel("-", inner)
        df = QFont(self.font())
        df.setPixelSize(16)
        df.setWeight(QFont.Weight.Bold)
        self._info_doc_lbl.setFont(df)
        self._info_doc_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._info_doc_lbl)

        shf = QFont(self.font())
        shf.setPixelSize(14)
        shf.setWeight(QFont.Weight.DemiBold)

        self._info_stats_hdr = QLabel(self._t("info_stats_heading"), inner)
        self._info_stats_hdr.setFont(shf)
        lay.addWidget(self._info_stats_hdr)
        lay.addWidget(
            self._build_info_section(
                inner,
                (
                    ("sheets", "info_sheets_count"),
                    ("active_sheet", "info_active_sheet"),
                    ("used_cells", "info_used_cells"),
                    ("formulas", "info_formula_cells"),
                ),
            )
        )

        self._info_details_hdr = QLabel(self._t("info_details_heading"), inner)
        self._info_details_hdr.setFont(shf)
        lay.addWidget(self._info_details_hdr)
        lay.addWidget(
            self._build_info_section(
                inner,
                (
                    ("name", "info_workbook_name"),
                    ("location", "info_location"),
                    ("format", "info_format"),
                    ("modified", "info_modified"),
                ),
            )
        )
        lay.addStretch(1)
        return self._wrap_page_scroll(inner)

    def _build_export_page(self) -> QWidget:
        inner = QWidget(self)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 22, 24, 24)
        lay.setSpacing(10)

        self._export_title_lbl = QLabel(self._t("export_title"), inner)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._export_title_lbl.setFont(tf)
        lay.addWidget(self._export_title_lbl)

        self._export_btn_group = QButtonGroup(self)
        self._export_btn_group.setExclusive(True)

        rows_lay = QVBoxLayout()
        rows_lay.setContentsMargins(0, 4, 0, 4)
        rows_lay.setSpacing(6)
        for fmt_id, title_key, desc_key in _EXPORT_FORMATS:
            row = _ExportFormatRow(fmt_id, self._t(title_key), self._t(desc_key), inner)
            row.clicked.connect(lambda _c=False, fid=fmt_id: self._select_export_format(fid))
            self._export_btn_group.addButton(row)
            rows_lay.addWidget(row)
            self._export_rows[fmt_id] = row
        lay.addLayout(rows_lay)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 8, 0, 0)
        self._export_print_btn = QPushButton(
            self._t("print_action").replace("&", "").rstrip("."), inner
        )
        self._export_print_btn.setMinimumHeight(36)
        self._export_print_btn.setMinimumWidth(96)
        self._export_print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_print_btn.clicked.connect(lambda: self.select_page("print"))
        action_row.addWidget(self._export_print_btn)
        action_row.addStretch(1)
        self._export_confirm_btn = QPushButton(self._t("start_export"), inner)
        self._export_confirm_btn.setObjectName("StartPrimaryBtn")
        self._export_confirm_btn.setMinimumHeight(36)
        self._export_confirm_btn.setMinimumWidth(132)
        self._export_confirm_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_confirm_btn.clicked.connect(self._on_export_confirmed)
        action_row.addWidget(self._export_confirm_btn)
        lay.addLayout(action_row)
        lay.addStretch(1)

        # Pre-select first format (XLSX) matching desktop layout Backstage Export
        first_fmt = _EXPORT_FORMATS[0][0]
        self._export_rows[first_fmt].setChecked(True)
        self._select_export_format(first_fmt)
        return self._wrap_page_scroll(inner)

    def _select_export_format(self, fmt_id: str) -> None:
        self._selected_export_fmt = fmt_id
        for fid, row in self._export_rows.items():
            row.set_active(fid == fmt_id)
        self._export_confirm_btn.setEnabled(True)

    def _on_export_confirmed(self) -> None:
        if self._selected_export_fmt:
            self.exportFormatRequested.emit(self._selected_export_fmt)

    def _build_about_page(self) -> QWidget:
        inner = QWidget(self)
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)

        self._about_title_lbl = QLabel(self._tr("start_about", "About"), inner)
        tf = QFont(self.font())
        tf.setPixelSize(22)
        tf.setWeight(QFont.Weight.Bold)
        self._about_title_lbl.setFont(tf)
        lay.addWidget(self._about_title_lbl)

        # Tabs directly beneath About heading (exact the reference layout layout!)
        self._about_tabs = QTabWidget(inner)
        self._about_tabs.setDocumentMode(True)
        self._about_tabs.setMinimumWidth(0)

        # Tab 1: Legal notices (Hero card + Legal notices card inside tab)
        legal_tab = QWidget(self._about_tabs)
        legal_tab.setMinimumWidth(0)
        l_lay = QVBoxLayout(legal_tab)
        l_lay.setContentsMargins(12, 14, 12, 14)
        l_lay.setSpacing(12)

        hero = QFrame(legal_tab)
        hero.setObjectName("StartScreenCard")
        hero_v = QVBoxLayout(hero)
        hero_v.setContentsMargins(16, 14, 16, 14)
        hero_v.setSpacing(10)

        h_lay = QHBoxLayout()
        h_lay.setSpacing(14)
        icon_lbl = QLabel(hero)
        icon_lbl.setPixmap(_app_icon_pixmap(48, self._tokens))
        icon_lbl.setFixedSize(48, 48)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h_lay.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        meta = QVBoxLayout()
        meta.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        app_lbl = QLabel("SolidSheets", hero)
        af = QFont(self.font())
        af.setPixelSize(17)
        af.setWeight(QFont.Weight.Bold)
        app_lbl.setFont(af)
        title_row.addWidget(app_lbl)
        self._about_ver_pill = QLabel(display_version(), hero)
        title_row.addWidget(self._about_ver_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        meta.addLayout(title_row)

        self._about_desc_lbl = QLabel(
            self._tr("about_description", "Desktop and mobile spreadsheet editor."), hero
        )
        self._about_desc_lbl.setWordWrap(True)
        self._about_desc_lbl.setMinimumWidth(0)
        self._about_desc_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        meta.addWidget(self._about_desc_lbl)

        copy_lbl = QLabel("Copyright 2026 Berkay Gediz and SolidSheets contributors", hero)
        copy_lbl.setObjectName("SettingsRowHint")
        copy_lbl.setWordWrap(True)
        copy_lbl.setMinimumWidth(0)
        copy_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        meta.addWidget(copy_lbl)
        h_lay.addLayout(meta, 1)
        hero.setMinimumWidth(0)
        hero_v.addLayout(h_lay)

        div = QFrame(hero)
        div.setObjectName("SettingsRowDivider")
        div.setFixedHeight(1)
        hero_v.addWidget(div)

        # Left-aligned Apache 2.0 (plain), GitHub (icon), Issues (icon) - exact desktop layout!
        links_row = QHBoxLayout()
        links_row.setSpacing(8)
        lic_btn = QPushButton("Apache 2.0", hero)
        lic_btn.setObjectName("AboutLinkBtn")
        lic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        lic_btn.setMinimumHeight(30)
        lic_btn.setToolTip("https://www.apache.org/licenses/LICENSE-2.0")
        lic_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://www.apache.org/licenses/LICENSE-2.0"))
        )
        links_row.addWidget(lic_btn)

        self._about_gh_btn = QPushButton("GitHub", hero)
        self._about_gh_btn.setObjectName("AboutLinkBtn")
        self._about_gh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._about_gh_btn.setMinimumHeight(30)
        self._about_gh_btn.setIcon(line_icon("github", self._tokens.accent, 14))
        self._about_gh_btn.setToolTip("https://github.com/berkaygediz/SolidSheets")
        self._about_gh_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://github.com/berkaygediz/SolidSheets"))
        )
        links_row.addWidget(self._about_gh_btn)

        self._about_issues_btn = QPushButton(self._t("about_issues"), hero)
        self._about_issues_btn.setObjectName("AboutLinkBtn")
        self._about_issues_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._about_issues_btn.setMinimumHeight(30)
        self._about_issues_btn.setIcon(line_icon("bug", self._tokens.accent, 14))
        self._about_issues_btn.setToolTip("https://github.com/berkaygediz/SolidSheets/issues")
        self._about_issues_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://github.com/berkaygediz/SolidSheets/issues"))
        )
        links_row.addWidget(self._about_issues_btn)
        links_row.addStretch(1)
        hero_v.addLayout(links_row)
        l_lay.addWidget(hero)

        legal_card = QFrame(legal_tab)
        legal_card.setObjectName("StartScreenCard")
        legal_card.setMinimumWidth(0)
        lc_lay = QVBoxLayout(legal_card)
        lc_lay.setContentsMargins(16, 14, 16, 14)
        lc_lay.setSpacing(10)
        self._about_legal_hdr = QLabel(self._tr("start_legal_notices", "Legal notices"), legal_card)
        lhf = QFont(self.font())
        lhf.setPixelSize(14)
        lhf.setWeight(QFont.Weight.DemiBold)
        self._about_legal_hdr.setFont(lhf)
        lc_lay.addWidget(self._about_legal_hdr)

        self._legal_text_edit = QPlainTextEdit("", legal_card)
        self._legal_text_edit.setObjectName("LegalNoticesText")
        self._legal_text_edit.setReadOnly(True)
        self._legal_text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._legal_text_edit.setMinimumWidth(0)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        mono.setPixelSize(11)
        self._legal_text_edit.setFont(mono)
        self._legal_text_edit.setMinimumHeight(280)
        self._legal_text_edit.setMaximumHeight(540)
        install_touch_scroll(self._legal_text_edit, horizontal=False, vertical=True)
        lc_lay.addWidget(self._legal_text_edit)

        self._about_ship_note = QLabel(self._t("about_ship_note"), legal_card)
        self._about_ship_note.setObjectName("SettingsRowHint")
        self._about_ship_note.setWordWrap(True)
        self._about_ship_note.setMinimumWidth(0)
        self._about_ship_note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lc_lay.addWidget(self._about_ship_note)
        l_lay.addWidget(legal_card)
        l_lay.addStretch(1)
        self._about_tabs.addTab(self._wrap_page_scroll(legal_tab), self._tr("start_legal_notices", "Legal notices"))

        # Tab 2: Licenses - exact desktop layout 2-card compact structure (NO PyInstaller!)
        lic_tab = QWidget(self._about_tabs)
        lic_outer = QVBoxLayout(lic_tab)
        lic_outer.setContentsMargins(12, 12, 12, 12)
        lic_outer.setSpacing(10)
        lic_card = QFrame(lic_tab)
        lic_card.setObjectName("StartScreenCard")
        lic_lay = QVBoxLayout(lic_card)
        lic_lay.setContentsMargins(14, 12, 14, 12)
        lic_lay.setSpacing(2)
        self._about_third_party_hdr = QLabel(
            self._tr("about_third_party_heading", "Third-party libraries"), lic_card
        )
        tphf = QFont(self.font())
        tphf.setPixelSize(14)
        tphf.setWeight(QFont.Weight.DemiBold)
        self._about_third_party_hdr.setFont(tphf)
        lic_lay.addWidget(self._about_third_party_hdr)
        for idx, (name, lic_name, role) in enumerate(_THIRD_PARTY_LIBS):
            if idx > 0:
                div = QFrame(lic_card)
                div.setObjectName("SettingsRowDivider")
                div.setFixedHeight(1)
                lic_lay.addWidget(div)
            row = QWidget(lic_card)
            row.setMinimumWidth(0)
            rl = QVBoxLayout(row)
            rl.setContentsMargins(0, 4, 0, 4)
            rl.setSpacing(1)
            top_r = QHBoxLayout()
            top_r.setContentsMargins(0, 0, 0, 0)
            top_r.setSpacing(8)
            nl = QLabel(name, row)
            nl.setMinimumWidth(0)
            nl.setWordWrap(True)
            nf = QFont(self.font())
            nf.setPixelSize(12)
            nf.setWeight(QFont.Weight.DemiBold)
            nl.setFont(nf)
            pill = QLabel(lic_name, row)
            pf = QFont(self.font())
            pf.setPixelSize(10)
            pf.setWeight(QFont.Weight.DemiBold)
            pill.setFont(pf)
            pill.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
            self._license_pills.append(pill)
            top_r.addWidget(nl, 1)
            top_r.addWidget(pill, 0, Qt.AlignmentFlag.AlignTop)
            rl.addLayout(top_r)
            rl_desc = QLabel(role, row)
            rl_desc.setObjectName("SettingsRowHint")
            rl_desc.setWordWrap(True)
            rl_desc.setMinimumWidth(0)
            rl_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            rl.addWidget(rl_desc)
            lic_lay.addWidget(row)
        lic_outer.addWidget(lic_card)

        rt_card = QFrame(lic_tab)
        rt_card.setObjectName("StartScreenCard")
        rt_lay = QVBoxLayout(rt_card)
        rt_lay.setContentsMargins(14, 12, 14, 12)
        rt_lay.setSpacing(6)
        self._about_rt_hdr = QLabel(
            self._tr("about_runtime_heading", "Formats and bundled runtime"), rt_card
        )
        self._about_rt_hdr.setFont(tphf)
        rt_lay.addWidget(self._about_rt_hdr)
        for title_txt, detail_txt in (
            (
                "SSFS / SSFS64 Binary Format",
                "Native SolidSheets binary workbook format with streaming chunk storage.",
            ),
            (
                "Spreadsheet Formats (XLSX, XLS, CSV, JSON, Markdown, PDF)",
                "Local offline reading and export with zero network dependencies.",
            ),
        ):
            r_title = QLabel(title_txt, rt_card)
            rtf = QFont(self.font())
            rtf.setPixelSize(12)
            rtf.setWeight(QFont.Weight.DemiBold)
            r_title.setFont(rtf)
            r_title.setWordWrap(True)
            r_title.setMinimumWidth(0)
            r_desc = QLabel(detail_txt, rt_card)
            r_desc.setObjectName("SettingsRowHint")
            r_desc.setWordWrap(True)
            r_desc.setMinimumWidth(0)
            r_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            rt_lay.addWidget(r_title)
            rt_lay.addWidget(r_desc)
        lic_outer.addWidget(rt_card)
        lic_outer.addStretch(1)
        self._about_tabs.addTab(self._wrap_page_scroll(lic_tab), self._tr("start_licenses", "Licenses"))

        # Tab 3: Contributors (exact desktop layout card: intro, maintainer, search, Berkay Gediz, note)
        contrib_tab = QWidget(self._about_tabs)
        c_outer = QVBoxLayout(contrib_tab)
        c_outer.setContentsMargins(12, 14, 12, 14)
        c_card = QFrame(contrib_tab)
        c_card.setObjectName("StartScreenCard")
        c_lay = QVBoxLayout(c_card)
        c_lay.setContentsMargins(16, 14, 16, 14)
        c_lay.setSpacing(8)
        self._contrib_intro = QLabel(self._t("about_created_by"), c_card)
        self._contrib_intro.setWordWrap(True)
        c_lay.addWidget(self._contrib_intro)
        self._contrib_maint = QLabel(self._t("about_maintainer"), c_card)
        self._contrib_maint.setObjectName("SettingsRowHint")
        c_lay.addWidget(self._contrib_maint)
        self._contrib_search = QLineEdit(c_card)
        self._contrib_search.setPlaceholderText(self._t("about_search_contributors"))
        self._contrib_search.setClearButtonEnabled(True)
        c_lay.addWidget(self._contrib_search)
        self._contrib_list = QListWidget(c_card)
        self._contrib_list.addItem("Berkay Gediz")
        self._contrib_list.setMinimumHeight(90)
        self._contrib_list.setMaximumHeight(200)
        install_touch_scroll(self._contrib_list, horizontal=False, vertical=True)
        self._contrib_search.textChanged.connect(self._filter_contributors)
        c_lay.addWidget(self._contrib_list)
        self._contrib_note = QLabel(self._t("about_contrib_note"), c_card)
        self._contrib_note.setObjectName("SettingsRowHint")
        self._contrib_note.setWordWrap(True)
        c_lay.addWidget(self._contrib_note)
        c_outer.addWidget(c_card)
        c_outer.addStretch(1)
        self._about_tabs.addTab(self._wrap_page_scroll(contrib_tab), self._tr("start_contributors", "Contributors"))

        # Mobile scrollable tab pill strip (matches desktop layout backstage_about.py set_compact)
        self._about_tab_strip = QScrollArea(inner)
        self._about_tab_strip.setObjectName("SettingsCatStrip")
        self._about_tab_strip.setFrameShape(QFrame.Shape.NoFrame)
        self._about_tab_strip.setWidgetResizable(True)
        self._about_tab_strip.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._about_tab_strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._about_tab_strip.setFixedHeight(44)
        install_touch_scroll(self._about_tab_strip, horizontal=True, vertical=False)
        strip_host = QWidget(self._about_tab_strip)
        strip_host.setObjectName("SettingsNavInner")
        strip_row = QHBoxLayout(strip_host)
        strip_row.setContentsMargins(0, 2, 0, 2)
        strip_row.setSpacing(6)
        self._about_tab_btns: list[QPushButton] = []
        for idx, key in enumerate(("start_legal_notices", "start_licenses", "start_contributors")):
            tb = QPushButton(self._t(key), strip_host)
            tb.setObjectName("SettingsCatPill")
            tb.setFixedHeight(36)
            tb.setCursor(Qt.CursorShape.PointingHandCursor)
            tb.clicked.connect(lambda _c=False, i=idx: self._about_tabs.setCurrentIndex(i))
            strip_row.addWidget(tb)
            self._about_tab_btns.append(tb)
        strip_row.addStretch(1)
        self._about_tab_strip.setWidget(strip_host)
        self._about_tab_strip.setVisible(False)
        self._about_tabs.currentChanged.connect(self._sync_about_tab_strip)
        self._sync_about_tab_strip(0)

        lay.addWidget(self._about_tab_strip)
        lay.addWidget(self._about_tabs, 1)
        return inner

    def _sync_about_tab_strip(self, idx: int) -> None:
        for i, btn in enumerate(self._about_tab_btns):
            btn.setProperty("active", i == idx)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _filter_contributors(self, query: str) -> None:
        q = query.strip().casefold()
        for i in range(self._contrib_list.count()):
            item = self._contrib_list.item(i)
            item.setHidden(bool(q) and q not in item.text().casefold())

    def _ensure_license_loaded(self) -> None:
        if not self._license_loaded:
            self._legal_text_edit.setPlainText(_load_license_text())
            self._license_loaded = True

    def update_info(self, doc: Document) -> None:
        """Populate the stacked Backstage Info details & Print preview document."""
        self._active_doc = doc
        path = doc.path or ""
        name = os.path.basename(path) if path else self._t("new")
        location = _friendly_folder(path) if path else "-"
        fmt = Path(path).suffix.lstrip(".").upper() if path else "SSFS"
        used_cells = sum(len(sh._raw) for sh in doc.sheets)
        formula_cells = sum(len(sh._formula_keys) for sh in doc.sheets)
        modified = _recent_timestamp(path) or "-"
        self._info_doc_lbl.setText(name)
        values = {
            "name": name,
            "location": location,
            "format": fmt,
            "sheets": str(len(doc.sheets)),
            "active_sheet": doc.active_sheet.name,
            "used_cells": str(used_cells),
            "formulas": str(formula_cells),
            "modified": modified,
        }
        for fid, val in values.items():
            if fid in self._info_values:
                self._info_values[fid].setText(val)
        if self._current_page == "print":
            self.print_page.set_document(doc)

    def _filter_home_templates(self, raw: str) -> None:
        q = raw.strip().casefold()
        for card in self._home_cards:
            match = (
                not q
                or q in card._title_lbl.text().casefold()
                or q in card._desc_lbl.text().casefold()
            )
            card.setVisible(match)

    def _toggle_pin_home_recent(self) -> None:
        item = self._home_recent_list.currentItem()
        if item is not None and isinstance((p := item.data(Qt.ItemDataRole.UserRole)), str) and p:
            self.togglePinRecentRequested.emit(p)

    def _sync_home_recent_actions(self) -> None:
        item = self._home_recent_list.currentItem()
        has_sel = item is not None and isinstance(item.data(Qt.ItemDataRole.UserRole), str)
        self._home_pin_btn.setEnabled(has_sel)
        self._home_remove_btn.setEnabled(has_sel)
        self._home_open_sel_btn.setEnabled(has_sel)
        self._home_clear_btn.setEnabled(any(p not in self._pinned_files for p in self._recent_files))

    def _on_recent_item_clicked(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        if self._compact:
            self._on_recent_activated(item)

    def _remove_home_recent(self) -> None:
        item = self._home_recent_list.currentItem()
        if item is not None and isinstance((p := item.data(Qt.ItemDataRole.UserRole)), str) and p:
            self.removeRecentRequested.emit(p)

    def _open_home_selected_recent(self) -> None:
        item = self._home_recent_list.currentItem()
        if item is not None and isinstance((p := item.data(Qt.ItemDataRole.UserRole)), str) and p:
            self.openRecentRequested.emit(p)
        else:
            self.openFileRequested.emit()

    def _reflow_new_grid(self) -> None:
        query = self._new_filter.text().strip().casefold()
        while self._new_grid.count():
            self._new_grid.takeAt(0)
        shown = 0
        cols = 2 if self._compact else 5
        card_w = 152 if self._compact else 164
        card_h = 164 if self._compact else 168
        for card in self._new_cards:
            match = (
                not query
                or query in card._title_lbl.text().casefold()
                or query in card._desc_lbl.text().casefold()
            )
            card.setFixedSize(card_w, card_h)
            card.setVisible(match)
            if match:
                self._new_grid.addWidget(card, shown // cols, shown % cols)
                shown += 1
        self._new_builtin_count.setText(self._t("new_template_count").format(count=shown))
        self._refresh_personal_templates()

    def _populate_recent_lists(self) -> None:
        mtime_cache: dict[str, str] = {}
        ordered = [p for p in self._recent_files if p in self._pinned_files] + [
            p for p in self._recent_files if p not in self._pinned_files
        ]
        for lw, q_edit in (
            (self._home_recent_list, self._home_recent_filter),
            (self._open_recent_list, self._open_filter),
        ):
            query = q_edit.text().strip().casefold()
            lw.clear()
            matches = [p for p in ordered if not query or query in p.casefold()]
            if not matches:
                empty = QListWidgetItem(
                    self._tr("start_no_recent", "No recent workbooks yet.")
                )
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
                lw.addItem(empty)
                continue
            for path in matches:
                date = _recent_timestamp(path, mtime_cache)
                name = os.path.basename(path) or path
                ext = Path(path).suffix.lstrip(".").upper() or "FILE"
                meta = f"{ext}  \u2022  {date}" if date else ext
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setData(Qt.ItemDataRole.DisplayRole, f"{name}   [{meta}]")
                item.setData(Qt.ItemDataRole.UserRole + 1, name)
                item.setData(Qt.ItemDataRole.UserRole + 2, ext)
                item.setData(Qt.ItemDataRole.UserRole + 3, _friendly_folder(path))
                item.setData(Qt.ItemDataRole.UserRole + 4, date)
                item.setData(Qt.ItemDataRole.UserRole + 5, path in self._pinned_files)
                item.setToolTip(path)
                lw.addItem(item)

        self._open_count_lbl.setText(self._t("open_recent_count").format(count=len(self._recent_files)))
        self._sync_home_recent_actions()
        self._sync_open_selected_btn()

    def _on_recent_activated(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, str) and path:
            self.openRecentRequested.emit(path)

    def _remove_selected_recent(self) -> None:
        item = self._open_recent_list.currentItem()
        if item is None:
            return
        path = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(path, str) and path:
            self.removeRecentRequested.emit(path)

    def select_page(self, page: str) -> None:
        if page not in self._pages:
            return
        self._current_page = page
        if page == "about":
            self._ensure_license_loaded()
        elif page == "recover":
            self.recover_page.refresh()
        elif page == "print" and self._active_doc is not None:
            self.print_page.set_document(self._active_doc)
        self._stack.setCurrentIndex(self._pages[page])
        active_nav_id = "settings" if page == "options" else page
        for pid, btn in self._nav_btns.items():
            btn.setProperty("active", pid == active_nav_id)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def sync_document_state(
        self,
        has_document: bool,
        recent_files: list[str],
        pinned_files: set[str] | list[str] | None = None,
    ) -> None:
        self._has_document = bool(has_document)
        self._recent_files = list(recent_files)
        if pinned_files is not None:
            self._pinned_files = set(pinned_files)
        # Keep Back button ALWAYS visible and ENABLED (matches desktop layout: returns to Home if no doc)
        self._back_btn.setVisible(True)
        self._back_btn.setEnabled(True)
        for doc_page in ("info", "save", "save_as", "print", "export", "close"):
            if doc_page in self._nav_btns:
                self._nav_btns[doc_page].setEnabled(self._has_document)
        self._open_clear_btn.setEnabled(any(p not in self._pinned_files for p in self._recent_files))
        self._open_remove_btn.setEnabled(bool(self._recent_files))
        self._populate_recent_lists()

    def set_compact(self, compact: bool) -> None:
        if self._compact == compact:
            return
        self._compact = compact
        self._rail.setProperty("compact", compact)
        if compact:
            self._root_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._rail_outer.setDirection(QBoxLayout.Direction.LeftToRight)
            self._rail_header_box.setDirection(QBoxLayout.Direction.LeftToRight)
            self._nav_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._nav_layout.setContentsMargins(0, 0, 0, 0)
            self._home_recent_hdr.setDirection(QBoxLayout.Direction.TopToBottom)
            self._home_layout.setContentsMargins(12, 14, 12, 16)
            self._brand_row.setContentsMargins(2, 0, 2, 0)
            self._rail_header_box.setContentsMargins(0, 0, 0, 0)
            self._rail_header_box.setSpacing(6)
            self._brand_title.setVisible(False)
            self._autosave_row.setVisible(False)
            self._back_btn.setFixedSize(36, 34)
            self._rail.setMinimumWidth(0)
            self._rail.setMaximumWidth(16777215)
            self._rail.setFixedHeight(54)
            self._nav_scroll.setFixedHeight(42)
            self._rail_outer.setContentsMargins(8, 6, 8, 6)
        else:
            self._root_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            self._rail_outer.setDirection(QBoxLayout.Direction.TopToBottom)
            self._rail_header_box.setDirection(QBoxLayout.Direction.TopToBottom)
            self._nav_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self._nav_layout.setContentsMargins(0, 6, 0, 0)
            self._home_recent_hdr.setDirection(QBoxLayout.Direction.LeftToRight)
            self._home_layout.setContentsMargins(24, 22, 24, 24)
            self._brand_row.setContentsMargins(6, 0, 6, 4)
            self._rail_header_box.setContentsMargins(0, 0, 0, 6)
            self._rail_header_box.setSpacing(6)
            self._brand_title.setVisible(True)
            self._autosave_row.setVisible(True)
            self._back_btn.setMinimumSize(0, 34)
            self._back_btn.setMaximumSize(16777215, 34)
            self._rail.setMinimumHeight(0)
            self._rail.setMaximumHeight(16777215)
            self._nav_scroll.setMinimumHeight(0)
            self._nav_scroll.setMaximumHeight(16777215)
            self._rail.setFixedWidth(216)
            self._rail_outer.setContentsMargins(12, 18, 12, 18)
        self._rail.style().unpolish(self._rail)
        self._rail.style().polish(self._rail)
        self._about_tab_strip.setVisible(compact)
        self._about_tabs.tabBar().setVisible(not compact)
        for row in self._export_rows.values():
            row.set_compact(compact)
        self.settings_view.set_compact(compact)
        self.print_page.set_compact(compact)
        self.recover_page.set_compact(compact)
        self._reflow_new_grid()

    def set_tokens(self, tokens: ThemeTokens) -> None:
        self._tokens = tokens
        self._back_btn.setIcon(line_icon("back_undo", tokens.rail_text, 16))
        self._home_open_btn.setIcon(line_icon("open", tokens.text, 15))
        self._open_browse_btn.setIcon(line_icon("open", tokens.rail_active_text, 15))
        self._about_gh_btn.setIcon(line_icon("github", tokens.accent, 14))
        self._about_issues_btn.setIcon(line_icon("bug", tokens.accent, 14))
        self.rail_autosave_sw.set_tokens(tokens)
        for card in self._template_cards:
            card.set_tokens(tokens)
        pill_qss = (
            f"padding: 1px 6px; border-radius: 4px; background: {tokens.selection_bg}; "
            f"color: {tokens.selection_text};"
        )
        for pill in self._license_pills:
            pill.setStyleSheet(pill_qss)
        self._about_ver_pill.setStyleSheet(pill_qss)
        self.settings_view.set_tokens(tokens)
        self.print_page.set_tokens(tokens)
        self.recover_page.set_tokens(tokens)
        self._home_recent_list.viewport().update()
        self._open_recent_list.viewport().update()

    def retranslate(self, translator: Callable[[str], str]) -> None:
        self._t = translator
        self._greeting_lbl.setText(self._greeting_text())
        self._home_tpl_lbl.setText(self._t("start_templates"))
        self._home_open_btn.setText(self._t("start_open"))
        self._home_tpl_filter.setPlaceholderText(self._t("start_search_templates"))
        self._home_all_btn.setText(self._t("start_all_templates"))
        self._more_tpl_card.setText(self._t("start_all_templates"))
        self._home_recent_lbl.setText(self._t("start_recent"))
        self._home_recent_filter.setPlaceholderText(self._t("start_search_recent"))
        self._home_pin_btn.setText(self._t("start_pin"))
        self._home_remove_btn.setText(self._t("start_remove"))
        self._home_clear_btn.setText(self._t("start_clear"))
        self._home_open_sel_btn.setText(self._t("start_open"))
        self.rail_autosave_lbl.setText(self._t("start_autosave"))
        self.rail_autosave_sw.setAccessibleName(self._t("start_autosave"))
        self._new_title_lbl.setText(self._t("start_templates"))
        self._new_browse_btn.setText(self._t("new_open_template"))
        self._new_refresh_btn.setText(self._t("recover_refresh"))
        self._new_folder_lbl.setText(f"{self._t('new_templates_folder')}: {_personal_templates_dir()}")
        self._new_builtin_lbl.setText(self._t("new_builtin_templates"))
        self._new_personal_lbl.setText(self._t("new_my_templates"))
        self._new_filter.setPlaceholderText(self._t("start_search_templates"))
        self._open_title_lbl.setText(self._t("open_page_title"))
        self._open_browse_btn.setText(self._t("start_browse"))
        self._open_sel_btn.setText(self._t("start_open"))
        self._open_filter.setPlaceholderText(self._t("start_search_recent"))
        self._open_remove_btn.setText(self._t("start_remove"))
        self._open_clear_btn.setText(self._t("start_clear"))
        self._info_title_lbl.setText(self._t("info_page_title"))
        self._info_stats_hdr.setText(self._t("info_stats_heading"))
        self._info_details_hdr.setText(self._t("info_details_heading"))
        for fid, key in (
            ("name", "info_workbook_name"),
            ("location", "info_location"),
            ("format", "info_format"),
            ("sheets", "info_sheets_count"),
            ("active_sheet", "info_active_sheet"),
            ("used_cells", "info_used_cells"),
            ("formulas", "info_formula_cells"),
            ("modified", "info_modified"),
        ):
            self._info_labels[fid].setText(self._t(key))
        if self._active_doc is not None and not self._active_doc.path:
            self._info_values["name"].setText(self._t("new"))
            self._info_doc_lbl.setText(self._t("new"))
        self._export_title_lbl.setText(self._t("export_title"))
        self._export_print_btn.setText(self._t("print_action").replace("&", "").rstrip("."))
        self._export_confirm_btn.setText(self._t("start_export"))
        for fmt_id, title_key, desc_key in _EXPORT_FORMATS:
            self._export_rows[fmt_id].set_texts(self._t(title_key), self._t(desc_key))
        self._about_title_lbl.setText(self._t("start_about"))
        self._about_desc_lbl.setText(self._t("about_description"))
        self._about_legal_hdr.setText(self._t("start_legal_notices"))
        self._about_third_party_hdr.setText(self._t("about_third_party_heading"))
        self._about_rt_hdr.setText(self._t("about_runtime_heading"))
        self._about_ship_note.setText(self._t("about_ship_note"))
        self._about_issues_btn.setText(self._t("about_issues"))
        self._contrib_intro.setText(self._t("about_created_by"))
        self._contrib_maint.setText(self._t("about_maintainer"))
        self._contrib_note.setText(self._t("about_contrib_note"))
        self._contrib_search.setPlaceholderText(self._t("about_search_contributors"))
        for i, key in enumerate(("start_legal_notices", "start_licenses", "start_contributors")):
            self._about_tabs.setTabText(i, self._t(key))
            self._about_tab_btns[i].setText(self._t(key))
        self._back_btn.setToolTip(self._t("start_back"))
        self._back_btn.setAccessibleName(self._t("start_back"))
        for page_id, key in (
            ("home", "start_home"),
            ("new", "start_new"),
            ("open", "start_open"),
            ("info", "start_info"),
            ("recover", "start_recover"),
            ("save", "save"),
            ("save_as", "save_as"),
            ("print", "print_action"),
            ("export", "start_export"),
            ("close", "start_close"),
            ("settings", "start_options"),
            ("about", "start_about"),
        ):
            self._nav_btns[page_id].setText(self._t(key).replace("&", "").rstrip("."))
        for card in self._template_cards:
            card.retranslate(translator)
        self._reflow_new_grid()
        self.settings_view.retranslate(translator)
        self.print_page.retranslate(translator)
        self.recover_page.retranslate(translator)
        self._populate_recent_lists()
