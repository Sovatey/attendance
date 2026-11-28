# Smart QR Face Attendance System

Privacy-conscious attendance starter for small Cambodian companies. The repository contains a React + Vite/TypeScript employee experience and FastAPI/SQLAlchemy backend, QR session flow, administration APIs, attendance rules, Telegram adapter, report export, and deployment guidance.

## Architecture

The employee's printed QR opens `/attendance`; scanning creates a short-lived server-side session with a signed, random prompt. The browser requests the front camera, displays the prompt, and automatically submits a short sequence of frames. The local provider performs face matching and MiniFASNet presentation-attack checks on those frames; the local MiniFASNet integration does not verify that the user actually followed the blink/turn prompt. The backend issues a two-minute signed verification receipt bound to employee, action, and QR session only after the configured provider accepts the frames. Only then can the server record the event using its own UTC clock. The printed QR itself contains no employee information and does not prove physical presence.

The default local provider uses OpenCV YuNet/SFace for identity matching and MiniFASNet for a basic local presentation-attack signal; embeddings are encrypted before storage. It fails closed on missing model files or inference errors. This prototype PAD model is not a guarantee against all spoofing attacks. The default `.env.example` selects `FACE_PROVIDER=local`; set `disabled` if you do not want local matching enabled.

## Requirements and install

- Python 3.11+
- Node.js 20+
- A modern browser with camera access (HTTPS required outside localhost)

Backend (PowerShell):

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Generate BIOMETRIC_ENCRYPTION_KEY with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
alembic upgrade head
uvicorn app.main:app --reload
```

Set `BOOTSTRAP_ADMIN_USERNAME` and a unique `BOOTSTRAP_ADMIN_PASSWORD` in `.env` before first backend start. The initial administrator is created once. Change `JWT_SECRET` to a cryptographically random secret and keep `.env` out of source control.

Frontend:

```powershell
cd frontend
Copy-Item .env.example .env
npm.cmd install
npm.cmd run dev
```

Open `http://localhost:5173/attendance`; the owner login is at `/admin/login`. API docs are at `http://localhost:8000/docs` in development.

### Open from a phone

The Vite dev server proxies `/api` to FastAPI on port 8000, keeping browser API calls on the same origin. Open the Vite address from another device on the same Wi-Fi to test non-camera UI. Mobile camera access generally requires HTTPS; plain `http://10.x.x.x` may load the page but the browser blocks camera access. For camera testing, expose the Vite dev server through a temporary HTTPS tunnel and open that HTTPS URL on the phone. The Vite configuration allows `*.trycloudflare.com` tunnel hostnames. Do not use a development tunnel for real employee biometric data. Production must serve the frontend and proxy `/api` over HTTPS.

### Install as a PWA

