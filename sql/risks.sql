-- One row per open deal with every reason it might slip.
-- Aggregate contacts before joining so a deal is never counted twice.
-- :knows_* are 0 when an imported file has no such column. A column we never saw is not a risk.
WITH coverage AS (
    SELECT deal_id, COUNT(DISTINCT contact_id) AS contacts,
           MAX(CASE WHEN role = 'Economic buyer' THEN 1 ELSE 0 END) AS buyer
    FROM contacts
    GROUP BY deal_id
), pipeline AS (
    SELECT d.*, COALESCE(d.contact_count, c.contacts, 0) AS contacts,
           COALESCE(d.has_buyer, c.buyer, 0) AS buyer, phase(d.stage) AS phase,
           CAST(julianday(:as_of) - julianday(d.last_activity) AS INTEGER) AS age_days,
           CAST(julianday(d.close_date) - julianday(:as_of) AS INTEGER) AS days_to_close
    FROM deals d
    LEFT JOIN coverage c ON d.id = c.deal_id
    WHERE phase(d.stage) <> 'closed'
), flags AS (
    SELECT *, CASE WHEN age_days >= :days THEN 1 ELSE 0 END AS stale,
           age_days IS NULL AND :knows_activity AS never_contacted,
           contacts = 1 AND :knows_contacts AS single_contact,
           contacts = 0 AND :knows_contacts AS no_contacts,
           buyer = 0 AND :knows_buyer AS missing_buyer,
           days_to_close < 0 AS past_close,
           phase = 'early' AND days_to_close BETWEEN 0 AND 30 AS closing_early,
           TRIM(next_step) = '' AND :knows_next AS no_next_step
    FROM pipeline
)
SELECT *, stale + never_contacted + single_contact + no_contacts + missing_buyer
          + past_close + closing_early + no_next_step AS flag_count
FROM flags
ORDER BY flag_count DESC, amount DESC, id;
