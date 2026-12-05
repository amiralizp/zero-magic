-- Gantry demo/presentation queries (PostgreSQL, read-only)
-- Verified against the live local schema (tables: boards, actors, users, prds, cards, comments, runs, labels, card_labels, invites, audit_log).
-- Safe to run in DBeaver/pgAdmin. No writes, no secrets.

-- 1) Full board overview: cards with actor and PRD context.
-- LEFT JOIN keeps unassigned cards visible (and cards without a PRD).
SELECT
  c.id            AS card_id,
  c.title         AS card_title,
  c.stage,
  c.version,
  c.created_at,
  c.updated_at,
  a_asg.id        AS assignee_id,
  a_asg.display_name AS assignee_name,
  a_asg.role      AS assignee_role,
  a_creator.id    AS created_by_id,
  a_creator.display_name AS created_by_name,
  p.id            AS prd_id,
  p.title         AS prd_title
FROM cards c
LEFT JOIN actors a_asg     ON a_asg.id = c.assignee_id
LEFT JOIN actors a_creator ON a_creator.id = c.created_by
LEFT JOIN prds   p         ON p.id = c.prd_id
ORDER BY
  CASE c.stage
    WHEN 'spec' THEN 1 WHEN 'ready' THEN 2 WHEN 'building' THEN 3
    WHEN 'checks' THEN 4 WHEN 'validation' THEN 5 WHEN 'done' THEN 6 ELSE 99
  END,
  c.updated_at DESC,
  c.id;

-- 2) Card counts grouped by stage (board funnel).
SELECT
  c.stage,
  COUNT(*) AS card_count
FROM cards c
GROUP BY c.stage
ORDER BY CASE c.stage
  WHEN 'spec' THEN 1 WHEN 'ready' THEN 2 WHEN 'building' THEN 3
  WHEN 'checks' THEN 4 WHEN 'validation' THEN 5 WHEN 'done' THEN 6 ELSE 99
END;

-- 3) Workload per human & AI agent.
-- LEFT JOIN + COUNT(cards.id) keeps actors with zero assigned cards.
SELECT
  a.id           AS actor_id,
  a.display_name,
  a.role,
  a.is_admin,
  COUNT(c.id)    AS assigned_cards,
  COUNT(c.id) FILTER (WHERE c.stage = 'building')   AS building_cards,
  COUNT(c.id) FILTER (WHERE c.stage = 'checks')     AS checks_cards,
  COUNT(c.id) FILTER (WHERE c.stage = 'validation') AS validation_cards,
  COUNT(c.id) FILTER (WHERE c.stage = 'done')       AS done_cards
FROM actors a
LEFT JOIN cards c ON c.assignee_id = a.id
GROUP BY a.id, a.display_name, a.role, a.is_admin
ORDER BY a.role, assigned_cards DESC, a.id;

-- 4) Comments per card.
-- Uses COUNT(cm.id) (not COUNT(*)) so LEFT JOIN does not count "no comment" rows as 1.
SELECT
  c.id          AS card_id,
  c.title       AS card_title,
  c.stage,
  COUNT(cm.id)  AS comment_count,
  MAX(cm.created_at) AS last_comment_at
FROM cards c
LEFT JOIN comments cm ON cm.card_id = c.id
GROUP BY c.id, c.title, c.stage
ORDER BY comment_count DESC, c.updated_at DESC, c.id;

-- 5) PRD breakdown progress (total vs done + completion % per PRD).
SELECT
  p.id          AS prd_id,
  p.title       AS prd_title,
  p.created_at  AS prd_created_at,
  COUNT(c.id)   AS total_cards,
  COUNT(c.id) FILTER (WHERE c.stage = 'done') AS done_cards,
  COUNT(c.id) FILTER (WHERE c.stage <> 'done') AS open_cards,
  ROUND(
    100.0 * COUNT(c.id) FILTER (WHERE c.stage = 'done') / NULLIF(COUNT(c.id), 0),
    2
  ) AS completion_pct
FROM prds p
LEFT JOIN cards c ON c.prd_id = p.id
GROUP BY p.id, p.title, p.created_at
ORDER BY completion_pct DESC NULLS LAST, total_cards DESC, p.created_at DESC;

-- 6) Recent audit trail (audit_log joined with actors and cards), newest first.
-- subject_id may refer to a card/PRD/etc.; card join is best-effort by matching card id.
SELECT
  al.id          AS audit_id,
  al.created_at,
  al.event,
  al.actor_id,
  COALESCE(a.display_name, al.actor_id, 'system') AS actor_name,
  al.subject_id,
  c.title        AS card_title,
  c.stage        AS card_stage,
  al.details
FROM audit_log al
LEFT JOIN actors a ON a.id = al.actor_id
LEFT JOIN cards  c ON c.id = al.subject_id
ORDER BY al.created_at DESC, al.id DESC
LIMIT 100;

-- 7) Invite links status (token hash prefix only; proves no plaintext tokens are stored).
SELECT
  i.id,
  left(i.token_hash, 12) AS token_hash_prefix,
  i.role,
  i.is_admin,
  i.created_by,
  creator.display_name AS created_by_name,
  i.created_at,
  i.expires_at,
  i.used_at,
  i.used_by,
  used.display_name AS used_by_name,
  CASE
    WHEN i.used_at IS NOT NULL THEN 'used'
    WHEN i.expires_at < now()  THEN 'expired'
    ELSE 'active'
  END AS status
FROM invites i
LEFT JOIN actors creator ON creator.id = i.created_by
LEFT JOIN actors used    ON used.id = i.used_by
ORDER BY i.created_at DESC, i.id;

-- 8) Schema health check: active constraints and indexes on public tables (pg_constraint + pg_indexes).
SELECT
  'constraint'::text AS kind,
  c.conrelid::regclass::text AS table_name,
  c.conname AS object_name,
  CASE c.contype
    WHEN 'p' THEN 'PRIMARY KEY'
    WHEN 'f' THEN 'FOREIGN KEY'
    WHEN 'u' THEN 'UNIQUE'
    WHEN 'c' THEN 'CHECK'
    ELSE c.contype::text
  END AS object_type,
  pg_get_constraintdef(c.oid) AS definition
FROM pg_constraint c
JOIN pg_namespace n ON n.oid = c.connamespace
WHERE n.nspname = 'public'
  AND c.conrelid::regclass::text IN (
    'boards','actors','users','prds','cards','comments','runs','labels','card_labels','invites','audit_log'
  )

UNION ALL

SELECT
  'index'::text AS kind,
  i.tablename AS table_name,
  i.indexname AS object_name,
  'INDEX'::text AS object_type,
  i.indexdef AS definition
FROM pg_indexes i
WHERE i.schemaname = 'public'
  AND i.tablename IN (
    'boards','actors','users','prds','cards','comments','runs','labels','card_labels','invites','audit_log'
  )
ORDER BY kind, table_name, object_type, object_name;
