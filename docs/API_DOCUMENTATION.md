# FinPulse AI — REST API Documentation

All API responses follow a consistent JSON envelope:

```json
{
  "success": true,
  "message": "Human-readable status message",
  "data": {},
  "meta": { "page": 1, "per_page": 20, "total": 45, "pages": 3 }
}
```

Errors return `success: false` with an appropriate HTTP status code (`400`, `401`, `403`, `404`, `409`, `429`, `500`).

> **CSRF Protection:** Mutating requests (`POST`, `PUT`, `DELETE`) from browser sessions must include the `X-CSRFToken` header (issued via `<meta name="csrf-token">` or `GET /api/auth/csrf-token`).

---

## 1. Authentication & Profile (`/api/auth`)

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/api/auth/csrf-token` | Public | Issues a fresh CSRF token |
| POST | `/api/auth/register` | Public | Register a new user (`full_name`, `email`, `password`, `account_type`, `phone`) |
| POST | `/api/auth/login` | Public | Authenticate with `email`, `password`, optional `remember` |
| POST | `/api/auth/logout` | User | Terminate current session and log audit event |
| POST | `/api/auth/forgot-password` | Public | Generate a time-limited SHA-256 hashed reset token |
| POST | `/api/auth/reset-password` | Public | Consume `token` and set `new_password` |
| GET | `/api/auth/profile` | User | Retrieve authenticated user profile & settings |
| PUT | `/api/auth/profile` | User | Update name, phone, account_type, currency, theme, alert preferences |
| PUT | `/api/auth/change-password` | User | Verify `current_password` and update to `new_password` |

---

## 2. Dashboard (`/api/dashboard`)

| Method | Endpoint | Query Parameters | Description |
|---|---|---|---|
| GET | `/api/dashboard/summary` | `period` (`today`, `this_week`, `this_month`, `last_month`, `this_year`, `custom`, `all`), `start_date`, `end_date` | Returns 6 KPI summary metrics, recent transactions, upcoming bills, budgets, goals, unread count, and AI summary |
| GET | `/api/dashboard/charts` | `period`, `start_date`, `end_date` | Returns 6-month Income vs Expenses, Net Cash Flow, Savings Growth, and Category Breakdown series |

---

## 3. Income Management (`/api/income`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/income` | List income with `q`, `category`, `payment_method`, `start_date`, `end_date`, `sort_by`, `sort_dir`, `page`, `per_page` |
| POST | `/api/income` | Create income (`title`, `amount`, `category`, `date`, `payment_method`, `description`, `is_business`) |
| PUT | `/api/income/{id}` | Update an income entry owned by current user |
| DELETE | `/api/income/{id}` | Delete an income entry owned by current user |
| GET | `/api/income/categories` | List active default and user-defined income categories |

---

## 4. Expense Management (`/api/expenses`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/expenses` | List expenses with search, category, payment_method, date range, sort, pagination |
| POST | `/api/expenses` | Create expense; automatically evaluates monthly budget thresholds (50/80/100/exceeded) and unusual spending detection |
| PUT | `/api/expenses/{id}` | Update an expense owned by current user and re-evaluate budgets |
| DELETE | `/api/expenses/{id}` | Delete an expense owned by current user |
| GET | `/api/expenses/categories` | List active default and user-defined expense categories |

---

## 5. Budget Management (`/api/budgets`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/budgets` | List budgets for `month` and `year` with real-time `spent`, `remaining`, `utilization_percent`, and `status` |
| POST | `/api/budgets` | Create overall (`is_overall: true`, `category: "ALL"`) or category-specific monthly budget |
| PUT | `/api/budgets/{id}` | Update budget limit and re-evaluate threshold alerts |
| DELETE | `/api/budgets/{id}` | Delete a budget |

---

## 6. Savings Goals (`/api/savings`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/savings` | List savings goals with remaining balance, progress %, contributions, and aggregate totals |
| POST | `/api/savings` | Create a savings goal (`title`, `target_amount`, `saved_amount`, `target_date`, `category`, `notes`) |
| PUT | `/api/savings/{id}` | Update savings goal details or status |
| DELETE | `/api/savings/{id}` | Delete savings goal and cascaded contributions |
| POST | `/api/savings/{id}/contribute` | Record a contribution (`amount`, `contribution_date`, `note`) and trigger completion notification when reached |

---

## 7. Reports & Exports (`/api/reports`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/reports/monthly` | Monthly report JSON (`year`, `month`) |
| GET | `/api/reports/yearly` | Yearly report JSON (`year`) |
| GET | `/api/reports/generate` | Flexible report (`type` = `daily`, `weekly`, `monthly`, `quarterly`, `yearly`, `income`, `expense`, `profit_loss`, `cash_flow`, `savings`) |
| GET | `/api/reports/export/pdf` | Download ReportLab-generated PDF report |
| GET | `/api/reports/export/excel` | Download OpenPyXL-generated `.xlsx` workbook |
| GET | `/api/reports/export/csv` | Download UTF-8 CSV transaction export |

---

## 8. AI Financial Assistant (`/api/ai`)

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/ai/insights` | Generate monthly natural-language summary, top spending categories, unusual transactions, and savings recommendations |
| POST | `/api/ai/predict` | Forecast future expenses and revenue (`horizon_months`: 1-6), clearly marked `is_estimate: true` |
| POST | `/api/ai/chat` | Natural-language Q&A strictly grounded in the authenticated user's database records |

---

## 9. Notifications & Recurring Bills

- `GET /api/notifications`, `PUT /api/notifications/{id}/read`, `PUT /api/notifications/read-all`, `DELETE /api/notifications/{id}`
- `GET /api/recurring`, `POST /api/recurring`, `DELETE /api/recurring/{id}`

---

## 10. Admin Panel (`/api/admin`) — Admin Role Required

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/admin/dashboard` | Total/active users, total transactions, platform volumes, AI call & token usage, recent audit logs |
| GET | `/api/admin/users` | Paginated user directory with search (`q`) and `status` filters |
| PUT | `/api/admin/users/{id}` | Activate/deactivate accounts or adjust roles (self-demotion/self-deactivation blocked; logged in `audit_logs`) |
| GET | `/api/admin/analytics` | Account segment distribution, top platform expense categories, AI provider usage |
| GET | `/api/admin/logs` | Paginated audit log viewer |
| GET/POST/DELETE | `/api/admin/categories` | Manage global default income and expense categories |
