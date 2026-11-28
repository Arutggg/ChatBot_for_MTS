"""Отчёт по воронке и качеству: прогоняет SQL из analytics/sql/ на базе логов и рисует воронку.

Запуск: python analytics/funnel_report.py [--db data/sample/demo.db]
Выход:  analytics/outputs/funnel_report.md, analytics/outputs/funnel.png
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "outputs"


def run_sql_file(con: sqlite3.Connection, path: Path) -> list[tuple[list[str], list[tuple]]]:
    results = []
    for stmt in path.read_text(encoding="utf-8").split(";"):
        body = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
        if not body:
            continue
        cur = con.execute(body)
        cols = [d[0] for d in cur.description]
        results.append((cols, cur.fetchall()))
    return results


def md_table(cols, rows) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join("" if v is None else str(v) for v in r) + " |" for r in rows]
    return "\n".join(out)


def plot_funnel(stages: list[tuple[str, int]], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    top = stages[0][1]
    for i, (name, v) in enumerate(stages):
        ax.barh(len(stages) - 1 - i, v, color="#e30611" if i == len(stages) - 1 else "#4b3fb5", alpha=0.88)
        prev = stages[i - 1][1] if i else v
        ax.text(v + top * 0.01, len(stages) - 1 - i,
                f"{v:,}".replace(",", " ") + f"   ({v / top:.0%} от открытий; {v / prev:.0%} от пред.)",
                va="center", fontsize=9)
    ax.set_yticks(range(len(stages)), [s[0] for s in reversed(stages)])
    ax.set_xlim(0, top * 1.95)
    ax.set_title("Воронка ИИ-консультанта (синтетические данные)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "sample" / "demo.db"))
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    con = sqlite3.connect(args.db)

    totals = con.execute("""
        SELECT SUM(event_name='widget_open'),
               COUNT(DISTINCT CASE WHEN event_name='user_message' THEN session_id END),
               COUNT(DISTINCT CASE WHEN event_name='bot_message' AND json_extract(props,'$.type')='answer' THEN session_id END),
               SUM(event_name='lead_offer_shown'), SUM(event_name='lead_offer_accepted'), SUM(event_name='lead_created')
        FROM events""").fetchone()
    names = ["Открыли чат", "Написали сообщение", "Получили рекомендацию", "Предложен менеджер", "Согласились", "Заявка создана"]
    stages = list(zip(names, totals))
    plot_funnel(stages, OUT / "funnel.png")

    parts = ["# Отчёт по воронке и качеству (синтетические данные)", "", "![funnel](funnel.png)", "",
             "## Воронка по неделям", ""]
    for cols, rows in run_sql_file(con, HERE / "sql" / "02_funnel.sql"):
        parts.append(md_table(cols, rows))
    titles = ["Типы ответов бота", "Скорость ответа", "Качество заявок по сегментам", "Обратная связь", "Drop-off после первого ответа"]
    for t, (cols, rows) in zip(titles, run_sql_file(con, HERE / "sql" / "03_quality_metrics.sql")):
        parts += ["", f"## {t}", "", md_table(cols, rows)]
    (OUT / "funnel_report.md").write_text("\n".join(parts) + "\n", encoding="utf-8")
    print("\n".join(parts))


if __name__ == "__main__":
    main()
