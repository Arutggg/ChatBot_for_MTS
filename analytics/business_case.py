"""Бизнес-кейс ИИ-консультанта Energytool: модель воронки, экономика и чувствительность.

ВСЕ входные параметры — допущения аналитика (данных сайта и CRM в кейсе нет).
Перед защитой их нужно заменить на baseline из веб-аналитики и CRM (см. docs/07_metrics.md, §7.4).

Запуск:  python analytics/business_case.py
Выход:   analytics/outputs/business_case.md, analytics/outputs/sensitivity.png
"""
from __future__ import annotations

from dataclasses import dataclass, replace, asdict
from pathlib import Path

OUT = Path(__file__).resolve().parent / "outputs"


@dataclass(frozen=True)
class Assumptions:
    visits_per_month: int = 20_000          # визиты сайта Energytool в месяц
    form_cr: float = 0.015                  # текущий CR визит -> заявка через форму
    widget_open_rate: float = 0.08          # доля визитов, открывших чат
    engagement_rate: float = 0.70           # открыли чат -> написали хотя бы 1 сообщение
    session_to_lead: float = 0.12           # вовлечённая сессия -> заявка
    cannibalization: float = 0.35           # доля заявок бота, которые и так пришли бы через форму
    lead_to_deal_form: float = 0.08         # конверсия заявки из формы в сделку
    lead_to_deal_bot: float = 0.10          # конверсия заявки из бота (лучше квалифицирована)
    margin_per_deal: float = 120_000.0      # валовая маржа на сделку (оборудование + подписка за 1-й год), руб.
    presale_minutes_saved: float = 6.0      # экономия времени пресейла на заявку из бота, мин
    presale_cost_per_hour: float = 900.0    # стоимость часа пресейла, руб.
    llm_cost_per_session: float = 4.0       # инференс + инфраструктура на вовлечённую сессию, руб.
    fixed_cost_per_month: float = 150_000.0 # поддержка, хостинг, обновление БЗ, руб./мес
    dev_cost_one_time: float = 1_500_000.0  # разработка и внедрение, руб.


def evaluate(a: Assumptions) -> dict:
    engaged = a.visits_per_month * a.widget_open_rate * a.engagement_rate
    bot_leads = engaged * a.session_to_lead
    incremental_leads = bot_leads * (1 - a.cannibalization)
    base_leads = a.visits_per_month * a.form_cr

    # Каннибализированные заявки тоже выигрывают от лучшей квалификации (конверсия bot vs form)
    deals_incremental = incremental_leads * a.lead_to_deal_bot
    deals_quality_uplift = bot_leads * a.cannibalization * (a.lead_to_deal_bot - a.lead_to_deal_form)
    extra_deals = deals_incremental + deals_quality_uplift

    margin = extra_deals * a.margin_per_deal
    presale_saving = bot_leads * a.presale_minutes_saved / 60 * a.presale_cost_per_hour
    run_cost = engaged * a.llm_cost_per_session + a.fixed_cost_per_month
    net_monthly = margin + presale_saving - run_cost
    payback = a.dev_cost_one_time / net_monthly if net_monthly > 0 else float("inf")
    roi_year = (net_monthly * 12 - a.dev_cost_one_time) / a.dev_cost_one_time

    return {
        "engaged_sessions": engaged,
        "base_leads_form": base_leads,
        "bot_leads": bot_leads,
        "incremental_leads": incremental_leads,
        "lead_uplift_pct": incremental_leads / base_leads * 100,
        "extra_deals": extra_deals,
        "margin": margin,
        "presale_saving": presale_saving,
        "run_cost": run_cost,
        "net_monthly": net_monthly,
        "payback_months": payback,
        "roi_year1": roi_year,
    }


SENSITIVITY = {  # параметр: (пессимистично, оптимистично)
    "session_to_lead": (0.06, 0.18),
    "widget_open_rate": (0.04, 0.12),
    "cannibalization": (0.60, 0.15),
    "lead_to_deal_bot": (0.07, 0.13),
    "margin_per_deal": (70_000.0, 180_000.0),
    "llm_cost_per_session": (10.0, 2.0),
    "visits_per_month": (10_000, 35_000),
}

LABELS = {
    "session_to_lead": "Конверсия сессия → заявка",
    "widget_open_rate": "Доля открытий виджета",
    "cannibalization": "Каннибализация формы",
    "lead_to_deal_bot": "Конверсия заявки бота в сделку",
    "margin_per_deal": "Маржа на сделку",
    "llm_cost_per_session": "Стоимость LLM на сессию",
    "visits_per_month": "Трафик сайта",
}


