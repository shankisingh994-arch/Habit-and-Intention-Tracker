from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import (Column, Integer, String, Boolean, create_engine, Text, Date, TIMESTAMP, ForeignKey, func, Time,
                        JSON, UniqueConstraint)
from sqlalchemy.orm import sessionmaker, Session, declarative_base
from pydantic import BaseModel, EmailStr, Field
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from datetime import datetime, timedelta, date, time, timezone
from zoneinfo import ZoneInfo
from typing import Optional
from collections import defaultdict
import calendar
import os
from pathlib import Path
import jwt

def _load_env_files():
    """Load .env from backend/ and project root without overriding existing env vars."""
    backend_dir = Path(__file__).resolve().parent
    env_paths = [backend_dir.parent / ".env", backend_dir / ".env"]
    try:
        from dotenv import load_dotenv
        for env_path in env_paths:
            if env_path.is_file():
                load_dotenv(env_path, override=False)
        return
    except ImportError:
        pass

    for env_path in env_paths:
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, value)

_load_env_files()

# --- CONFIGURATION ---
# All settings can be overridden with environment variables.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+pg8000://postgres:Postgres123@db:5432/hit_db"
)
# Secret key used to sign the JWT access tokens. Set your own value outside development.
SECRET_KEY = os.getenv("SECRET_KEY", "UIYN05yNMllQJxy5tVVqQJP3GYYqwyz7GhNbrMdCsptjsKeeoKEeo9A2rL2k_8Sk")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
# Time zone used to decide what "today" is for the user (default: UK time).
APP_TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "Europe/London"))
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()
ph = PasswordHasher()

app = FastAPI(title="HIT - Habit and Intention Tracker API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

def get_today() -> date:
    """Today's date in the application time zone (not UTC)."""
    return datetime.now(APP_TIMEZONE).date()

# --- MODELS ---
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    email = Column(String(100), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)

class Goal(Base):
    __tablename__ = "goals"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    title = Column(String(200), nullable=False)
    description = Column(Text)
    status = Column(String(20), default="active")
    created_at = Column(TIMESTAMP, default=datetime.utcnow)

# Stores both daily and weekly habits (the frequency column says which).
class DailyHabit(Base):
    __tablename__ = "daily_habits"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    goal_id = Column(Integer, ForeignKey("goals.id", ondelete="SET NULL"), nullable=True)
    habit_name = Column(String(150), nullable=False)
    description = Column(Text)
    frequency = Column(String(20), default="daily")
    streak_count = Column(Integer, default=0)
    last_completed_date = Column(Date, nullable=True)
    is_completed_today = Column(Boolean, default=False)   # daily: done today; weekly: done this week
    created_at = Column(TIMESTAMP, default=datetime.utcnow)

class HabitLog(Base):
    __tablename__ = "habit_logs"
    __table_args__ = (UniqueConstraint("habit_id", "completed_date", name="uq_habit_log_per_day"),)
    id = Column(Integer, primary_key=True)
    habit_id = Column(Integer, ForeignKey("daily_habits.id", ondelete="CASCADE"))
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    completed_date = Column(Date, nullable=False)
    is_completed = Column(Boolean, default=True)

class Intention(Base):
    __tablename__ = "intentions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    intention_text = Column(Text, nullable=False)
    intention_type = Column(String(50), default="general")
    planned_date = Column(Date, nullable=True)
    is_done = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP, default=datetime.utcnow)

class ReminderRule(Base):
    __tablename__ = "reminder_rules"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    habit_id = Column(Integer, ForeignKey("daily_habits.id", ondelete="CASCADE"), nullable=True)
    habit_type = Column(String(20), default="daily")
    reminder_time = Column(Time, nullable=False)
    reminder_days = Column(String(50), default="Daily")
    is_active = Column(Boolean, default=True)
    extra_data = Column(JSON, nullable=True)
    created_at = Column(TIMESTAMP, default=datetime.utcnow)

