# FinPulse AI — AI-Powered Financial Dashboard Web Application

## 1. Project Introduction

FinPulse AI is a production-oriented, full-stack financial management SaaS web application built with **Python (Flask)**, **SQLAlchemy ORM**, **MySQL 8**, **Bootstrap 5**, and **Chart.js**. It empowers business owners, shop owners, freelancers, employees, students, and families to track income and expenses, enforce monthly budgets with automated threshold alerts, achieve savings goals, generate PDF/Excel/CSV financial reports, and query an AI Financial Assistant grounded strictly in their real database records.

---

## 2. Key Features

- **Authentication & RBAC:** Registration, login, logout, forgot/reset password with SHA-256 token hashing, profile & preferences, password change, Argon2 password hashing, CSRF protection, rate limiting, and separate `user` / `admin` roles.
- **Interactive SaaS Dashboard:** 6 real-time KPI cards (Total Income, Total Expenses, Remaining Balance, Total Savings, Monthly Budget, Budget Remaining), date filters (`Today`, `This Week`, `This Month`, `Last Month`, `This Year`, `Custom Range`), 4 Chart.js visualizations, recent transactions, upcoming bills, budget progress bars, savings goals, and AI summary.
- **Income & Expense Management:** Full CRUD, search, category & payment-method filters, date filtering, sorting, pagination, and business P&L tagging.
- **Budget Management & Alerts:** Overall monthly and category-wise budgets with deduplicated alerts at **50%**, **80%**, **100%**, and **Exceeded**.
- **Savings Goals:** Target tracking, contribution history, completion notifications, and goal progress bar charts.
- **AI Financial Assistant:** Expense & revenue statistical forecasting (clearly labeled as estimates), spending concentration analysis, savings recommendations, unusual spending detection, monthly NLG summaries, and interactive Q&A chat — with optional OpenAI/Gemini API integration and zero-dependency statistical fallback.
- **Financial Reports & Exports:** Daily, weekly, monthly, quarterly, yearly, income, expense, profit & loss, cash flow, and savings reports exportable to **PDF (ReportLab)**, **Excel (OpenPyXL)**, and **CSV**.
- **Admin Panel:** Platform KPIs, user activation/deactivation, default category management, AI API usage/token monitoring, and searchable audit logs.
- **Light & Dark Themes:** Responsive mobile, tablet, and desktop layout with persistent theme selection.

---

## 3. Technology Stack

- **Frontend:** HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Bootstrap Icons, Chart.js 4
- **Backend:** Python 3.11+, Flask 3.1, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF (CSRF), Flask-Limiter, Argon2 (`argon2-cffi`)
- **Database:** MySQL 8 (14 normalized tables, `DECIMAL(15,2)` monetary precision) + SQLite support for automated testing/local quickstart
- **Reporting & AI:** ReportLab (PDF), OpenPyXL (Excel), statistical forecasting + optional OpenAI / Gemini REST integration
- **Testing:** Pytest & Pytest-Cov

---

## 4. Prerequisites

- Windows 10/11 (or macOS/Linux)
- Python 3.11+ (tested on Python 3.14.6)
- MySQL Server 8.0+
- Git (optional)

---

## 5. Python Installation (Windows)

1. Download Python from [python.org](https://www.python.org/downloads/windows/).
2. Run the installer and check **"Add Python to PATH"**.
3. Verify in PowerShell:
   ```powershell
   python --version
   pip --version
   ```

---

## 6. MySQL Installation (Windows)

1. Download **MySQL Installer for Windows** from [dev.mysql.com](https://dev.mysql.com/downloads/installer/).
2. Install **MySQL Server 8.0** and configure your `root` password on port `3306`.
3. Ensure the `MySQL80` Windows service is running:
   ```powershell
   Get-Service -Name "*MySQL*"
   ```

---

## 7. Database Creation

You can create the MySQL database either using the MySQL CLI or automatically via `database/init_db.py`:

```powershell
# Option A: Using MySQL CLI directly
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS financial_dashboard CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -u root -p financial_dashboard < database\schema.sql
mysql -u root -p financial_dashboard < database\seed.sql
```

Or use Option B (automated initialization + migrations) after configuring `.env` in Steps 8–10.

---

## 8. Environment Variable Configuration

Copy `.env.example` to `.env` and update your secrets and MySQL credentials:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:
- Set a strong random `SECRET_KEY`.
- Set `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `DATABASE_URL`:
  ```env
  DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@127.0.0.1:3306/financial_dashboard?charset=utf8mb4
  ```
- Set `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and `ADMIN_NAME`.
- Optional AI API configuration (leave `AI_PROVIDER=fallback` to run completely free with built-in statistical analytics):
  ```env
  AI_PROVIDER=openai   # or gemini, or fallback
  OPENAI_API_KEY=sk-...
  GEMINI_API_KEY=AIza...
  ```

---

## 9. Dependency Installation (Windows PowerShell)

```powershell
cd financial-dashboard
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

---

## 10. Database Migration

Run Alembic migrations via Flask-Migrate against your configured database:

```powershell
$env:FLASK_APP = "backend/run.py"
flask db upgrade --directory backend\migrations
```

---

## 11. Admin Account & Optional Sample Data Creation

Initialize reference roles, default categories, and your Admin account (reads `ADMIN_EMAIL` and `ADMIN_PASSWORD` from `.env`):

```powershell
python database\init_db.py
```

To also seed the optional **Demo Business Owner** demonstration dataset (`demo@finpulse.app`, isolated with `is_demo=True`, ₹50,000 monthly income, ₹30,000 monthly expenses, ₹20,000 net balance, 40% savings rate):

```powershell
python database\init_db.py --with-demo
```

---

## 12. Application Startup

Development mode:
```powershell
python backend\run.py
```

Production-style WSGI server on Windows (`waitress`):
```powershell
waitress-serve --host=127.0.0.1 --port=5000 backend.run:app
```

---

## 13. Frontend Access

Open your browser to:
- **Login / Register:** `http://127.0.0.1:5000/login`
- **User Dashboard:** `http://127.0.0.1:5000/dashboard`
- **Admin Panel:** `http://127.0.0.1:5000/admin` (requires admin login)

---

## 14. API Documentation

Full endpoint specifications, request parameters, and response schemas are documented in:
- [`docs/API_DOCUMENTATION.md`](docs/API_DOCUMENTATION.md)
- [`docs/DATABASE_DOCUMENTATION.md`](docs/DATABASE_DOCUMENTATION.md)

---

## 15. Testing Instructions

Run the full automated Pytest test suite (uses an isolated in-memory SQLite test database so your MySQL data is untouched):

```powershell
pytest -v
```

With coverage:
```powershell
pytest --cov=backend/app -v
```

---

## 16. Production Deployment Instructions

1. Set `FLASK_ENV=production` and `SESSION_COOKIE_SECURE=True` in `.env` behind HTTPS (Nginx / Caddy / Cloud Load Balancer).
2. Use a dedicated, least-privilege MySQL 8 user and strong 64-character `SECRET_KEY`.
3. Run `flask db upgrade --directory backend/migrations` as part of release deployment.
4. Serve with `gunicorn` (Linux) or `waitress-serve` (Windows):
   ```bash
   gunicorn -w 4 -b 0.0.0.0:8000 "backend.run:app"
   ```
5. Configure Redis (`RATELIMIT_STORAGE_URI=redis://...`) for distributed rate limiting across multiple worker processes.
