-- =============================================================================
-- AI-Powered Financial Dashboard - Reference & Optional Demo Seed Data
-- =============================================================================

USE financial_dashboard;

-- Default Roles
INSERT INTO roles (name, description)
VALUES
    ('user', 'Standard authenticated user with access to personal/business financial workspace'),
    ('admin', 'Platform administrator with access to user management, analytics, categories, and audit logs')
ON DUPLICATE KEY UPDATE description = VALUES(description);

-- Default Income Categories (user_id = NULL => global default)
INSERT INTO income_categories (user_id, name, icon, color, is_default, is_active)
SELECT NULL, 'Salary', 'bi-briefcase', '#0F766E', 1, 1 WHERE NOT EXISTS (SELECT 1 FROM income_categories WHERE user_id IS NULL AND name = 'Salary');
INSERT INTO income_categories (user_id, name, icon, color, is_default, is_active)
SELECT NULL, 'Business Revenue', 'bi-shop', '#1D4ED8', 1, 1 WHERE NOT EXISTS (SELECT 1 FROM income_categories WHERE user_id IS NULL AND name = 'Business Revenue');
INSERT INTO income_categories (user_id, name, icon, color, is_default, is_active)
SELECT NULL, 'Freelancing', 'bi-laptop', '#0284C7', 1, 1 WHERE NOT EXISTS (SELECT 1 FROM income_categories WHERE user_id IS NULL AND name = 'Freelancing');
INSERT INTO income_categories (user_id, name, icon, color, is_default, is_active)
SELECT NULL, 'Investments', 'bi-graph-up-arrow', '#16A34A', 1, 1 WHERE NOT EXISTS (SELECT 1 FROM income_categories WHERE user_id IS NULL AND name = 'Investments');
INSERT INTO income_categories (user_id, name, icon, color, is_default, is_active)
SELECT NULL, 'Other Income', 'bi-cash-coin', '#65A30D', 1, 1 WHERE NOT EXISTS (SELECT 1 FROM income_categories WHERE user_id IS NULL AND name = 'Other Income');

-- Default Expense Categories (user_id = NULL => global default)
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Food', 'bi-cup-hot', '#F59E0B', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Food');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Shopping', 'bi-bag', '#EC4899', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Shopping');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Transportation', 'bi-car-front', '#6366F1', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Transportation');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Rent', 'bi-house-door', '#0EA5E9', 1, 1, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Rent');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Electricity', 'bi-lightning-charge', '#EAB308', 1, 1, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Electricity');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Education', 'bi-mortarboard', '#8B5CF6', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Education');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Healthcare', 'bi-heart-pulse', '#EF4444', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Healthcare');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Entertainment', 'bi-film', '#F97316', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Entertainment');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Business Expenses', 'bi-building', '#1E3A8A', 1, 1, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Business Expenses');
INSERT INTO expense_categories (user_id, name, icon, color, is_default, is_business_expense, is_active)
SELECT NULL, 'Other', 'bi-three-dots', '#64748B', 1, 0, 1 WHERE NOT EXISTS (SELECT 1 FROM expense_categories WHERE user_id IS NULL AND name = 'Other');

-- NOTE: Admin account and optional "Demo Business Owner" sample records are seeded
-- securely via `python database/init_db.py --with-demo` so password hashes are
-- generated dynamically from environment variables rather than hardcoded in SQL.
