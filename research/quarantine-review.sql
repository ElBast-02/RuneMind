-- Run only on the historical database. This query returns counts, never account data.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '15s';
DO $$
BEGIN
  IF current_database() <> 'runemind_equipment_task5'
     OR (SELECT version_num FROM public.alembic_version) IS DISTINCT FROM '0007_reviewed_catalog'
  THEN RAISE EXCEPTION 'Unexpected database or revision'; END IF;
END $$;
WITH inventory AS (
  SELECT i.category, i.game_id, s.availability, i.stats,
    CASE WHEN i.category IN ('weapon','shield','catalyst','ammo') THEN 'weapon'
         WHEN i.category IN ('head','chest','arms','legs') THEN 'armor'
         WHEN i.category IN ('sorcery','incantation') THEN 'magic'
         WHEN i.category IN ('spirit_ash','consumable','flask','crystal_tear','reference') THEN 'goods'
         ELSE i.category END AS family
  FROM public.catalog_items i LEFT JOIN public.catalog_sources s ON s.revision=i.source_revision
)
SELECT family, category, availability, count(*) AS records,
       count(*) FILTER (WHERE stats::jsonb = '{}'::jsonb) AS empty_stats,
       count(DISTINCT game_id) AS distinct_ids
FROM inventory GROUP BY GROUPING SETS ((family, category, availability),(family)) ORDER BY family, category, availability;
ROLLBACK;
