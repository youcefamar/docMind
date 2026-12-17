# Security policy

DocMind targets a trusted local workstation. Keep the web port on loopback and
the backend private. For shared deployments, review TLS, login rate limits,
host access, backup encryption and document parser isolation first.

FastAPI enforces admin and category permissions. Local administrators with
filesystem or Docker access can read documents and change accounts. SQLite,
indexes and originals are stored unencrypted by the application. Use disk
encryption and limit access to the data directory and model files.

Passwords use salted [scrypt](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
The database stores digests of opaque session tokens. See the
[deployment guide](docs/deployment.md) for session revocation and backups.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting option if available, or contact
the repository maintainer privately through their GitHub profile. Include
the affected revision, impact and a minimal reproduction using synthetic
documents. Keep credentials, tokens and confidential files out of reports
and public issues.
