"""Habit create / read / update / delete, completion, streaks and progress."""
from datetime import timedelta

import main


def new_habit(client, headers, name="Running", frequency="daily"):
    r = client.post("/habits", json={"habit_name": name, "description": "test", "frequency": frequency}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def habit(client, headers, habit_id):
    return next(h for h in client.get("/habits", headers=headers).json() if h["id"] == habit_id)


def test_create_and_list_habits(client, shanki):
    new_habit(client, shanki, "Running")
    new_habit(client, shanki, "Reading", "weekly")
    names = [h["habit_name"] for h in client.get("/habits", headers=shanki).json()]
    assert sorted(names) == ["Reading", "Running"]


def test_filter_by_frequency(client, shanki):
    new_habit(client, shanki, "Running", "daily")
    new_habit(client, shanki, "Reading", "weekly")
    weekly = client.get("/habits?frequency=weekly", headers=shanki).json()
    assert [h["habit_name"] for h in weekly] == ["Reading"]


def test_invalid_frequency_is_rejected(client, shanki):
    r = client.post("/habits", json={"habit_name": "Running", "frequency": "monthly"}, headers=shanki)
    assert r.status_code == 422


def test_blank_habit_name_is_rejected(client, shanki):
    r = client.post("/habits", json={"habit_name": ""}, headers=shanki)
    assert r.status_code == 422


def test_partial_update_with_patch(client, shanki):
    hid = new_habit(client, shanki, "Running")
    r = client.patch(f"/habits/{hid}", json={"habit_name": "Morning run"}, headers=shanki)
    assert r.status_code == 200
    h = r.json()
    assert h["habit_name"] == "Morning run" and h["description"] == "test" and h["frequency"] == "daily"


def test_put_is_no_longer_used_for_updates(client, shanki):
    hid = new_habit(client, shanki)
    assert client.put(f"/habits/{hid}", json={"habit_name": "x"}, headers=shanki).status_code == 405


def test_delete_habit_also_deletes_its_logs(client, shanki):
    hid = new_habit(client, shanki)
    client.patch(f"/habits/{hid}/toggle", headers=shanki)
    r = client.delete(f"/habits/{hid}", headers=shanki)
    assert r.status_code == 200
    assert client.get("/habits", headers=shanki).json() == []
    db = main.SessionLocal()
    remaining = db.query(main.HabitLog).filter_by(habit_id=hid).count()
    db.close()
    assert remaining == 0          # ON DELETE CASCADE removed the completion log


def test_delete_unknown_habit(client, shanki):
    assert client.delete("/habits/999", headers=shanki).status_code == 404


def test_toggle_marks_done_and_undo(client, shanki):
    hid = new_habit(client, shanki)
    done = client.patch(f"/habits/{hid}/toggle", headers=shanki).json()
    assert done["is_completed_today"] is True and done["streak_count"] == 1
    undone = client.patch(f"/habits/{hid}/toggle", headers=shanki).json()
    assert undone["is_completed_today"] is False and undone["streak_count"] == 0
    assert undone["last_completed_date"] is None


def test_undo_then_redo_keeps_the_correct_streak(client, shanki, clock):
    hid = new_habit(client, shanki)
    client.patch(f"/habits/{hid}/toggle", headers=shanki)            # day 1
    clock.today += timedelta(days=1)
    client.patch(f"/habits/{hid}/toggle", headers=shanki)            # day 2 -> streak 2
    client.patch(f"/habits/{hid}/toggle", headers=shanki)            # undo day 2 -> streak 1
    redo = client.patch(f"/habits/{hid}/toggle", headers=shanki).json()  # redo day 2
    assert redo["streak_count"] == 2


def test_only_one_log_per_habit_per_day(client, shanki):
    hid = new_habit(client, shanki)
    for _ in range(3):
        client.patch(f"/habits/{hid}/toggle", headers=shanki)        # done, undo, done
    db = main.SessionLocal()
    count = db.query(main.HabitLog).filter_by(habit_id=hid).count()
    db.close()
    assert count == 1


def test_daily_streak_rollover(client, shanki, clock):
    hid = new_habit(client, shanki)
    for _ in range(3):                                              # three days in a row
        client.patch(f"/habits/{hid}/toggle", headers=shanki)
        clock.today += timedelta(days=1)
    h = habit(client, shanki, hid)                                   # day 4, not done yet
    assert h["streak_count"] == 3 and h["is_completed_today"] is False
    clock.today += timedelta(days=1)                                # day 5: day 4 was missed
    assert habit(client, shanki, hid)["streak_count"] == 0


def test_weekly_streak_counts_weeks(client, shanki, clock):
    hid = new_habit(client, shanki, "Long run", "weekly")
    client.patch(f"/habits/{hid}/toggle", headers=shanki)            # week 1 (Monday)
    clock.today += timedelta(days=9)                                # week 2 (Wednesday)
    assert habit(client, shanki, hid)["streak_count"] == 1           # not reset after missed days
    done = client.patch(f"/habits/{hid}/toggle", headers=shanki).json()
    assert done["streak_count"] == 2 and done["is_completed_today"] is True
    clock.today += timedelta(days=3)                                # still week 2
    assert habit(client, shanki, hid)["is_completed_today"] is True
    clock.today += timedelta(days=14)                               # a whole week missed
    assert habit(client, shanki, hid)["streak_count"] == 0


def test_daily_progress_percentage(client, shanki, clock):
    hid = new_habit(client, shanki)
    client.patch(f"/habits/{hid}/toggle", headers=shanki)            # done on day 1
    clock.today += timedelta(days=1)                                # day 2, not done
    p = next(x for x in client.get("/habits/progress", headers=shanki).json() if x["habit_id"] == hid)
    assert (p["completed_days"], p["total_days"], p["percent"], p["unit"]) == (1, 2, 50, "days")


def test_weekly_progress_percentage(client, shanki):
    hid = new_habit(client, shanki, "Long run", "weekly")
    client.patch(f"/habits/{hid}/toggle", headers=shanki)
    p = next(x for x in client.get("/habits/progress", headers=shanki).json() if x["habit_id"] == hid)
    assert (p["completed_days"], p["total_days"], p["percent"], p["unit"]) == (1, 1, 100, "weeks")


def test_dashboard_calendar_and_weekly_summary(client, shanki, clock):
    h1 = new_habit(client, shanki, "Running")
    new_habit(client, shanki, "Reading")
    client.patch(f"/habits/{h1}/toggle", headers=shanki)
    d = client.get("/dashboard", headers=shanki).json()
    assert (d["today_completed"], d["today_total"], d["streak"], d["total_habits"]) == (1, 2, 1, 2)
    day = clock.today
    cal = client.get(f"/calendar?month={day.month}&year={day.year}", headers=shanki).json()
    assert cal["logs"] == {str(day): [h1]}
    week = client.get("/summary/weekly", headers=shanki).json()
    assert week == [1, 0, 0, 0, 0, 0, 0]
