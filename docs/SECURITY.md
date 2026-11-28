# Security notes

- Admin passwords use Argon2. Access JWTs are short lived; refresh tokens are one-time rotated and stored hashed.
- Keep `JWT_SECRET`, Telegram bot credentials, biometric encryption key, and provider credentials outside source control. Use HTTPS for all deployed traffic.
- Templates are encrypted with Fernet at rest when `BIOMETRIC_ENCRYPTION_KEY` is configured. Restrict database/key access and never return templates in API output.
- Provider verification is server-side and fails closed. The browser cannot submit employee identity, timestamp, attendance status, or a trusted verification result.
- QR scans create opaque, expiring, single-use server sessions. Static QR does not establish physical presence; optional GPS checks are spoofable risk signals.
- Authentication, QR, verification, and attendance writes are rate-limited. Review thresholds and proxy configuration before public deployment.
- Admin corrections require a reason and create an audit record. Preserve audit logs and access them only through trusted operations.
- Establish retention, employee consent, data-subject deletion, incident response, and backup-key rotation procedures before collecting biometric data.
