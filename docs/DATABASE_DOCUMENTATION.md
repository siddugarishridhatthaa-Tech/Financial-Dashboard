# FinPulse AI — MySQL 8 Database Documentation

The relational schema is defined in [`database/schema.sql`](../database/schema.sql), mirrored in SQLAlchemy ORM models under [`backend/app/models/`](../backend/app/models/), and versioned via Flask-Migrate / Alembic in [`backend/migrations/`](../backend/migrations/).

## Design Principles

1. **Monetary Precision:** All currency amounts use `DECIMAL(15, 2)` (`Numeric(15, 2)`), avoiding floating-point rounding drift.
2. **User Data Isolation:** Every financial table carries a `user_id` foreign key with `ON DELETE CASCADE` and indexed lookups (`idx_tx_user_date`, `idx_budgets_user_period`, etc.).
3. **Referential Integrity & Deduplication:**
   - Budgets enforce `UNIQUE (user_id, category_name, month, year)` using `'ALL'` for overall monthly budgets.
   - Notifications enforce `UNIQUE (user_id, dedup_key)` alongside boolean flags (`alert_50_sent`, `alert_80_sent`, `alert_100_sent`, `alert_exceeded_sent`) to guarantee zero duplicate threshold alerts.
4. **Auditability:** All authentication events, transactions, budget/goal changes, and administrative actions write structured rows to `audit_logs`.

---

## Tables Overview (14 Normalized Tables)

| # | Table | Purpose | Key Constraints & Indexes |
|---|---|---|---|
| 1 | `roles` | Authorization roles (`user`, `admin`) | `uq_roles_name` |
| 2 | `users` | Registered user accounts & Argon2 hashes | `uq_users_email`, `fk_users_role`, `idx_users_role_id`, `idx_users_is_active` |
| 3 | `user_settings` | Currency, theme, income target, alert toggles | `uq_user_settings_user`, `fk_user_settings_user` |
| 4 | `password_reset_tokens` | SHA-256 hashed single-use password reset tokens | `uq_prt_token_hash`, `idx_prt_user_id`, `idx_prt_expires_at` |
| 5 | `income_categories` | Global (`user_id IS NULL`) & custom income categories | `uq_income_cat_user_name`, `idx_income_cat_active` |
| 6 | `expense_categories` | Global & custom expense categories with business flag | `uq_expense_cat_user_name`, `idx_expense_cat_active` |
| 7 | `transactions` | Unified income & expense ledger | `chk_tx_amount_positive`, `idx_tx_user_date`, `idx_tx_user_type`, `idx_tx_user_type_cat` |
| 8 | `budgets` | Monthly overall & category-wise spending caps + alert state | `uq_budget_user_cat_period`, `idx_budgets_user_period`, `chk_budget_month` |
| 9 | `savings_goals` | Savings targets, accumulated amounts, target dates | `chk_goal_target_positive`, `idx_savings_user_status` |
| 10 | `savings_contributions` | Individual deposits linked to `savings_goals` | `chk_contrib_amount_positive`, `idx_contrib_goal`, `idx_contrib_user_date` |
| 11 | `notifications` | In-app alerts (budget, unusual spend, goals, reports) | `uq_notif_user_dedup`, `idx_notif_user_read` |
| 12 | `ai_insights` | Stored AI summaries, forecasts, chat records, token counts | `idx_ai_user_type` |
| 13 | `recurring_transactions` | Scheduled upcoming bills & recurring inflows | `chk_rec_amount_positive`, `idx_recurring_user_due` |
| 14 | `audit_logs` | Security & admin activity trail | `idx_audit_actor`, `idx_audit_action` |
