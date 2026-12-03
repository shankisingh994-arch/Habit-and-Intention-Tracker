"""Cross-user access: user B must not be able to read or change user A's data."""


def test_user_b_cannot_see_or_change_user_a_habit(client, shanki, rajan):
    hid = client.post("/habits", json={"habit_name": "shanki's habit"}, headers=shanki).json()["id"]

    assert client.get("/habits", headers=rajan).json() == []
    assert client.patch(f"/habits/{hid}", json={"habit_name": "hacked"}, headers=rajan).status_code == 404
    assert client.patch(f"/habits/{hid}/toggle", headers=rajan).status_code == 404
    assert client.delete(f"/habits/{hid}", headers=rajan).status_code == 404

    h = client.get("/habits", headers=shanki).json()[0]          # unchanged for shanki
    assert h["habit_name"] == "shanki's habit" and h["is_completed_today"] is False


def test_user_b_cannot_see_or_change_user_a_intention(client, shanki, rajan):
    iid = client.post("/intentions", json={"intention_text": "shanki's intention"}, headers=shanki).json()["id"]
    assert client.get("/intentions", headers=rajan).json() == []
    assert client.patch(f"/intentions/{iid}", json={"intention_text": "hacked"}, headers=rajan).status_code == 404
    assert client.patch(f"/intentions/{iid}/done", headers=rajan).status_code == 404
    assert client.delete(f"/intentions/{iid}", headers=rajan).status_code == 404


def test_user_b_cannot_attach_or_change_reminders_for_user_a(client, shanki, rajan):
    a_habit = client.post("/habits", json={"habit_name": "shanki's habit"}, headers=shanki).json()["id"]
    b_habit = client.post("/habits", json={"habit_name": "rajan's habit"}, headers=rajan).json()["id"]
    a_rem = client.post("/reminders", json={"habit_id": a_habit, "reminder_time": "08:00"}, headers=shanki).json()["id"]
    b_rem = client.post("/reminders", json={"habit_id": b_habit, "reminder_time": "08:00"}, headers=rajan).json()["id"]

    # rajan cannot create a reminder on shanki's habit, or move his reminder onto it.
    assert client.post("/reminders", json={"habit_id": a_habit, "reminder_time": "09:00"}, headers=rajan).status_code == 404
    assert client.patch(f"/reminders/{b_rem}", json={"habit_id": a_habit}, headers=rajan).status_code == 404
    # rajan cannot see, change or delete shanki's reminder.
    assert [r["id"] for r in client.get("/reminders", headers=rajan).json()] == [b_rem]
    assert client.patch(f"/reminders/{a_rem}", json={"reminder_time": "10:00"}, headers=rajan).status_code == 404
    assert client.delete(f"/reminders/{a_rem}", headers=rajan).status_code == 404


def test_dashboard_and_calendar_only_count_own_data(client, shanki, rajan):
    hid = client.post("/habits", json={"habit_name": "shanki's habit"}, headers=shanki).json()["id"]
    client.patch(f"/habits/{hid}/toggle", headers=shanki)
    d = client.get("/dashboard", headers=rajan).json()
    assert (d["today_completed"], d["total_habits"]) == (0, 0)
    assert client.get("/calendar", headers=rajan).json()["logs"] == {}
