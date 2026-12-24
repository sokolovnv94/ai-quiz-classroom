"use strict";
const product = {
  action: "Составить тест",
  files: [["questions.docx", "Вопросы для группы"], ["key.docx", "Ключ и разбор"]],
  edit(card, item) {
    card.append(field("Формулировка", item, "heading", 320, 3));
    item.points.forEach((_, i) => card.append(field("Вариант " + "АБВГ"[i], item.points, i, 160)));
    const label = tag("label", "", "Правильный вариант"), select = tag("select");
    item.points.forEach((_, i) => select.add(new Option("АБВГ"[i], i)));
    select.value = item.answer;
    select.onchange = () => { item.answer = +select.value; changed(); };
    label.append(select);
    card.append(label, field("Объяснение для преподавателя", item, "explanation", 500, 3));
  },
  publish(work) {
    const box = tag("div", "card stack");
    box.append(tag("h2", "", "Тест для группы"), tag("div", "muted small",
      "Проверьте ключ. У группы будет отдельная копия этой версии. Дальнейшие правки её не изменят."),
      btn("Открыть по ссылке и QR", async () => {
        if (dirty) throw new Error("Сохраните изменения перед публикацией.");
        await request("rooms", "POST", { work_id: work.id, revision: work.revision });
        await product.rooms();
      }, "primary"));
    return box;
  },
  async rooms() {
    const data = await request("rooms");
    view("rooms", "sessions");
    const target = $("rooms");
    target.replaceChildren(hero("Тесты группы", data.length ? "Одна попытка на код студента. Обновите результаты после сдачи." : "Откройте сохранённый тест, чтобы выдать его группе.",
      btn("Обновить результаты", product.rooms, "soft")));
    const rows = tag("div", "stack");
    target.append(rows);
    for (const room of data) {
      const row = tag("div", "grid"), card = tag("div", "card stack"), share = tag("aside", "card stack");
      const path = "rooms/" + room.id;
      const title = tag("div", "bar");
      title.append(tag("h2", "", room.title), tag("span", "pill", room.open ? "Приём открыт" : "Завершён"));
      card.append(title, tag("div", "muted small", fmt(room.created) + " · Версия " + room.revision + " · Работ сдано " + room.attempts.length));
      if (room.attempts.length) {
        const table = tag("table"), heading = tag("tr");
        for (const name of ["Код студента", "Баллы", "Результат"]) heading.append(tag("th", "", name));
        table.append(heading);
        for (const a of room.attempts) {
          const tr = tag("tr");
          for (const text of [a.alias, a.score + " из " + room.count, a.percent + " %"]) tr.append(tag("td", "", text));
          table.append(tr);
        }
        card.append(table, tag("h3", "", "Ошибки по заданиям"));
        const stats = tag("div", "menu");
        room.errors.forEach((n, i) => stats.append(tag("span", "pill", "№ " + (i + 1) + " · " + n + " из " + room.attempts.length)));
        card.append(stats);
      } else card.append(tag("p", "", "Ответов пока нет."));
      const actions = tag("div", "menu");
      actions.append(btn("Скачать CSV", () => download(path + "/csv", "results.csv")));
      if (room.open) {
        actions.append(btn("Завершить тест", async () => {
          if (!confirm("Закрыть приём ответов, включая начатые работы?")) return;
          await request(path + "/close", "POST");
          await product.rooms();
        }, "danger"));
        const img = tag("img", "qr"), a = tag("a", "link", room.url);
        a.href = room.url;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        img.alt = "QR-код теста";
        const reader = new FileReader();
        reader.onload = () => { img.src = reader.result; };
        reader.readAsDataURL(await request(path + "/image", "GET", undefined, true));
        share.append(tag("h3", "", "Вход для студентов"), img, a);
        if (["localhost", "127.0.0.1", "0.0.0.0", "[::1]"].includes(new URL(a.href).hostname)) {
          share.append(tag("div", "small muted", "Ссылка доступна на этом компьютере. Для других устройств укажите сетевой адрес в PUBLIC_URL и настройте BIND."));
        }
        if (navigator.clipboard) share.append(btn("Скопировать ссылку", async () => {
          await navigator.clipboard.writeText(room.url);
          message("Ссылка скопирована.");
        }));
      } else {
        share.append(tag("h3", "", "Приём ответов закрыт"), tag("p", "", "Для следующей группы создайте новую ссылку из сохранённой работы."));
        actions.append(btn("Удалить результаты", async () => {
          if (!confirm("Удалить этот сеанс и все его ответы?")) return;
          await request(path, "DELETE");
          await product.rooms();
        }, "danger"));
      }
      card.append(actions);
      row.append(card, share);
      rows.append(row);
    }
  }
};
