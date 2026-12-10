# Authentication and authorization

## API contracts

| Endpoint | Behavior |
| --- | --- |
| POST /api/v1/auth/register | Accepts email and password. Creates a customer account and starts a session. |
| POST /api/v1/auth/login | Accepts email and password for password-based accounts. |
| POST /api/v1/auth/firebase | Accepts an id_token obtained after Firebase Phone Authentication. Creates or signs in a customer by verified Firebase UID. |
| POST /api/v1/auth/refresh | Uses the HttpOnly refresh cookie, rotates it once, and returns an access token. |
| POST /api/v1/auth/logout | Revokes the bearer session and clears its refresh cookie. |
| GET /api/v1/auth/me | Returns the caller's account and active shop assignments. |
| GET /api/v1/shops/{shop_id}/access | Checks active shop access for government administrators, shop administrators, and staff. |
| POST /api/v1/admin/shop-accounts | Government administrators can create a shop administrator or staff account for an existing active shop. |

Use the access token as a Bearer token. Access tokens expire after 15 minutes. Keep the access token in memory and use the same-origin refresh cookie to restore a browser session. Refresh tokens expire seven days after login. The database stores a hash of the refresh token. Logout and account deactivation invalidate the session for API access. Use HTTPS and secure cookies outside local development.

Password accounts and Firebase phone accounts are independent identities. A phone token never grants a privileged role. Account linking and email verification have separate ownership requirements and are outside this phase.

## PostgreSQL schema

Alembic introduces users, districts, ration_shops, shop_staff, auth_sessions, and audit_logs. Users have UUIDs and database uniqueness for normalized email, Firebase UID, and verified phone. Membership has a composite user and shop primary key. The application checks current role, account status, shop status, and membership on protected requests. The database tracks revocable sessions and audit events without storing plaintext passwords or refresh secrets.

The local Compose API applies migrations before startup. For deployment, run migrations from a single release job before starting the API replicas.

## Firebase Phone Authentication

Set FIREBASE_PROJECT_ID on the backend and configure Google Application Default Credentials. For Docker, supply credentials through a private read-only mount or the runtime's workload identity. Keep the backend credentials out of React and Git. Enable the Phone sign-in provider, authorize the frontend domain, and configure the SMS regions in Firebase Authentication. Use the Firebase Web SDK phone flow with reCAPTCHA to obtain an ID token and POST it to the exchange endpoint. [Firebase phone sign-in](https://firebase.google.com/docs/auth/web/phone-auth) · [Firebase ID token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens)

The app verifies the token through the Firebase Admin SDK, checks revocation, and accepts a phone-provider identity from the configured project. The endpoint returns 503 when the provider is unconfigured or unavailable.

The React sign-in page offers mobile OTP when VITE_FIREBASE_API_KEY, VITE_FIREBASE_AUTH_DOMAIN, VITE_FIREBASE_PROJECT_ID, and VITE_FIREBASE_APP_ID have been supplied. Set them in the root .env for Compose or frontend/.env.local for a manual Vite run. These are the public web app parameters for the same Firebase project configured in the backend. Restart Vite after changing them. Use a Firebase-authorized app domain for the live browser flow. The browser tests exercise the OTP form at a simulated provider boundary. Live SMS remains a project-specific integration check.

## Development checks

Run the backend suite from backend using the instructions in [README](../README.md). Test cases apply the real migrations on a disposable SQLite database, test customer registration, refresh rotation and simultaneous refresh, logout, cross-origin requests, and the two shop roles' assignment isolation. Run Alembic check against a migrated database to compare the migration schema with the ORM.
