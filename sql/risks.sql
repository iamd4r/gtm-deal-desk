-- Aggregate before joining so one deal is counted only once.
WITH coverage AS (
    SELECT deal_id, COUNT(DISTINCT contact_id) AS contacts,
           MAX(CASE WHEN role = 'Economic buyer' THEN 1 ELSE 0 END) AS buyer
    FROM contacts
    GROUP BY deal_id
), pipeline AS (
    SELECT d.*, COALESCE(c.contacts, 0) AS contacts, COALESCE(c.buyer, 0) AS buyer,
           CAST(julianday(:as_of) - julianday(d.last_activity) AS INTEGER) AS age_days
    FROM deals d
    LEFT JOIN coverage c ON d.id = c.deal_id
    WHERE d.stage NOT IN ('Closed Won','Closed Lost')
), flags AS (
    SELECT *, CASE WHEN age_days >= :days THEN 1 ELSE 0 END AS stale,
           age_days IS NULL AS never_contacted,
           contacts = 1 AS single_contact,
           contacts = 0 AS no_contacts,
           buyer = 0 AS missing_buyer
    FROM pipeline
)
SELECT *, stale + never_contacted + single_contact + no_contacts + missing_buyer AS flag_count
FROM flags
ORDER BY flag_count DESC, amount DESC, id;