def sensitivity(base: Assumptions) -> list[tuple[str, float, float]]:
    rows = []
    for name, (lo, hi) in SENSITIVITY.items():
        v_lo = evaluate(replace(base, **{name: lo}))["net_monthly"]
        v_hi = evaluate(replace(base, **{name: hi}))["net_monthly"]
        rows.append((name, v_lo, v_hi))
    rows.sort(key=lambda r: abs(r[2] - r[1]))
    return rows


def break_even_session_to_lead(base: Assumptions) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if evaluate(replace(base, session_to_lead=mid))["net_monthly"] > 0:
            hi = mid
        else:
            lo = mid
    return hi


def plot_tornado(base_value: float, rows, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, (name, lo, hi) in enumerate(rows):
        left, right = min(lo, hi), max(lo, hi)
        ax.barh(i, (base_value - left) / 1e3, left=left / 1e3, height=0.55, color="#e30611", alpha=0.85)
        ax.barh(i, (right - base_value) / 1e3, left=base_value / 1e3, height=0.55, color="#4b3fb5", alpha=0.85)
    ax.axvline(base_value / 1e3, color="#222", lw=1)
    ax.axvline(0, color="#999", lw=0.8, ls="--")
    ax.set_yticks(range(len(rows)), [LABELS[r[0]] for r in rows])
    ax.set_xlabel("Чистый эффект в месяц, тыс. руб.")
    ax.set_title("Чувствительность чистого эффекта к допущениям")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def fmt_rub(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ") + " ₽"


def main() -> None:
    OUT.mkdir(exist_ok=True)
    base = Assumptions()
    scenarios = {
        "Пессимистичный": replace(base, widget_open_rate=0.05, session_to_lead=0.07, cannibalization=0.55,
                                  lead_to_deal_bot=0.085, llm_cost_per_session=8.0),
        "Базовый": base,
        "Оптимистичный": replace(base, widget_open_rate=0.11, session_to_lead=0.16, cannibalization=0.20,
                                 lead_to_deal_bot=0.12),
    }
    res = {k: evaluate(v) for k, v in scenarios.items()}
    rows = sensitivity(base)
    plot_tornado(res["Базовый"]["net_monthly"], rows, OUT / "sensitivity.png")
    be = break_even_session_to_lead(base)

    lines = ["# Результаты бизнес-кейса (сгенерировано `analytics/business_case.py`)", "",
             "> Все входные данные — допущения. Замените их на baseline перед защитой.", "",
             "## Допущения (базовый сценарий)", "", "| Параметр | Значение |", "|---|---|"]
    lines += [f"| `{k}` | {v} |" for k, v in asdict(base).items()]
    lines += ["", "## Сценарии (в месяц)", "",
              "| Показатель | " + " | ".join(scenarios) + " |", "|---|" + "---|" * len(scenarios)]
    spec = [
        ("Вовлечённые сессии", "engaged_sessions", lambda x: f"{x:,.0f}".replace(",", " ")),
        ("Заявки из формы (baseline)", "base_leads_form", lambda x: f"{x:,.0f}".replace(",", " ")),
        ("Заявки через бота", "bot_leads", lambda x: f"{x:,.0f}".replace(",", " ")),
        ("Инкрементальные заявки", "incremental_leads", lambda x: f"{x:,.0f}".replace(",", " ")),
        ("Прирост заявок к baseline", "lead_uplift_pct", lambda x: f"+{x:.0f} %"),
        ("Доп. сделки", "extra_deals", lambda x: f"{x:.1f}"),
        ("Доп. маржа", "margin", fmt_rub),
        ("Экономия пресейла", "presale_saving", fmt_rub),
        ("Операционные затраты", "run_cost", fmt_rub),
        ("**Чистый эффект**", "net_monthly", fmt_rub),
        ("Окупаемость, мес.", "payback_months", lambda x: "не окупается" if x == float("inf") else f"{x:.1f}"),
        ("ROI 1-го года", "roi_year1", lambda x: f"{x * 100:.0f} %"),
    ]
    for title, key, f in spec:
        lines.append(f"| {title} | " + " | ".join(f(res[s][key]) for s in scenarios) + " |")
    lines += ["", "## Чувствительность (базовый сценарий, чистый эффект в месяц)", "",
              "| Параметр | Пессимистично | Оптимистично | Размах |", "|---|---|---|---|"]
    for name, lo, hi in reversed(rows):
        lines.append(f"| {LABELS[name]} | {fmt_rub(lo)} | {fmt_rub(hi)} | {fmt_rub(abs(hi - lo))} |")
    lines += ["", f"**Точка безубыточности:** конверсия «сессия → заявка» ≥ **{be * 100:.1f} %** "
              "(при прочих базовых допущениях).", "", "![sensitivity](sensitivity.png)", ""]
    (OUT / "business_case.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
