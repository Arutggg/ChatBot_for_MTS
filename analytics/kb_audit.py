"""Аудит базы знаний Energytool и тестовых вопросов.

Положите материалы кейса в data/raw/ (папка в .gitignore — по ограничениям кейса их нельзя публиковать):
  data/raw/kb/          — документы базы знаний (.md .txt .html .json; .pdf/.docx — если установлены pypdf / python-docx)
  data/raw/questions/   — тестовые вопросы (.csv / .json / .jsonl)

Что считает:
  1. Объём БЗ: число документов, длина в словах, оценка числа чанков.
  2. Покрытие сегментов (S1–S5) и тем — по словарям ключевых слов из docs/02_audience_segments.md.
  3. Почти-дубликаты документов (Jaccard по шинглам).
  4. Тестовые вопросы: распределение по сегментам, длине, доля диалогов, вопросы без ключевых слов БЗ (риск «нет ответа»).

Запуск: python analytics/kb_audit.py [--kb data/raw/kb] [--questions data/raw/questions]
Выход:  analytics/outputs/kb_audit.md (агрегаты, без текста документов)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "outputs"

SEGMENT_TERMS = {
    "S1 МСБ": ["счет", "счёт", "ценов", "категори", "тариф", "пиков", "магазин", "кафе", "офис", "сниз", "эконом"],
    "S2 Предприятия": ["учет энергоресурс", "учёт энергоресурс", "предприят", "потер", "точк учет", "точек учёт", "мониторинг", "диспетчер"],
    "S3 СНТ": ["снт", "садовод", "товарищ", "участк", "неплательщик", "должник", "отключ"],
    "S4 РСО/сети": ["хищени", "вмешательств", "незаконн", "сетев", "ресурсоснабжа", "коммерческ потер"],
    "S5 Менеджеры МТС": ["менеджер", "партнер", "партнёр", "клиент"],
}
TOPIC_TERMS = {
    "Цены/стоимость": ["цена", "стоимост", "руб", "₽", "подписк", "тариф"],
    "Оборудование/счётчики": ["счетчик", "счётчик", "прибор", "датчик", "оборудован"],
    "Законодательство": ["закон", "постановлен", "фз", "требовани", "норматив"],
    "Интеграции/учёт": ["аскуэ", "интеграц", "платформ", "api", "личный кабинет"],
}


def read_text(p: Path) -> str:
    suf = p.suffix.lower()
    try:
        if suf in {".md", ".txt"}:
            return p.read_text(encoding="utf-8", errors="ignore")
        if suf in {".html", ".htm"}:
            return html.unescape(re.sub(r"<[^>]+>", " ", p.read_text(encoding="utf-8", errors="ignore")))
        if suf == ".json":
            return json.dumps(json.loads(p.read_text(encoding="utf-8")), ensure_ascii=False)
        if suf == ".pdf":
            from pypdf import PdfReader  # type: ignore
            return "\n".join(page.extract_text() or "" for page in PdfReader(str(p)).pages)
        if suf == ".docx":
            import docx  # type: ignore
            return "\n".join(par.text for par in docx.Document(str(p)).paragraphs)
    except Exception as e:  # noqa: BLE001
        print(f"  ! не удалось прочитать {p.name}: {e}")
    return ""


def words(t: str) -> list[str]:
    return re.findall(r"[a-zа-яё0-9]+", t.lower())


def coverage(text: str, terms: dict[str, list[str]]) -> dict[str, int]:
    low = text.lower()
    return {k: sum(low.count(term) for term in v) for k, v in terms.items()}


def shingles(ws: list[str], n: int = 5) -> set[tuple]:
    return {tuple(ws[i:i + n]) for i in range(max(0, len(ws) - n + 1))}


def load_questions(qdir: Path) -> list[str]:
    qs: list[str] = []
    for p in sorted(qdir.rglob("*")):
        if p.suffix.lower() == ".csv":
            with p.open(encoding="utf-8", errors="ignore") as f:
                for row in csv.DictReader(f):
                    qs.append(" ".join(str(v) for v in row.values() if v))
        elif p.suffix.lower() in {".json", ".jsonl"}:
            raw = p.read_text(encoding="utf-8", errors="ignore")
            items = [json.loads(l) for l in raw.splitlines() if l.strip()] if p.suffix == ".jsonl" else json.loads(raw)
            if isinstance(items, dict):
                items = next((v for v in items.values() if isinstance(v, list)), [items])
            qs += [json.dumps(it, ensure_ascii=False) for it in items]
    return qs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb", default=str(ROOT / "data" / "raw" / "kb"))
    ap.add_argument("--questions", default=str(ROOT / "data" / "raw" / "questions"))
    ap.add_argument("--chunk-words", type=int, default=350)
    args = ap.parse_args()
    kb, qdir = Path(args.kb), Path(args.questions)

    def rel(x: Path) -> str:
        try:
            return str(x.resolve().relative_to(ROOT))
        except ValueError:
            return x.name
    OUT.mkdir(exist_ok=True)
    lines = ["# Аудит базы знаний и тестовых вопросов", ""]

    docs = {p: read_text(p) for p in sorted(kb.rglob("*")) if p.is_file()} if kb.exists() else {}
    docs = {p: t for p, t in docs.items() if t.strip()}
    if not docs:
        lines.append(f"⚠️ Документы не найдены в `{rel(kb)}`. Положите туда базу знаний из папки данных кейса.")
    else:
        lens = sorted(len(words(t)) for t in docs.values())
        total = sum(lens)
        lines += ["## 1. Объём", "", "| Показатель | Значение |", "|---|---|",
                  f"| Документов | {len(docs)} |", f"| Слов всего | {total:,} |".replace(",", " "),
                  f"| Медиана слов в документе | {lens[len(lens) // 2]} |", f"| Мин / макс | {lens[0]} / {lens[-1]} |",
                  f"| Оценка числа чанков (~{args.chunk_words} слов) | {sum(max(1, l // args.chunk_words + 1) for l in lens)} |", ""]
        cov = Counter()
        per_doc_seg = Counter()
        for t in docs.values():
            c = coverage(t, SEGMENT_TERMS)
            cov.update(c)
            per_doc_seg.update(k for k, v in c.items() if v)
        tcov = Counter()
        for t in docs.values():
            tcov.update({k: 1 for k, v in coverage(t, TOPIC_TERMS).items() if v})
        lines += ["## 2. Покрытие сегментов", "", "| Сегмент | Упоминаний терминов | Документов с упоминанием |", "|---|---|---|"]
        lines += [f"| {k} | {cov[k]} | {per_doc_seg[k]} |" for k in SEGMENT_TERMS]
        lines += ["", "| Тема | Документов |", "|---|---|"] + [f"| {k} | {tcov[k]} |" for k in TOPIC_TERMS]
        weak = [k for k in SEGMENT_TERMS if per_doc_seg[k] <= 1]
        if weak:
            lines += ["", f"**Риск:** слабое покрытие сегментов {', '.join(weak)} → бот будет чаще отвечать «нет в базе»; "
                      "для них важны корректный отказ и раннее предложение специалиста."]
        sh = {p: shingles(words(t)) for p, t in docs.items()}
        items = list(sh.items())
        dups = []
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i][1], items[j][1]
                if a and b:
                    jac = len(a & b) / len(a | b)
                    if jac > 0.6:
                        dups.append((items[i][0].name, items[j][0].name, jac))
        lines += ["", "## 3. Почти-дубликаты (Jaccard > 0.6)", ""]
        lines += [f"- `{a}` ↔ `{b}`: {j:.2f}" for a, b, j in dups] or ["Не найдено."]
        lines.append("")

    qs = load_questions(qdir) if qdir.exists() else []
    lines += ["## 4. Тестовые вопросы", ""]
    if not qs:
        lines.append(f"⚠️ Вопросы не найдены в `{rel(qdir)}`.")
    else:
        seg_hits = Counter()
        no_hit = 0
        for q in qs:
            c = coverage(q, SEGMENT_TERMS)
            top = max(c, key=c.get)
            if c[top] == 0:
                no_hit += 1
            else:
                seg_hits[top] += 1
        qlen = sorted(len(words(q)) for q in qs)
        dialog = sum(1 for q in qs if '"role"' in q or "assistant" in q.lower())
        lines += ["| Показатель | Значение |", "|---|---|", f"| Вопросов / кейсов | {len(qs)} |",
                  f"| Из них диалоговых (с историей) | {dialog} |", f"| Медиана длины, слов | {qlen[len(qlen) // 2]} |",
                  f"| Без сегментных ключевых слов | {no_hit} ({no_hit / len(qs):.0%}) |", "",
                  "| Сегмент (по ключевым словам) | Вопросов |", "|---|---|"]
        lines += [f"| {k} | {v} |" for k, v in seg_hits.most_common()]
    (OUT / "kb_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