Base.metadata.create_all(bind=engine)

# --- SCHEMAS ---

class SignupRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=1)
class LoginRequest(BaseModel):
    username: str = Field(min_length=1)
    password: str = Field(min_length=1)
class HabitCreate(BaseModel):
    habit_name: str = Field(min_length=1, max_length=150)
    description: Optional[str] = None
    goal_id: Optional[int] = None
    frequency: str = Field(default="daily", pattern="^(daily|weekly)$")
class HabitUpdate(BaseModel):
    habit_name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = None
    goal_id: Optional[int] = None
    frequency: Optional[str] = Field(default=None, pattern="^(daily|weekly)$")
class IntentionCreate(BaseModel):
    intention_text: str = Field(min_length=1)
    intention_type: Optional[str] = "general"
    planned_date: Optional[date] = None
class IntentionUpdate(BaseModel):
    intention_text: Optional[str] = Field(default=None, min_length=1)
    intention_type: Optional[str] = None
    planned_date: Optional[date] = None
    is_done: Optional[bool] = None
class ReminderCreate(BaseModel):
    habit_id: Optional[int] = None
    habit_type: str = "daily"
    reminder_time: time
    reminder_days: str = "Daily"
    is_active: Optional[bool] = True
class ReminderUpdate(BaseModel):
    habit_id: Optional[int] = None
    habit_type: Optional[str] = None
    reminder_time: Optional[time] = None
    reminder_days: Optional[str] = None
    is_active: Optional[bool] = None

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- AUTHENTICATION (signed JWT access tokens) ---
def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=JWT_ALGORITHM)

def credentials_error(detail: str = "Invalid or expired token"):
    return HTTPException(status_code=401, detail=detail, headers={"WWW-Authenticate": "Bearer"})

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub"]})
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise credentials_error()
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise credentials_error()
    return user

# --- HELPERS: completion periods, streaks and progress ---
def period_start(d: date, frequency: str) -> date:
    """First day of the period that contains d: the day itself, or the Monday of the week."""
    return d - timedelta(days=d.weekday()) if frequency == "weekly" else d

def period_length(frequency: str) -> timedelta:
    return timedelta(weeks=1) if frequency == "weekly" else timedelta(days=1)

def refresh_habit(h: DailyHabit, db: Session, today: date):
    """Recalculate streak, last completion date and current-period status from the habit logs."""
    dates = [r[0] for r in db.query(HabitLog.completed_date).filter(HabitLog.habit_id == h.id).all()]
    periods = {period_start(d, h.frequency) for d in dates}
    current = period_start(today, h.frequency)
    step = period_length(h.frequency)
    # The streak is still alive if the current period is not done yet but the previous one was.
    p = current if current in periods else current - step
    streak = 0
    while p in periods:
        streak += 1
        p -= step
    h.streak_count = streak
    h.last_completed_date = max(dates) if dates else None
    h.is_completed_today = current in periods

def refresh_habits(user_id: int, db: Session):
    today = get_today()
    for h in db.query(DailyHabit).filter(DailyHabit.user_id == user_id).all():
        refresh_habit(h, db, today)
    db.commit()

def get_own_habit(habit_id: int, user: User, db: Session) -> DailyHabit:
    habit = db.query(DailyHabit).filter(DailyHabit.id == habit_id, DailyHabit.user_id == user.id).first()
    if not habit:
        raise HTTPException(404, "Habit not found")
    return habit

def check_own_goal(goal_id: Optional[int], user: User, db: Session):
    if goal_id is not None and not db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == user.id).first():
        raise HTTPException(404, "Goal not found")

