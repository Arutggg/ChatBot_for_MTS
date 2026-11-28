-- Воронка бота по неделям (SQLite)
WITH s AS (
    SELECT
        e.session_id,
        strftime('%Y-W%W', MIN(e.ts)) AS week,
        MAX(e.event_name = 'widget_open')         AS opened,
        MAX(e.event_name = 'user_message')        AS engaged,
        MAX(e.event_name = 'bot_message' AND json_extract(e.props, '$.type') = 'answer') AS recommended,
        MAX(e.event_name = 'lead_offer_shown')    AS offered,
        MAX(e.event_name = 'lead_offer_accepted') AS accepted,
        MAX(e.event_name = 'lead_created')        AS lead
    FROM events e
    WHERE e.session_id IS NOT NULL
    GROUP BY e.session_id
)
SELECT
    week,
    SUM(opened)      AS opened,
    SUM(engaged)     AS engaged,
    SUM(recommended) AS recommended,
    SUM(offered)     AS offered,
    SUM(accepted)    AS accepted,
    SUM(lead)        AS leads,
    ROUND(1.0 * SUM(engaged) / NULLIF(SUM(opened), 0), 3)    AS engagement_rate,
    ROUND(1.0 * SUM(accepted) / NULLIF(SUM(offered), 0), 3)  AS accept_rate,
    ROUND(1.0 * SUM(lead) / NULLIF(SUM(engaged), 0), 3)      AS session_to_lead
FROM s
GROUP BY week
ORDER BY week;
