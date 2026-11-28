# API notes

OpenAPI is available at `/docs` in development. Admin endpoints require a bearer access JWT. Authentication tokens: access JWT plus a hashed, rotated refresh token. Public attendance flow: `POST /api/attendance/scan` → `POST /api/attendance/verify-face` → action-specific `POST /api/attendance/check-in` or `check-out`. Verification receipts are short lived and bound to the selected action and QR session.

Employee listing accepts `search`, `department`, `offset`, and `limit`. Attendance listing accepts `start_date`, `end_date`, `department`, `employee_id`, `status_filter`, `offset`, and `limit`. Export formats are `csv`, `xlsx`, and `pdf`.