# --- AUTH ROUTES ---
@app.post("/auth/register", status_code=201)
def register(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter((User.email == payload.email) | (User.username == payload.username)).first()
    if existing:
        raise HTTPException(status_code=400, detail="User already exists")
    hashed = ph.hash(payload.password)
    new_user = User(username=payload.username, email=payload.email, password_hash=hashed)
    db.add(new_user); db.commit(); db.refresh(new_user)
    return {"message": "User registered", "user_id": new_user.id}

@app.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    # One generic message for an unknown username or a wrong password (no username enumeration).
    invalid = HTTPException(status_code=401, detail="Invalid username or password")
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not user.is_active:
        raise invalid
    try:
        ph.verify(user.password_hash, payload.password)
    except VerifyMismatchError:
        raise invalid
    return {"access_token": create_access_token(user), "token_type": "bearer",
            "username": user.username, "user_id": user.id}

@app.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    refresh_habits(user.id, db)
    total = db.query(DailyHabit).filter(DailyHabit.user_id == user.id).count()
    completed = db.query(DailyHabit).filter(DailyHabit.user_id == user.id, DailyHabit.is_completed_today == True).count()
    streak = db.query(func.max(DailyHabit.streak_count)).filter(DailyHabit.user_id == user.id).scalar() or 0
    return {"username": user.username, "today_completed": completed, "today_total": total, "streak": streak, "total_habits": total}

# --- HABITS ---
@app.post("/habits", status_code=201)
def create_habit(payload: HabitCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    check_own_goal(payload.goal_id, user, db)
    h = DailyHabit(user_id=user.id, habit_name=payload.habit_name, description=payload.description, goal_id=payload.goal_id, frequency=payload.frequency)
    db.add(h); db.commit(); db.refresh(h)
    return h

@app.get("/habits")
def list_habits(frequency: Optional[str] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    refresh_habits(user.id, db)
    query = db.query(DailyHabit).filter(DailyHabit.user_id == user.id)
    if frequency: query = query.filter(DailyHabit.frequency == frequency)
    return query.order_by(DailyHabit.created_at.desc()).all()

@app.patch("/habits/{habit_id}")
def update_habit(habit_id: int, payload: HabitUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = get_own_habit(habit_id, user, db)
    if payload.habit_name is not None: habit.habit_name = payload.habit_name
    if payload.description is not None: habit.description = payload.description
    if payload.frequency is not None: habit.frequency = payload.frequency
    if payload.goal_id is not None:
        check_own_goal(payload.goal_id, user, db)
        habit.goal_id = payload.goal_id
    refresh_habit(habit, db, get_today())
    db.commit(); db.refresh(habit)
    return habit

# Mark the habit as done for the current period (today, or this week for weekly habits), or undo it.
@app.patch("/habits/{habit_id}/toggle")
def toggle_habit(habit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = get_own_habit(habit_id, user, db)
    today = get_today()
    start = period_start(today, habit.frequency)
    end = start + period_length(habit.frequency)
    logs = db.query(HabitLog).filter(HabitLog.habit_id == habit.id, HabitLog.completed_date >= start,
                                     HabitLog.completed_date < end)
    if logs.count():
        logs.delete(synchronize_session=False)       # undo: remove this period's completion
    else:
        db.add(HabitLog(habit_id=habit.id, user_id=user.id, completed_date=today, is_completed=True))
    db.flush()
    refresh_habit(habit, db, today)                  # streak is recalculated from the logs
    db.commit(); db.refresh(habit)
    return habit

@app.delete("/habits/{habit_id}")
def delete_habit(habit_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = get_own_habit(habit_id, user, db)
    db.delete(habit); db.commit()
    return {"message": "Deleted"}

@app.get("/calendar")
def get_calendar(month: Optional[int] = None, year: Optional[int] = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = get_today()
    month = month or today.month
    year = year or today.year
    if not 1 <= month <= 12:
        raise HTTPException(422, "month must be between 1 and 12")
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    logs = db.query(HabitLog).filter(HabitLog.user_id == user.id, HabitLog.completed_date >= first, HabitLog.completed_date <= last).all()
    data = defaultdict(list)
    for log in logs: data[str(log.completed_date)].append(log.habit_id)
    return {"logs": data, "month": month, "year": year}

# --- INTENTIONS ---
@app.post("/intentions", status_code=201)
def create_intention(payload: IntentionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = Intention(user_id=user.id, intention_text=payload.intention_text, intention_type=payload.intention_type, planned_date=payload.planned_date or get_today())
    db.add(item); db.commit(); db.refresh(item)
    return item

@app.get("/intentions")
def list_intentions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Intention).filter(Intention.user_id == user.id).order_by(Intention.created_at.desc()).all()

def get_own_intention(intention_id: int, user: User, db: Session) -> Intention:
    item = db.query(Intention).filter(Intention.id == intention_id, Intention.user_id == user.id).first()
    if not item: raise HTTPException(404, "Intention not found")
    return item

@app.patch("/intentions/{intention_id}")
def update_intention(intention_id: int, payload: IntentionUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = get_own_intention(intention_id, user, db)
    if payload.intention_text is not None: item.intention_text = payload.intention_text
    if payload.intention_type is not None: item.intention_type = payload.intention_type
    if payload.planned_date is not None: item.planned_date = payload.planned_date
    if payload.is_done is not None: item.is_done = payload.is_done
    db.commit(); db.refresh(item)
    return item

@app.patch("/intentions/{intention_id}/done")
def done_intention(intention_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = get_own_intention(intention_id, user, db)
    item.is_done = True
    db.commit(); db.refresh(item)
    return item

@app.delete("/intentions/{intention_id}")
def delete_intention(intention_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = get_own_intention(intention_id, user, db)
    db.delete(item); db.commit()
    return {"message": "Deleted"}

# --- REMINDER RULES ---
@app.post("/reminders", status_code=201)
def create_reminder(payload: ReminderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.habit_id is not None:
        get_own_habit(payload.habit_id, user, db)
    r = ReminderRule(user_id=user.id, habit_id=payload.habit_id, habit_type=payload.habit_type, reminder_time=payload.reminder_time, reminder_days=payload.reminder_days, is_active=payload.is_active)
    db.add(r); db.commit(); db.refresh(r)
    return r

@app.get("/reminders")
def list_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(ReminderRule).filter(ReminderRule.user_id == user.id).order_by(ReminderRule.created_at.desc()).all()

def get_own_reminder(reminder_id: int, user: User, db: Session) -> ReminderRule:
    r = db.query(ReminderRule).filter(ReminderRule.id == reminder_id, ReminderRule.user_id == user.id).first()
    if not r: raise HTTPException(404, "Reminder not found")
    return r

@app.patch("/reminders/{reminder_id}")
def update_reminder(reminder_id: int, payload: ReminderUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_own_reminder(reminder_id, user, db)
    if payload.habit_id is not None:
        get_own_habit(payload.habit_id, user, db)      # the new habit must also belong to this user
        r.habit_id = payload.habit_id
    if payload.habit_type is not None: r.habit_type = payload.habit_type
    if payload.reminder_time is not None: r.reminder_time = payload.reminder_time
    if payload.reminder_days is not None: r.reminder_days = payload.reminder_days
    if payload.is_active is not None: r.is_active = payload.is_active
    db.commit(); db.refresh(r)
    return r

@app.delete("/reminders/{reminder_id}")
def delete_reminder(reminder_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    r = get_own_reminder(reminder_id, user, db)
    db.delete(r); db.commit()
    return {"message": "Deleted"}

# Reminders that are due now for habits that are not yet completed in the current period.
@app.get("/reminders/due")
def due_reminders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    refresh_habits(user.id, db)
    now_local = datetime.now(APP_TIMEZONE)
    now = now_local.time()
    weekday = now_local.date().strftime("%a")  # Mon, Tue, ...
    reminders = db.query(ReminderRule).filter(ReminderRule.user_id == user.id, ReminderRule.is_active == True).all()
    due = []
    for r in reminders:
        # The reminder time has passed and today is one of the reminder days.
        if r.reminder_time <= now and (r.reminder_days.lower() == "daily" or weekday.lower() in r.reminder_days.lower()):
            habit = None
            if r.habit_id:
                habit = db.query(DailyHabit).filter(DailyHabit.id == r.habit_id, DailyHabit.user_id == user.id).first()
                # No reminder if the habit is already completed.
                if habit and habit.is_completed_today:
                    continue
            name = habit.habit_name if habit else "Habit"
            due.append({
                "reminder_id": r.id,
                "habit_id": r.habit_id,
                "habit_name": name,
                "reminder_time": str(r.reminder_time),
                "message": f"It's time to complete {name}, otherwise your streak will reset."
            })
    return due

# --- SUMMARY ---
@app.get("/summary/weekly")
def weekly_summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = get_today()
    monday = today - timedelta(days=today.weekday())
    result = []
    for i in range(7):
        day = monday + timedelta(days=i)
        count = db.query(HabitLog).filter(HabitLog.user_id == user.id, HabitLog.completed_date == day).count()
        result.append(count)
    return result

# Completion over the last 7 days (daily habits) or the last 4 weeks (weekly habits).
@app.get("/habits/progress")
def habits_progress(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    refresh_habits(user.id, db)
    today = get_today()
    habits = db.query(DailyHabit).filter(DailyHabit.user_id == user.id).all()
    result = []
    for h in habits:
        weekly = h.frequency == "weekly"
        n_periods = 4 if weekly else 7
        step = period_length(h.frequency)
        current = period_start(today, h.frequency)
        window_start = current - step * (n_periods - 1)
        created_day = min(h.created_at.date(), today) if h.created_at else window_start
        created = period_start(created_day, h.frequency)
        first = max(created, window_start)
        total = max(1, min(n_periods, (current - first) // step + 1))     # periods the habit existed in
        dates = db.query(HabitLog.completed_date).filter(HabitLog.habit_id == h.id, HabitLog.completed_date >= first,
                                                         HabitLog.completed_date < current + step).all()
        completed = len({period_start(d[0], h.frequency) for d in dates})
        percent = round(completed / total * 100)
        result.append({"habit_id": h.id, "habit_name": h.habit_name, "frequency": h.frequency,
                       "unit": "weeks" if weekly else "days", "completed_days": completed, "total_days": total,
                       "percent": percent, "streak": h.streak_count, "is_completed_today": h.is_completed_today})
    return result

@app.get("/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    refresh_habits(user.id, db)
    total = db.query(DailyHabit).filter(DailyHabit.user_id == user.id).count()
    completed_today = db.query(DailyHabit).filter(DailyHabit.user_id == user.id, DailyHabit.is_completed_today == True).count()
    streak = db.query(func.max(DailyHabit.streak_count)).filter(DailyHabit.user_id == user.id).scalar() or 0
    total_intentions = db.query(Intention).filter(Intention.user_id == user.id).count()
    done_intentions = db.query(Intention).filter(Intention.user_id == user.id, Intention.is_done == True).count()
    total_reminders = db.query(ReminderRule).filter(ReminderRule.user_id == user.id, ReminderRule.is_active == True).count()
    today = get_today()
    monday = today - timedelta(days=today.weekday())
    weekly = []
    for i in range(7):
        day = monday + timedelta(days=i)
        c = db.query(HabitLog).filter(HabitLog.user_id == user.id, HabitLog.completed_date == day).count()
        weekly.append({"day": day.strftime("%a"), "date": str(day), "completed": c})
    return {"today_completed": completed_today, "today_total": total, "streak": streak, "total_habits": total, "intentions_total": total_intentions, "intentions_done": done_intentions, "active_reminders": total_reminders, "weekly": weekly, "weekly_counts": [w["completed"] for w in weekly]}
