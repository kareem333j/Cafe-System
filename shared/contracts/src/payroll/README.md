# Branch payroll

Owner session and CSRF required. GET /api/v1/management/{grant}/payroll/{branch}/{period}/ with current or YYYY-MM returns a versioned EGP minor-unit statement. POST sends the revision, an action and fields with an Idempotency-Key UUID. An identical retry returns refreshed data. A stale revision or closed period returns 409. Unknown or invalid inputs return 422. No payroll identity is a login. Closed statements include their original print settings. Payments are recorded separately.
