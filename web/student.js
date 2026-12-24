"use strict";
const $ = id => document.getElementById(id);
const path = "/api" + location.pathname;
async function api(options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || "Не удалось открыть тест.");
  return data;
}
async function start() {
  const data = await api();
  $("topic").textContent = data.title;
  $("state").textContent = "Заданий " + data.items.length + "  ·  Ориентир " + data.minutes + " мин  ·  Один ответ на вопрос";
  data.items.forEach((q, i) => {
    const box = document.createElement("section");
    box.className = "card stack";
    const header = document.createElement("h3");
    header.textContent = (i + 1) + ". " + q.heading;
    header.id = "question-" + i;
    box.setAttribute("aria-labelledby", header.id);
    box.append(header);
    q.points.forEach((text, j) => {
      const label = document.createElement("label"), input = document.createElement("input");
      label.className = "check choice";
      input.type = "radio";
      input.required = true;
      input.name = "q" + i;
      input.value = j;
      label.append(input, "АБВГ"[j] + ".  " + text);
      box.append(label);
    });
    $("items").append(box);
  });
  $("test").hidden = false;
  $("test").onsubmit = async ev => {
    ev.preventDefault();
    $("notice").hidden = true;
    $("submit").disabled = true;
    try {
      const form = new FormData($("test"));
      const answers = data.items.map((_, i) => Number(form.get("q" + i)));
      const result = await api({ method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ alias: $("alias").value, answers }) });
      $("test").hidden = $("state").hidden = true;
      $("done").hidden = false;
      $("score").textContent = result.score + " из " + result.total;
      $("percent").textContent = "Результат " + result.percent + " %";
      window.scrollTo(0, 0);
    } catch (e) {
      $("notice").textContent = e.message;
      $("notice").hidden = false;
      $("submit").disabled = false;
      setTimeout(() => { $("notice").hidden = true; }, 6000);
    }
  };
}
start().catch(e => {
  $("topic").textContent = "Тест недоступен";
  $("state").textContent = e.message;
});
