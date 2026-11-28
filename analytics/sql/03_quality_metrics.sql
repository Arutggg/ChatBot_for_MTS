-- Качество и скорость ответов (SQLite)

-- 1. Доли типов ответов бота: clarify rate, fallback rate
SELECT
    msg_type,
    COUNT(*) AS n,
    ROUND(1.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 3) AS share
FROM messages
WHERE role = 'bot'
GROUP BY msg_type
ORDER BY n DESC;

-- 2. p50 / p95 latency (SQLite без функции quantile — через ранжирование)
WITH r AS (
    SELECT latency_ms,
           ROW_NUMBER() OVER (ORDER BY latency_ms) AS rn,
           COUNT(*) OVER () AS cnt
    FROM messages
    WHERE role = 'bot' AND latency_ms IS NOT NULL
)
SELECT
    MIN(CASE WHEN rn >= 0.50 * cnt THEN latency_ms END) AS p50_ms,
    MIN(CASE WHEN rn >= 0.95 * cnt THEN latency_ms END) AS p95_ms,
    MAX(latency_ms) AS max_ms
FROM r;

-- 3. Качество заявок по сегментам
SELECT
    segment,
    COUNT(*) AS leads,
    ROUND(AVG(lead_score), 1) AS avg_score,
    ROUND(AVG(n_facts >= 3), 3) AS full_card_share,
    ROUND(AVG(temperature = 'hot'), 3) AS hot_share
FROM leads
GROUP BY segment
ORDER BY leads DESC;

-- 4. Обратная связь по ответам
SELECT
    ROUND(AVG(feedback = 1), 3)  AS thumbs_up_share,
    ROUND(AVG(feedback = -1), 3) AS thumbs_down_share,
    COUNT(feedback) AS rated
FROM messages
WHERE role = 'bot' AND feedback IS NOT NULL;

-- 5. Drop-off после первого ответа: сессии, где пользователь написал ровно 1 сообщение
SELECT
    ROUND(1.0 * SUM(n_user = 1) / COUNT(*), 3) AS drop_after_first
FROM (
    SELECT session_id, SUM(role = 'user') AS n_user
    FROM messages GROUP BY session_id HAVING n_user >= 1
);
