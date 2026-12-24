from fastapi.testclient import TestClient
from app import app
from concurrent.futures import ThreadPoolExecutor


def test_frozen_quiz_grading_and_export(teacher, task, monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", "https://class.example.org")
    work = teacher.post("/api/work", json=task).json()
    pub = {"work_id": work["id"], "revision": 1}
    room = teacher.post("/api/rooms", json=pub).json()
    t = "/t/" + room["id"]
    r = "/api/rooms/" + room["id"]
    assert room["url"] == "https://class.example.org" + t
    assert teacher.get(r + "/image").content.startswith(b"\x89PNG")
    assert teacher.delete(r).status_code == 409
    answers = [i["answer"] for i in work["result"]["items"]]
    work["result"]["items"][0]["answer"] = (answers[0] + 1) % 4
    assert teacher.put(
        "/api/work/" + work["id"], json={"revision": 1, "result": work["result"]}
    ).is_success
    assert teacher.post("/api/rooms", json=pub).status_code == 409
    body = {"alias": "-A05", "answers": answers}
    with TestClient(app) as guest:
        assert guest.get(t).is_success and guest.get("/api/rooms").status_code == 401
        assert guest.get(r + "/csv").status_code == 401
        test = guest.get("/api" + t).json()
        assert all(set(i) == {"heading", "points"} for i in test["items"])
        assert guest.post("/api" + t, json={**body, "answers": [4, 0]}).status_code == 422

        def submit(_):
            return guest.post("/api" + t, json=body)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, range(2)))
        assert sorted(res.status_code for res in results) == [200, 409]
        assert next(res.json()["percent"] for res in results if res.is_success) == 100
        assert guest.post("/api" + t, json={**body, "alias": "-a05"}).status_code == 409
        assert (
            guest.post(
                "/api" + t, json={"alias": "B27", "answers": [(x + 1) % 4 for x in answers]}
            ).json()["score"]
            == 0
        )
        assert teacher.get("/api/rooms").json()[0]["errors"] == [1] * len(answers)
        assert "'-A05" in teacher.get(r + "/csv").content.decode("utf-8-sig")
        assert teacher.post(r + "/close").is_success
        assert guest.get(t).status_code == 410
        assert guest.post("/api" + t, json=body).status_code == 410
        assert teacher.delete(r).is_success
        assert guest.get(t).status_code == 404
