# Named access for Phase 5.5

Stay on the existing Phase 5.5 database at revision 005h. This migration adds accounts at 005i. Phase 6 needs rebasing first. New installs run env_init.py once without flags. For an existing Mac install use the following commands inside the repo.

```sh
export COMPOSE_PROJECT_NAME=resolve55
python3 env_init.py --add-login
docker compose config -q
docker compose build verify
docker compose up --build -d
docker compose run --rm verify python -m app.accounts create aparna --role admin
```

Choose a unique password of 8–128 characters for customers or 15–128 for staff at the hidden prompts. Open http://localhost:8080 and sign in. The CLI requires trusted operator access to Docker and database-owner privileges. No browser account can create users. Each username is permanent. Reset re-enables an account and invalidates prior sessions.

```sh
docker compose run --rm verify python -m app.accounts create support1 --role agent
docker compose run --rm verify python -m app.accounts create manager1 --role manager
docker compose run --rm verify python -m app.accounts create buyer1 --role customer --buyer buyer-01
docker compose run --rm verify python -m app.accounts disable support1
docker compose run --rm verify python -m app.accounts reset support1
```

Use your configured CUSTOMER_ID instead of buyer-01 if different, or a registered buyer ID on this desk. Verify identity and order ownership before granting a login.

| Permission | Customer | Agent | Manager | Admin |
|---|---|---|---|---|
| Submit and poll own tickets | Yes | No | No | No |
| Dashboard, queue and decision traces | No | Yes | Yes | Yes |
| CSV imports, attachment downloads, decisions | No | No | Yes | Yes |
| Internal metrics | No | No | No | Yes |

The API accepts short-lived signed sessions. An HttpOnly cookie restores active sessions after refresh. Remember me extends customer sessions to 24 hours. Sign out revokes that session in Redis. Missing Redis prevents access. A reset or disable changes the PostgreSQL version checked on subsequent requests. Active sessions expire after 15 minutes. The login budget is six attempts per username per minute. A single simultaneous scrypt check per API process bounds memory but can return 429 during bursts. Static tokens are for isolated fixture tests only. Never serve the verify container as a web server or enable TEST_FIXTURE_AUTH on the API.

Use a disposable database for verification. The access suite creates accounts and a ticket. The load probe uses a transient agent account. Neither needs real customer data.

```sh
docker compose run --rm verify python -m tests.access
docker compose run --rm verify python -m tests.load
```

Keep this deployment local. TLS, MFA, delegated identity administration, access reviews, monitoring credentials and a password recovery process remain deployment work. An interrupted logout clears the browser state but may leave the server session valid until expiry. Agents see desk-wide claims and trace metadata. Review data minimization before onboarding real staff.

Compose enables SQLAlchemy connection reuse only for the API. Budget up to eight connections per ASGI process plus separate worker and maintenance connections. The API waits up to five seconds for an available connection. Keep API_POOL unset in workers because they create new event loops per task.

### Customer signup (005k)

Select Create account at the sign-in screen. Enter a full name, email and 8–128 character password. Staff provisioning remains operator-only. The database creates a separate customer with risk score 30 to require manual review pending verification. No order is assigned automatically. A trusted merchant must independently verify ownership and associate orders with the generated buyer ID through its own provisioning process. Email verification is optional and does not establish order ownership. The local signup budget is 20 attempts per desk per minute. Run `docker compose run --rm --build verify python -m tests.signup` on disposable data.

## Optional providers

Keep credentials in the local .env only. Set PUBLIC_ORIGIN to the exact browser origin (default http://localhost:8080). Use HTTPS outside local development. After changing settings run `docker compose up -d --force-recreate api web`.

For Google create a web OAuth client in Google Cloud, configure consent and test users and register http://localhost:8080/api/auth/google/callback as the redirect URI. Use your own origin for deployment. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET. Login uses an authorization code, one-use state and Google userinfo. Existing password accounts are never silently linked by email. Sign in using the original provider.

To enable verification and password recovery set SMTP_HOST, SMTP_PORT (implicit TLS, default 465), SMTP_FROM, SMTP_USER and SMTP_PASSWORD. Verification is initiated inside the customer dashboard. Reset is available for email/password customers. Links expire after 15 minutes. Mail is best-effort without retry. Legacy username accounts retain operator resets. No credentials are included. Use a test mailbox before release.
