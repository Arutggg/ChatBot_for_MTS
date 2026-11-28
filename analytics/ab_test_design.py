"""Дизайн A/B-теста пилота: размер выборки и длительность.

Единица рандомизации — посетитель сайта (visit_id / cookie).
  A (контроль): сайт с формой, без виджета.
  B (тест):     сайт с формой + виджет ИИ-консультанта.
Основная метрика: CR визит -> заявка (любой канал: форма + бот), чтобы учесть каннибализацию.

Запуск: python analytics/ab_test_design.py
"""
from __future__ import annotations

import math
from statistics import NormalDist


def sample_size_per_group(p_base: float, mde_rel: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Двусторонний z-тест для двух долей (формула с раздельными дисперсиями)."""
    p_test = p_base * (1 + mde_rel)
    z_a = NormalDist().inv_cdf(1 - alpha / 2)
    z_b = NormalDist().inv_cdf(power)
    p_bar = (p_base + p_test) / 2
    num = (z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(p_base * (1 - p_base) + p_test * (1 - p_test))) ** 2
    return math.ceil(num / (p_test - p_base) ** 2)


def main() -> None:
    p_base = 0.015            # допущение: текущий CR сайта в заявку
    visits_per_week = 20_000 / 4.3
    print(f"Baseline CR = {p_base:.1%}, трафик ≈ {visits_per_week:,.0f} визитов/нед, сплит 50/50\n")
    print("| MDE (относит.) | n на группу | Всего визитов | Недель |")
    print("|---|---|---|---|")
    for mde in (0.10, 0.15, 0.20, 0.25, 0.30):
        n = sample_size_per_group(p_base, mde)
        weeks = 2 * n / visits_per_week
        print(f"| +{mde:.0%} | {n:,} | {2 * n:,} | {weeks:.1f} |".replace(",", " "))
    print("\nВывод: при трафике ~20 тыс. визитов/мес надёжно ловится эффект от +25–30 % за 6–8 недель;"
          " меньший эффект требует больше трафика или CUPED/стратификации по источнику трафика.")


if __name__ == "__main__":
    main()
