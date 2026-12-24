"""Publish an immutable copy. Public responses do not include answer keys."""

import csv
import io
import os
import time
import unicodedata
from urllib.parse import urlsplit
from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ConfigDict
import qrcode
from store import ROOT, get, put, LOCK, records, delete


class Attempt(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    alias: str = Field(min_length=2, max_length=42)
    answers: list[int] = Field(min_length=2, max_length=12)


class Room(BaseModel):
    work_id: str
    revision: int


def safe_column(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def public(room):
    if not room["open"]:
        raise HTTPException(410, "Преподаватель завершил тест.")
    return {
        "title": room["title"],
        "minutes": room["minutes"],
        "items": [{"heading": q["heading"], "points": q["points"]} for q in room["items"]],
    }


def base_url(request):
    address = os.getenv("PUBLIC_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/")
    parsed = urlsplit(address)
    if (
        parsed.scheme not in ("https", "http")
        or not parsed.hostname
        or parsed.username
        or parsed.query
        or parsed.fragment
        or parsed.path
    ):
        raise ValueError("Укажите в PUBLIC_URL полный адрес сервера без пути.")
    return address


def info(room, request):
    return {
        **{k: room[k] for k in ("id", "title", "open", "revision", "attempts", "created")},
        "url": base_url(request) + "/t/" + room["id"],
        "count": len(room["items"]),
        "errors": [
            sum(a["answers"][i] != q["answer"] for a in room["attempts"])
            for i, q in enumerate(room["items"])
        ],
    }


def register(app, private, attachment):
    @app.post("/api/rooms", dependencies=private)
    def publish(body: Room, request: Request):
        base_url(request)
        with LOCK:
            work = get("work", body.work_id)
            if work["revision"] != body.revision:
                raise HTTPException(409, "Сначала откройте последнюю версию теста.")
            room = put(
                "rooms",
                dict(
                    title=work["title"],
                    minutes=work["options"]["minutes"],
                    revision=work["revision"],
                    items=work["result"]["items"],
                    open=True,
                    attempts=[],
                ),
            )
            return info(room, request)

    @app.get("/api/rooms", dependencies=private)
    def rooms(request: Request):
        return [info(q, request) for q in records("rooms")]

    @app.post("/api/rooms/{uid}/close", dependencies=private)
    def close(uid: str, request: Request):
        with LOCK:
            room = get("rooms", uid)
            room["open"] = False
            return info(put("rooms", room), request)

    @app.delete("/api/rooms/{uid}", dependencies=private)
    def remove(uid: str):
        with LOCK:
            if get("rooms", uid)["open"]:
                raise HTTPException(409, "Сначала завершите тест.")
            delete("rooms", uid)
        return {"ok": True}

    @app.get("/api/rooms/{uid}/image", dependencies=private)
    def qr(uid: str, request: Request):
        get("rooms", uid)
        image = qrcode.make(base_url(request) + "/t/" + uid, box_size=6, border=4)
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png")

    @app.get("/api/rooms/{uid}/csv", dependencies=private)
    def results(uid: str):
        room = get("rooms", uid)
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, delimiter=";")
        writer.writerow(
            ["Код студента", "Баллы", "Всего", "Процент"]
            + [f"Задание {i + 1}" for i in range(len(room["items"]))]
        )
        for a in room["attempts"]:
            writer.writerow(
                [safe_column(a["alias"]), a["score"], len(a["answers"]), a["percent"]]
                + ["АБВГ"[v] for v in a["answers"]]
            )
        return attachment("results.csv", buf.getvalue().encode("utf-8-sig"))

    @app.get("/t/{uid}")
    def take(uid: str):
        public(get("rooms", uid))
        return FileResponse(ROOT / "web/student.html")

    @app.get("/api/t/{uid}")
    def start(uid: str):
        return public(get("rooms", uid))

    @app.post("/api/t/{uid}")
    def submit(uid: str, body: Attempt):
        alias = unicodedata.normalize("NFKC", body.alias).strip()
        if not 2 <= len(alias) <= 42 or not all(c.isalnum() or c in "-_ " for c in alias):
            raise ValueError(
                "Введите код из 2–42 букв или цифр. Можно использовать дефис и пробел."
            )
        with LOCK:
            room = get("rooms", uid)
            public(room)
            if any(a["alias"].casefold() == alias.casefold() for a in room["attempts"]):
                raise HTTPException(409, "Этот код уже сдал работу. Обратитесь к преподавателю.")
            if len(room["attempts"]) >= 300:
                raise HTTPException(409, "Достигнут лимит в 300 попыток.")
            if len(body.answers) != len(room["items"]) or any(
                n not in range(4) for n in body.answers
            ):
                raise ValueError("Нужен один ответ на каждый вопрос.")
            score = sum(q["answer"] == v for q, v in zip(room["items"], body.answers))
            pct = round(100 * score / len(body.answers))
            room["attempts"].append(
                dict(
                    alias=alias, answers=body.answers, score=score, percent=pct, at=int(time.time())
                )
            )
            put("rooms", room)
        return {"score": score, "total": len(body.answers), "percent": pct}
