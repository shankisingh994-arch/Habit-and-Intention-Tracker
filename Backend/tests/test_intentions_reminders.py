"""Intentions and reminder rules."""
import main


def test_intention_create_list_update_done_delete(client, shanki):
    r = client.post("/intentions", json={"intention_text": "Book a doctor's appointment", "intention_type": "health"}, headers=shanki)
    assert r.status_code == 201
    iid = r.json()["id"]
    assert len(client.get("/intentions", headers=shanki).json()) == 1
    r = client.patch(f"/intentions/{iid}", json={"intention_text": "Book a dentist appointment"}, headers=shanki)
    assert r.json()["intention_text"] == "Book a dentist appointment"
    assert client.patch(f"/intentions/{iid}/done", headers=shanki).json()["is_done"] is True
    assert client.delete(f"/intentions/{iid}", headers=shanki).status_code == 200
    assert client.get("/intentions", headers=shanki).json() == []


def test_blank_intention_is_rejected(client, shanki):
    assert client.post("/intentions", json={"intention_text": ""}, headers=shanki).status_code == 422


def test_reminder_create_update_delete(client, shanki):
    hid = client.post("/habits", json={"habit_name": "Running"}, headers=shanki).json()["id"]
    r = client.post("/reminders", json={"habit_id": hid, "reminder_time": "08:00", "reminder_days": "Daily"}, headers=shanki)
    assert r.status_code == 201
    rid = r.json()["id"]
    r = client.patch(f"/reminders/{rid}", json={"reminder_time": "09:30"}, headers=shanki)
    assert r.status_code == 200 and r.json()["reminder_time"] == "09:30:00"
    assert client.delete(f"/reminders/{rid}", headers=shanki).status_code == 200


def test_reminder_for_unknown_habit(client, shanki):
    r = client.post("/reminders", json={"habit_id": 999, "reminder_time": "08:00"}, headers=shanki)
    assert r.status_code == 404


def test_due_reminder_until_habit_is_completed(client, shanki):
    hid = client.post("/habits", json={"habit_name": "Running"}, headers=shanki).json()["id"]
    client.post("/reminders", json={"habit_id": hid, "reminder_time": "00:00", "reminder_days": "Daily"}, headers=shanki)
    due = client.get("/reminders/due", headers=shanki).json()
    assert len(due) == 1 and due[0]["habit_name"] == "Running"
    assert "Running" in due[0]["message"]
    client.patch(f"/habits/{hid}/toggle", headers=shanki)
    assert client.get("/reminders/due", headers=shanki).json() == []


def test_deleting_a_habit_deletes_its_reminders(client, shanki):
    hid = client.post("/habits", json={"habit_name": "Running"}, headers=shanki).json()["id"]
    client.post("/reminders", json={"habit_id": hid, "reminder_time": "08:00"}, headers=shanki)
    client.delete(f"/habits/{hid}", headers=shanki)
    assert client.get("/reminders", headers=shanki).json() == []
