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

The API accepts short-lived signed sessions. The browser keeps the token in memory, so a refresh requires another login. Sign out revokes that session in Redis. Missing Redis prevents access. A reset or disable changes the PostgreSQL version checked on subsequent requests. Active sessions expire after 15 minutes. The login budget is six attempts per username per minute. A single simultaneous scrypt check per API process bounds memory but can return 429 during bursts. Static tokens are for isolated fixture tests only. Never serve the verify container as a web server or enable TEST_FIXTURE_AUTH on the API.

Use a disposable database for verification. The access suite creates accounts and a ticket. The load probe uses a transient agent account. Neither needs real customer data.

```sh
docker compose run --rm verify python -m tests.access
docker compose run --rm verify python -m tests.load
```

Keep this deployment local. TLS, MFA, delegated identity administration, access reviews, monitoring credentials and a password recovery process remain deployment work. An interrupted logout clears the browser state but may leave the server session valid until expiry. Agents see desk-wide claims and trace metadata. Review data minimization before onboarding real staff.

Compose enables SQLAlchemy connection reuse only for the API. Budget up to eight connections per ASGI process plus separate worker and maintenance connections. The API waits up to five seconds for an available connection. Keep API_POOL unset in workers because they create new event loops per task.

### Customer signup (005j)

Select Create account at the sign-in screen. Use a lowercase username starting with a letter, 3–48 characters, and an 8–128 character password. Staff provisioning remains operator-only. The database creates a separate customer with risk score 30 to require manual review pending verification. No order is assigned automatically. A trusted merchant must independently verify ownership and associate orders with the generated buyer ID through its own provisioning process. There is no public order linking or email verification yet. The local signup budget is 20 attempts per desk per minute. Run `docker compose run --rm --build verify python -m tests.signup` on disposable data.
