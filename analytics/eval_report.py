"""Офлайн-оценка качества бота: retrieval, отказы, скорость, калибровка порога (docs/08_quality_evaluation.md).

Формат входного CSV (по строке на тест-кейс):
  case_id, part, answerable(0/1), expected_doc_ids("a;b"), retrieved_doc_ids("x;y;z" в порядке ранга),
  top_score, judge_score(0-5), latency_ms, expected_segment, predicted_segment

Запуск:
  python analytics/eval_report.py --make-sample        # создать синтетический пример
  python analytics/eval_report.py --results data/sample/eval_results_sample.csv
Выход: analytics/outputs/eval_report.md, analytics/outputs/threshold.png
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "outputs"
SAMPLE = ROOT / "data" / "sample" / "eval_results_sample.csv"
FIELDS = ["case_id", "part", "answerable", "expected_doc_ids", "retrieved_doc_ids", "top_score",
          "judge_score", "latency_ms", "expected_segment", "predicted_segment"]


def make_sample(n: int = 300, seed: int = 7) -> None:
    random.seed(seed)
    segs = ["S1", "S2", "S3", "S4", "S5"]
    SAMPLE.parent.mkdir(parents=True, exist_ok=True)
    with SAMPLE.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for i in range(n):
            part = random.choices("ABCDE", weights=[25, 40, 15, 13, 7])[0]
            answerable = 0 if part == "D" else 1
            exp = f"kb_doc_{random.randint(1, 60):03d}" if answerable else ""
            pool = [f"kb_doc_{random.randint(1, 60):03d}" for _ in range(10)]
            if answerable:
                rank = random.choices(range(11), weights=[45, 15, 8, 6, 4, 3, 2, 2, 1, 1, 13])[0]
                if rank < 10:
                    pool[rank] = exp
            score = random.betavariate(6, 2.5) if answerable and exp in pool[:3] else random.betavariate(2.5, 4)
            es = random.choice(segs)
            ps = es if random.random() < 0.87 else random.choice(segs)
            judge = (random.choices([3, 4, 5], weights=[2, 4, 4])[0] if answerable and exp in pool[:3]
                     else random.choices([0, 1, 2, 3], weights=[3, 2, 3, 2])[0])
            w.writerow({"case_id": f"c{i:04d}", "part": part, "answerable": answerable, "expected_doc_ids": exp,
                        "retrieved_doc_ids": ";".join(pool), "top_score": round(score, 3), "judge_score": judge,
                        "latency_ms": int(random.lognormvariate(8.05, 0.3)), "expected_segment": es,
                        "predicted_segment": ps})
    print(f"Синтетический пример: {SAMPLE.relative_to(ROOT)}")


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def recall_at_k(rows, k):
    ans = [r for r in rows if r["answerable"] == "1"]
    hit = sum(1 for r in ans if set(r["expected_doc_ids"].split(";")) & set(r["retrieved_doc_ids"].split(";")[:k]))
    return hit / len(ans)


def mrr(rows):
    ans = [r for r in rows if r["answerable"] == "1"]
    total = 0.0
    for r in ans:
        exp = set(r["expected_doc_ids"].split(";"))
        for i, d in enumerate(r["retrieved_doc_ids"].split(";"), 1):
            if d in exp:
                total += 1 / i
                break
    return total / len(ans)


def threshold_sweep(rows):
    """Бот отвечает, если top_score >= t. Правильный ответ = answerable и judge_score >= 3."""
    res = []
    for t100 in range(0, 100, 2):
        t = t100 / 100
        tp = fp = fn = 0
        halluc = 0
        for r in rows:
            answered = float(r["top_score"]) >= t
            good = r["answerable"] == "1" and int(r["judge_score"]) >= 3
            if answered and good:
                tp += 1
            elif answered:
                fp += 1
                halluc += r["answerable"] == "0"
            elif r["answerable"] == "1":
                fn += 1
        p = tp / (tp + fp) if tp + fp else 1.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * p * rc / (p + rc) if p + rc else 0.0
        res.append((t, p, rc, f1, halluc / len(rows)))
    return res


def pct(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, int(q * len(v)))]


def plot_threshold(sweep, best_t, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    t = [s[0] for s in sweep]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(t, [s[1] for s in sweep], label="Precision (ответил и прав)", color="#4b3fb5")
    ax.plot(t, [s[2] for s in sweep], label="Recall (ответил, когда мог)", color="#8a8a8a")
    ax.plot(t, [s[3] for s in sweep], label="F1", color="#e30611", lw=2)
    ax.axvline(best_t, ls="--", color="#222", lw=1)
    ax.text(best_t + 0.01, 0.05, f"T = {best_t:.2f}")
    ax.set_xlabel("Порог top_score")
    ax.set_title("Калибровка порога «отвечать / уточнять»")
    ax.legend(loc="lower left", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(SAMPLE))
    ap.add_argument("--make-sample", action="store_true")
    args = ap.parse_args()
    if args.make_sample or not Path(args.results).exists():
        make_sample()
    rows = load(Path(args.results))
    OUT.mkdir(exist_ok=True)

    sweep = threshold_sweep(rows)
    best = max(sweep, key=lambda s: s[3])
    safe = [s for s in sweep if s[4] <= 0.02]
    best_safe = max(safe, key=lambda s: s[3]) if safe else None
    plot_threshold(sweep, (best_safe or best)[0], OUT / "threshold.png")
    lat = [int(r["latency_ms"]) for r in rows]
    seg_acc = sum(r["expected_segment"] == r["predicted_segment"] for r in rows) / len(rows)
    judge_by_part = {}
    for p in sorted({r["part"] for r in rows}):
        sub = [int(r["judge_score"]) for r in rows if r["part"] == p]
        judge_by_part[p] = (len(sub), sum(sub) / len(sub))
    confusion = Counter((r["expected_segment"], r["predicted_segment"]) for r in rows)
    segs = sorted({r["expected_segment"] for r in rows})

    lines = ["# Офлайн-оценка качества (сгенерировано `analytics/eval_report.py`)", "",
             f"Источник: `{Path(args.results).name}`, кейсов: {len(rows)}", "",
             "## Retrieval", "", "| Метрика | Значение |", "|---|---|"]
    for k in (1, 3, 5, 10):
        lines.append(f"| Recall@{k} | {recall_at_k(rows, k):.3f} |")
    lines += [f"| MRR | {mrr(rows):.3f} |", "",
              "## Порог «отвечать / уточнять»", "",
              f"Лучший порог по F1: **T = {best[0]:.2f}** → precision {best[1]:.2f}, recall {best[2]:.2f}, "
              f"F1 {best[3]:.2f}, доля ответов на неотвечаемые {best[4]:.1%}", "",
              (f"С ограничением «ответы на неотвечаемые ≤ 2 %»: **T = {best_safe[0]:.2f}** → precision {best_safe[1]:.2f}, "
               f"recall {best_safe[2]:.2f}, F1 {best_safe[3]:.2f}, ответы на неотвечаемые {best_safe[4]:.1%}. "
               "**Рекомендуемый порог** — этот: галлюцинация дороже лишнего уточнения.") if best_safe else
              "Ограничение «≤ 2 %» недостижимо — нужно улучшать retrieval.", "", "![threshold](threshold.png)", "",
              "## Оценка судьи по частям eval-набора", "", "| Часть | Кейсов | Средний балл (0–5) |", "|---|---|---|"]
    lines += [f"| {p} | {n} | {m:.2f} |" for p, (n, m) in judge_by_part.items()]
    lines += ["", "## Сегментация", "", f"Accuracy: **{seg_acc:.1%}**", "",
              "| факт \\ прогноз | " + " | ".join(segs) + " |", "|---|" + "---|" * len(segs)]
    lines += [f"| {e} | " + " | ".join(str(confusion[(e, p)]) for p in segs) + " |" for e in segs]
    lines += ["", "## Скорость", "", f"p50 = {pct(lat, .5)} мс, p95 = {pct(lat, .95)} мс, max = {max(lat)} мс",
              f"Доля ответов > 6 с: {sum(l > 6000 for l in lat) / len(lat):.1%}", ""]
    (OUT / "eval_report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
