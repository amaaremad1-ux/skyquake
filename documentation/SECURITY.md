# SKYQUAKE X — Security Architecture

> Security architecture for the SKYQUAKE X platform.

## 0. Authentication Bypass (current default)

**This local build ships with authentication bypassed.** Requests without a bearer token are resolved to the local administrator account, and the frontend never shows a login screen — opening the app grants full administrator access immediately.

- Controlled by `AUTH_REQUIRED` (env) / `auth_required` (`backend/config.py`), **default `false`**.
- Set `AUTH_REQUIRED=true` to restore token-based sign-in; the `/api/auth/login` and `POST /api/auth/demo` endpoints remain available and functional.
- While bypassed, an explicitly supplied (valid) token is still honored, so legacy viewer tokens remain read-only. The frontend discards any stored token at startup in bypass mode (`/api/auth/me` reports `auth_mode: "bypass"`).
- Do not expose this configuration to an untrusted network. It is intended for single-user local development.

## 1. Authentication (when AUTH_REQUIRED=true)

- Password hashing: PBKDF2-HMAC-SHA256 with configurable iterations (default 260,000).
- Sessions: HMAC-signed JWT tokens (HS256).
- Token TTL: Configurable (default 720 minutes / 12 hours).

## 2. Role-Based Access Control

| Role | Permissions |
| administrator | Full access including user management, data import, configuration |
| researcher | Read/write access to events, observations, labs, workflows |
| analyst | Read-only access (can run analysis but not modify core data) |
| reviewer | Read-only access to events, can create reviews |
| viewer | Read-only access to public data |

## 3. Input Validation

- Pydantic schemas for all API endpoints.
- Station code pattern validation: ^[A-Za-z0-9_.-]+$.
- Parameter validation for laboratory inputs.
- File upload validation (type, size limits).

## 4. Rate Limiting

- In-process fixed-window limiter (default 80 requests per 60 seconds per client).
- Production deployment should use Redis-based rate limiting.
- Write endpoints have stricter limits than read endpoints.

## 5. API Protection

- CORS configured with allow-list (default: localhost:5173, 127.0.0.1:5173).
- Security headers: X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy.
- Request ID tracking for audit and debugging.
- All errors logged with request IDs (not exposed to clients).

## 6. Secrets Management

- NEVER hardcode secrets in source code.
- Secrets read from environment variables.
- Local development fallback: data/.local_secret (created at runtime).
- Production: use environment variables or a secrets manager.

## 7. Database Security

- SQLite database file is not world-readable in production.
- Directory permissions: drwx------ (700) on data directory.
- WAL mode for safe concurrent access.

## 8. Logging

- Structured JSON logging.
- No secrets in logs.
- Request IDs propagated through all log entries.
- Logs go to stdout/stderr for containerized deployment.

## 9. File Upload Security

- Maximum file size: 25 MB (configurable).
- No executable file uploads.
- Waveforms stored with SHA-256 checksums.

## 10. Deployment Security

- Nginx reverse proxy recommended for production.
- TLS termination at reverse proxy.
- Database directory with restricted permissions.
- Rate limiting at reverse proxy level for production.
- Regular dependency updates.

## 11. Known Limitations

- Rate limiting is in-process (not distributed in current setup).
- No HTTPS enforcement within the application (should be handled by reverse proxy).
- Input sanitization for file paths could be enhanced for public deployment.
- Authentication is stateless JWT (no refresh tokens currently).
