import re
import random
from typing import Annotated
from pydantic import BaseModel, Field, StringConstraints
from typeset import document, save, appendix
from identity import NAME, KIND, PORT

__all__ = ["NAME", "KIND", "PORT"]
MIN, MAX, DEFAULT, TIME = 2, 12, 5, 15
AUTHOR = "Составитель теста"
PRODUCT = "Тест с одним правильным ответом. Количество — число заданий."
REQUIRE_SOURCE = False
FILES = {"questions.docx": "Вопросы", "key.docx": "Ключ и разбор"}
CHECK = "Проверены уникальность вопросов, четыре варианта, номер ключа и ссылки."
SCHEMA = {
    "items": [
        {
            "heading": "вопрос 10–320 символов",
            "points": ["ровно четыре разных кратких ответа до 160 символов"],
            "answer": "индекс верного варианта от 0 до 3",
            "explanation": "пояснение от 10 до 500 знаков",
            "ref": "номер фрагмента или 0 без материала",
        }
    ]
}
Choice = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class Question(BaseModel):
    heading: str = Field(min_length=10, max_length=320)
    points: list[Choice] = Field(min_length=4, max_length=4)
    answer: int = Field(ge=0, le=3, strict=True)
    explanation: str = Field(min_length=10, max_length=500)
    ref: int = Field(ge=0)


class Result(BaseModel):
    items: list[Question] = Field(min_length=MIN, max_length=MAX)


def norm(text):
    return " ".join(text.lower().replace("ё", "е").split()).strip(" .!?,")


def check(req, out):
    if len(out.items) != req.count:
        raise ValueError("Неверное количество заданий.")
    if len({norm(s.heading) for s in out.items}) != req.count:
        raise ValueError("Обнаружены повторяющиеся вопросы.")
    for q in out.items:
        if len({norm(p) for p in q.points}) != 4 or any(not norm(p) for p in q.points):
            raise ValueError("Нужны четыре различных ответа.")
        if len(q.heading.strip()) < 10 or len(q.explanation.strip()) < 10:
            raise ValueError("Добавьте вопрос и объяснение.")


def offline(req, facts):
    rng = random.Random(req.title + "".join(x["text"] for x in facts))
    vocab = []
    byline = []
    stop = set(
        "одинаковые такие которое которая который после более также своих могут каждого только среди однако таких данные нужно когда своей чтобы будет согласно другие другие каких можно своих таким нужно".split()
    )
    for f in facts:
        tokens = re.findall(r"\b(?:\d+(?:[,.]\d+)?%?|[А-Яа-яЁёA-Za-z-]{5,})\b", f["text"])
        terms = [x for x in tokens if x.casefold() not in stop and len(x) <= 70]
        vocab.extend(terms)
        byline.append((f, terms))
    unique = {norm(t): t for t in vocab}
    questions = []
    # When four numbers can form plausible choices, compare measurements first.
    if sum(t[0].isdigit() for t in unique) >= 4:
        byline.sort(key=lambda pair: not any(t[0].isdigit() for t in pair[1]))
    for f, words in byline:
        sentence = f["text"]
        for word in sorted(words, key=lambda x: (x[0].isdigit(), len(x)), reverse=True):
            options = [
                v
                for k, v in unique.items()
                if k != norm(word)
                and k not in norm(sentence)
                and v[0].isdigit() == word[0].isdigit()
            ]
            if len(options) < 3:
                continue
            correct = word
            if not word[0].isdigit():
                # Prefer similar endings to avoid grammatical clues.
                rng.shuffle(options)
                options.sort(
                    key=lambda t: sum(t.lower().endswith(word.lower()[-k:]) for k in (1, 2, 3)),
                    reverse=True,
                )
                distractors = options[:3]
            else:
                distractors = rng.sample(options, 3)
            choices = distractors + [correct]
            rng.shuffle(choices)
            heading = "Восстановите пропуск по конспекту. " + re.sub(
                r"\b" + re.escape(word) + r"\b", "____", sentence, flags=re.I
            )
            if any(norm(q.heading) == norm(heading) for q in questions):
                continue
            questions.append(
                Question(
                    heading=heading,
                    points=choices,
                    answer=choices.index(correct),
                    explanation=sentence,
                    ref=f["ref"],
                )
            )
            break
        if len(questions) == req.count:
            break
    if len(questions) != req.count:
        raise ValueError(
            "Недостаточно разных предложений и терминов для теста с пропусками. Добавьте материал или уменьшите число вопросов."
        )
    return Result(items=questions)


def export(req, out, refs):
    questions = document(
        req.title,
        "Проверочная работа",
        f"{req.audience}  ·  {req.minutes} мин  ·  один ответ в каждом задании",
    )
    key = document(req.title, "Ключ преподавателя", "Один балл за каждый верный ответ.")
    for n, i in enumerate(out.items, 1):
        questions.add_heading(f"{n}. {i.heading}", 1)
        for label, point in zip("АБВГ", i.points):
            questions.add_paragraph(f"{label}. {point}")
        key.add_heading(f"{n}. {'АБВГ'[i.answer]} · {i.points[i.answer]}", 1)
        key.add_paragraph(i.explanation + (f" [{i.ref}]" if i.ref else ""))
    appendix(key, refs)
    return {"questions.docx": save(questions), "key.docx": save(key)}