The production build includes a web app manifest and service worker. From `frontend`, run `npm run build`, then `npm run preview -- --host 0.0.0.0 --port 4173`. Keep the FastAPI backend running on port 8000; the preview server proxies `/api` to it. For phone testing, expose port 4173 with `cloudflared tunnel --url http://localhost:4173`. Open the HTTPS tunnel in Safari or Chrome (not Telegram's in-app browser) and use the browser's **Add to Home Screen** or **Install app** option. The offline cache contains only the app shell and static assets; check-in and check-out still require a reachable backend. The development server does not register the service worker.

## Environment

See `backend/.env.example` and `frontend/.env.example`. Database URLs support SQLite for local use and PostgreSQL via SQLAlchemy driver in production. Timestamps are stored as UTC and dashboard day boundaries use `COMPANY_TIMEZONE` (default `Asia/Phnom_Penh`). CORS origins must be explicitly set for deployment. Configure geofence coordinates/radius together; GPS remains a risk signal and can be spoofed.

## Database and routine operation

`alembic upgrade head` applies schema migrations. Back up SQLite by stopping the backend and copying `attendance.db`; for PostgreSQL use `pg_dump` and verify restores on a separate instance. Keep encrypted face template backups separately protected, and retain the encryption key in an access-controlled secret manager. Deleting a face template is available via the employee API; maintain the employee's documented consent and deletion request records according to company policy.

## Owner workflow

1. Sign in at `/admin/login` with the bootstrap owner.
2. Create work schedules with `POST /api/schedules` and employees with `POST /api/employees` (or API docs).
3. Obtain informed consent and register the employee face through `POST /api/employees/{id}/register-face`; the configured provider must return a live registration template.
4. Download `/api/qr/image` or `/api/qr/poster` while authenticated. Change the public attendance URL in `app/main.py` before deployment to your HTTPS URL.
5. View dashboard, attendance and exports in the owner UI/API.

QR scans are rate-limited and expire in five minutes by default. Each check-in/check-out pair is stored as its own attendance session. An employee cannot check in again while a session is open; after checking out, they may start another session the same day. Attendance uses server timestamps, rejects checkout without an open check-in, calculates lateness on the first check-in of the day with the configured schedule/grace period, and logs admin employee changes and corrections.

## Integrations

### Face provider

Set `FACE_PROVIDER=http`, `FACE_PROVIDER_URL`, and `FACE_PROVIDER_API_KEY`. Provider API contract: `POST /register` accepts `{image}` and returns `{success, live, template (base64), model_version}`; `POST /verify` accepts `{frames:[...], challenge, templates:[{employee_id,template}]}` and returns `{verified, live, employee_id, model_version}`. The provider must validate the changing frame sequence against the requested `blink`, `turn_left`, or `turn_right` challenge and perform presentation-attack detection; merely comparing a face image or trusting that the browser sent multiple frames is insufficient. Use a provider with documented liveness performance, suitable licensing, encryption in transit, regional/data-processing terms, and deletion controls. Never set mock success behavior in production.

### Local face matching and liveness (prototype)

The local provider combines OpenCV YuNet face detection, SFace identity embeddings, and Minivision's MiniFASNet presentation-attack detector. The two upstream pretrained checkpoints are included in `backend/models/`; the model architecture and Apache 2.0 license are included under `backend/app/services/_vendor/`. Install the backend requirements, including CPU PyTorch. For a CPU-only PyTorch installation on Linux, install PyTorch from its CPU wheel index before the remaining requirements: `python -m pip install torch --index-url https://download.pytorch.org/whl/cpu`.

YuNet and SFace ONNX files are still required. Download them from the [OpenCV Zoo YuNet model page](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) and [OpenCV Zoo SFace model page](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface). Save them as `backend/models/face_detection_yunet_2023mar.onnx` and `backend/models/face_recognition_sface_2021dec.onnx`, matching `FACE_DETECTOR_MODEL_PATH` and `FACE_RECOGNITION_MODEL_PATH`. Verify SHA-256 values: YuNet `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`; SFace `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79`. The YuNet model directory identifies MIT licensing and SFace identifies Apache 2.0; review those files and model provenance for your intended use.

Local enrollment encrypts a normalized SFace embedding in `face_templates.encrypted_template`; it does not store the original enrollment image. Check-in/out first matches the face against active templates, then runs both MiniFASNet checkpoints over each submitted live camera frame and requires the configured confidence threshold on most frames. Configure `FACE_LIVENESS_MODEL_V2_PATH`, `FACE_LIVENESS_MODEL_V1SE_PATH`, and `FACE_LIVENESS_THRESHOLD` in `backend/.env` as needed. Missing checkpoints, PyTorch, invalid frames, or inference errors fail closed. The model is an anti-spoofing signal, not proof that every print, screen replay, mask, or generated attack will be blocked. Its upstream project warns results vary with camera and scene; evaluate it with the actual phones, lighting, and attacks relevant to your workplace before relying on attendance decisions. The randomized blink/turn prompt is not independently measured by this model.

### Telegram

Create a bot with BotFather, obtain the token, and configure `TELEGRAM_BOT_TOKEN` plus comma-separated authorized `TELEGRAM_OWNER_CHAT_IDS`. The adapter retries transient sends and attendance commits do not depend on Telegram availability. Test connection is `POST /api/settings/telegram-test`. Never place bot credentials in frontend variables.

## API overview

Admin routes require `Authorization: Bearer <access_token>`: auth login/refresh/logout/me; employee CRUD and face registration/deletion; schedule CRUD; attendance search/detail/correction; dashboard; daily/weekly/monthly and CSV/XLSX/PDF exports; settings; QR image/poster. Public attendance routes are `POST /api/attendance/scan`, `/verify-face`, `/check-in`, `/check-out`, with rate limits and strict Pydantic input validation. Dates and times returned are ISO timestamps. Error responses use FastAPI's `detail` shape.

## Deploy on Ubuntu

Use a non-root service account, Python virtualenv, PostgreSQL, and a production ASGI worker behind Nginx/Caddy. Terminate TLS and redirect HTTP to HTTPS because camera access requires a secure origin. Set production secrets in systemd/secret manager, restrict database and biometric-key access, set exact CORS origins, configure firewall rules, rotate secrets, and enable database and key backups. Set the printed QR's target to the deployed `/attendance` URL. Add monitoring for API health, DB backups, failed provider calls, and Telegram failures. Apply migrations before restarting the service.

## Tests

Backend: `cd backend; pytest`. Frontend: `cd frontend; npm.cmd test` (after dependency installation). These include security primitive tests and are intended to be extended with an isolated test database and a test-only provider. Never use a development provider in a production deployment.

## Current scope and limitations

The employee check-in/out flow, bilingual screen, admin login/dashboard, employee create/search/deactivate screen, attendance view, REST management APIs, holiday APIs, QR poster, and report exports are present. Employee editing, schedule/holiday editing screens, attendance trend charts, absent cutoff processing, and persisted company settings UI are not yet implemented. Those records/settings can currently be managed through the API or environment configuration. Multiple/overnight shifts and automatic absence cutoff are not enabled. Local MiniFASNet is a prototype PAD component and requires in-context evaluation before operational use; consult the included license and upstream model notes.
