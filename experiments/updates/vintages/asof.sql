-- Parameters: :policy is ncei, first, latest or dual.
-- :minutes is 0, 1, 5 or 60. :slot is a single scheduled UTC time or NULL for all.
-- The candidate filter runs before source ranking. No "final version" shortcut.
WITH decisions AS (
    SELECT d.*, strftime('%Y-%m-%dT%H:%M:%SZ', d.scheduled_utc, '+' || :minutes || ' minutes') AS deadline_utc
    FROM schedule d
    WHERE :slot IS NULL OR d.scheduled_utc=:slot
),
ranked AS (
    SELECT d.task,d.target_utc,d.cycle,d.scheduled_utc,d.deadline_utc,
           c.scheduled_utc AS source_utc,m.archive,m.member,m.sha256,
           m.issued_utc,m.stamp_utc,m.ready_utc,c.scaled,
           row_number() OVER (
               PARTITION BY d.task,d.target_utc,d.cycle
               ORDER BY c.scheduled_utc DESC,
                   CASE WHEN :policy='latest' THEN m.ready_utc END DESC,
                   m.ready_utc ASC,m.archive ASC
           ) AS rank
    FROM decisions d
    JOIN cells c ON (d.task=c.task AND d.target_utc=c.target_utc
                     AND c.scheduled_utc<=d.scheduled_utc)
    JOIN messages m ON m.id=c.message_id
    WHERE m.ready_utc<=d.deadline_utc AND d.deadline_utc<d.target_utc
      AND (:policy='dual' OR (:policy='ncei' AND m.archive='ncei')
           OR (:policy IN ('first','latest') AND m.archive='iem'))
)
SELECT d.task,d.target_utc,d.cycle,d.scheduled_utc,d.deadline_utc,
       r.source_utc,r.archive,r.member,r.sha256,r.issued_utc,r.stamp_utc,r.ready_utc,
       CASE WHEN r.source_utc IS NULL THEN 'backup'
            WHEN r.source_utc=d.scheduled_utc THEN 'direct' ELSE 'older' END AS route,
       r.scaled,CASE WHEN d.task='D4' THEN coalesce(r.scaled,6)/3.0
                     ELSE coalesce(r.scaled,5)/100.0 END AS prediction
FROM decisions d
LEFT JOIN ranked r ON r.task=d.task AND r.target_utc=d.target_utc
                  AND r.cycle=d.cycle AND r.rank=1
ORDER BY d.task,d.target_utc,d.cycle;
