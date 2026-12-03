# HIT - Habit and Intention Tracker

Web application for tracking daily habits and one-off intentions.
Frontend: React. Backend: Python FastAPI. Database: PostgreSQL.

MSc dissertation project, University of Strathclyde, 2026.
Author: Shanki Singh


## Requirements (Windows)

- Python 3.10 or newer - https://www.python.org/downloads/
  (tick "Add Python to PATH" during installation)
- Node.js 18 or newer - https://nodejs.org/
- PostgreSQL 14 or newer - https://www.postgresql.org/download/windows/
  (set the password of the postgres user to Postgres123 during installation)


## Folder structure

    Habit-and-Intention-Tracker/
        README.md
        docker-compose.yml
        backend/
            main.py
            requirements.txt
            requirements-dev.txt
            tests/
        frontend/
            package.json
            src/


## Step 1 - Create the database

Open pgAdmin (or SQL Shell / psql) and run:

    CREATE DATABASE hit_db;

The tables are created automatically when the backend starts.


## Step 2 - Run the backend

Open Command Prompt in the project folder:

    cd backend
    python -m venv venv
    venv\Scripts\activate
    pip install -r requirements.txt
    set DATABASE_URL=postgresql+pg8000://postgres:Postgres123@localhost:5432/hit_db
    set SECRET_KEY=UIYN05yNMllQJxy5tVVqQJP3GYYqwyz7GhNbrMdCsptjsKeeoKEeo9A2rL2k_8Sk
    uvicorn main:app --reload --port 8000

If you used a different PostgreSQL password, change Postgres123 in the DATABASE_URL line.
SECRET_KEY is used to sign the login tokens. If it is not set, a development key is used.
Login tokens expire after 60 minutes; after that the app returns to the login page.

Backend: http://localhost:8000
API documentation (Swagger): http://localhost:8000/docs

Keep this window open.


## Step 3 - Run the frontend

Open a second Command Prompt in the project folder:

    cd frontend
    npm install
    npm start

The app opens at http://localhost:3000


## Step 4 - Use the app

1. Go to http://localhost:3000 and click "Signup here" to create an account.
2. Log in.
3. Open My Habits, add a habit and click "Mark as Done".
4. Check Dashboard, Calendar, Intentions, Reminder Rules and Progress / Summary.


## Running the automated tests

The tests use a temporary SQLite database, so PostgreSQL does not need to be running.
In the backend folder, with the virtual environment active:

    pip install -r requirements-dev.txt
    python -m pytest

Expected result: 39 passed.

The tests cover registration, login, signed and expired tokens, habit create / update /
delete, mark as done and undo, daily and weekly streaks, progress, intentions, reminders,
and access control between two users.

To run the same tests against PostgreSQL, create an empty database (for example hit_test)
and run:

    set TEST_DATABASE_URL=postgresql+pg8000://postgres:postgres123@localhost:5432/hit_test
    python -m pytest


## Running with Docker (optional) This section is not completely implemented


## Testing the API in Swagger

Open http://localhost:8000/docs

1. POST /auth/register with:
   {"username": "testuser", "email": "testuser@example.com", "password": "Test@123"}
   Expected: 201. Sending it again gives 400 "User already exists".
2. POST /auth/login with the same username and password.
   Expected: 200 and an access_token.
3. Click Authorize and paste the access_token.
4. Try POST /habits, GET /habits, PATCH /habits/{habit_id}/toggle and GET /dashboard.
5. Without a token, GET /dashboard gives 401 "Not authenticated".

Other cases that should be rejected:
- email without @ -> 422
- blank password -> 422
- wrong password -> 401 "Invalid username or password"
- unknown username -> 401 "Invalid username or password" (same message)
- a made-up or expired token -> 401


## Main API endpoints

    POST   /auth/register
    POST   /auth/login

    GET    /habits
    POST   /habits
    PATCH  /habits/{habit_id}
    PATCH  /habits/{habit_id}/toggle
    DELETE /habits/{habit_id}
    GET    /habits/progress

    GET    /intentions
    POST   /intentions
    PATCH  /intentions/{intention_id}
    PATCH  /intentions/{intention_id}/done
    DELETE /intentions/{intention_id}

    GET    /reminders
    POST   /reminders
    PATCH  /reminders/{reminder_id}
    DELETE /reminders/{reminder_id}
    GET    /reminders/due

    GET    /dashboard
    GET    /calendar?month=11&year=2026
    GET    /summary
    GET    /summary/weekly

All endpoints except register and login need the header:
Authorization: Bearer <access_token>


## Common problems

- "could not connect" or "getaddrinfo failed" for host db:
  DATABASE_URL is not set. Run the "set DATABASE_URL=..." line again in the same
  Command Prompt window, then start uvicorn again.
- "password authentication failed":
  the password in DATABASE_URL is not your PostgreSQL password.
- "database hit_db does not exist":
  run CREATE DATABASE hit_db; (Step 1).
- Error about a missing column or table after updating the code:
  the database was created by an older version. Drop and recreate hit_db
  (DROP DATABASE hit_db; CREATE DATABASE hit_db;) and start the backend again.
- Login fails in the app:
  make sure the backend window is still running on port 8000.
- Port 3000 or 8000 already in use:
  close old Command Prompt windows that are still running the app.


## Known limitations

- The streak resets after one missed day (or one missed week for weekly habits).
- "Today" is based on one time zone for all users (APP_TIMEZONE, default Europe/London).
- Reminders are shown inside the app only (no e-mail or phone notifications).
- The goals table exists in the database, but there are no goal pages or goal endpoints yet.
- No database migrations (tables are created with create_all).
- Default development values for DATABASE_URL and SECRET_KEY are in the code; set your own
  values with environment variables in any real deployment.


## Repository

https://github.com/shankisingh994-arch/Habit-and-Intention-Tracker
