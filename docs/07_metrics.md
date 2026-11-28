# 07. Система метрик, воронка и план трекинга

## 7.1. Дерево метрик

```
NSM: Квалифицированные заявки через бота в неделю (lead_score ≥ 40, полная карточка)
│
├── Трафик в бота
│   ├── Визиты сайта
│   └── Widget open rate = открытия виджета / визиты
│
├── Вовлечение
│   ├── Engagement rate = сессии с ≥1 сообщением пользователя / открытия
│   └── Ср. число реплик пользователя в сессии
│
├── Конверсия
│   ├── Recommend rate = сессии с рекомендацией / вовлечённые сессии
│   ├── Offer rate = сессии с предложением менеджера / сессии с рекомендацией
│   ├── Accept rate = согласились / получили предложение
│   └── Completion rate = заявки созданы / согласились (потери на сборе контактов)
│
└── Качество заявки
    ├── Полнота карточки = доля заявок с segment + task + ≥3 facts
    ├── Доля hot/warm
    └── Downstream: CR заявка → КП, КП → сделка, длительность 1-го звонка
```

**Guardrail-метрики (не должны ухудшиться):**
- CR формы на сайте (бот не должен «съедать» заявки, которые и так пришли бы) — смотрим общий CR сайта, а не только бота;
- Groundedness ответов ≥ 95 %, доля галлюцинаций по ценам = 0;
- p95 latency ≤ 6 с, error rate < 1 %;
- Доля диалогов с негативной оценкой (thumbs down) ≤ 10 %.

## 7.2. Формулы

| Метрика | Формула | Гранулярность |
|---|---|---|
| Widget open rate | `count(widget_open) / count(distinct visit_id)` | день |
| Engagement rate | `count(sessions с user_message ≥ 1) / count(widget_open)` | день |
| Session → Lead CR | `count(lead_created) / count(engaged sessions)` | неделя |
| Accept rate | `count(lead_offer_accepted) / count(lead_offer_shown)` | неделя |
| Полнота карточки | `count(leads where segment and task and n_facts ≥ 3) / count(leads)` | неделя |
| Clarify rate | `count(bot_messages type=clarify) / count(bot_messages)` | день |
| Fallback rate | `count(bot_messages type in (no_answer, out_of_scope)) / count(bot_messages)` | день |
| p95 latency | `quantile(latency_ms, 0.95)` | час/день |
| Drop-off после 1-го ответа | `count(sessions с ровно 1 user_message) / count(engaged)` | день |

SQL-реализация: [`analytics/sql/02_funnel.sql`](../analytics/sql/02_funnel.sql), [`analytics/sql/03_quality_metrics.sql`](../analytics/sql/03_quality_metrics.sql).

## 7.3. План трекинга (event tracking plan)

| Событие | Когда | Ключевые свойства |
|---|---|---|
| `widget_shown` | виджет показан на странице | `visit_id`, `page_url`, `utm_*` |
| `widget_open` | пользователь открыл чат | `visit_id`, `session_id` |
| `quick_reply_click` | клик по кнопке-подсказке | `session_id`, `option` |
| `user_message` | сообщение пользователя | `session_id`, `msg_id`, `length`, `turn_n` |
| `bot_message` | ответ бота | `session_id`, `msg_id`, `type` (answer / clarify / no_answer / out_of_scope / offer / confirm), `intent`, `segment`, `latency_ms`, `retrieval_ms`, `llm_ms`, `kb_doc_ids`, `top_score`, `n_words` |
| `lead_offer_shown` | бот предложил менеджера | `session_id`, `trigger` (recommend / price / s4 / oos / user_request) |
| `lead_offer_accepted` / `_declined` | ответ пользователя | `session_id` |
| `lead_created` | заявка подтверждена | `session_id`, `lead_id`, `segment`, `lead_score`, `n_facts` |
| `feedback` | 👍/👎 на ответ | `msg_id`, `value` |
| `new_dialog` | нажата «Новый диалог» | `old_session_id`, `new_session_id` |
| `error` | ошибка/таймаут | `session_id`, `stage` (retrieval / llm / other), `code` |

Схема хранения — [`analytics/sql/01_schema.sql`](../analytics/sql/01_schema.sql). ПДн (`name`, `phone`) хранятся только в таблице `leads`, в событиях — не пишутся.

## 7.4. Baseline до запуска

Чтобы оценить эффект бота, до пилота фиксируем за 4–8 недель:
1. CR сайта в заявку (по формам) и его недельную дисперсию → нужно для расчёта размера A/B-теста;
2. Долю заявок, отклонённых пресейлом как нецелевые;
3. Среднюю длительность первого звонка и CR заявка → КП;
4. Распределение заявок по сегментам (по данным CRM, если есть).

## 7.5. Дашборд (макет)

| Блок | Визуализация |
|---|---|
| NSM и тренд | KPI-плитка + линия по неделям |
| Воронка бота | Воронка: open → engaged → recommend → offer → accept → lead |
| Качество заявок | Доли hot/warm/cold по неделям, полнота карточки |
| Качество ответов | Fallback rate, clarify rate, 👍/👎, groundedness (из еженедельной разметки) |
| Технические | p50/p95 latency, error rate по стадиям |
| Сегменты | Конверсия и объём по S1–S5 |

Демо-воронка на синтетических данных: `python analytics/funnel_report.py` → `analytics/outputs/funnel.png`.
