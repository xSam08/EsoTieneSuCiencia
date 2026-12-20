-- Synthetic, rollback-only validation of the catalog and referential integrity.
BEGIN;
DO $$
DECLARE
    f bigint;
    a bigint;
    v1 bigint;
    v2 bigint;
    e bigint;
    s bigint;
    sc1 bigint;
    sc2 bigint;
    test_slug text := 'smoke-' || txid_current()::text;
BEGIN
    INSERT INTO production.media_files(storage_path, sha256, size_bytes, media_type)
    VALUES ('assets/library/' || test_slug || '/v001.blend', repeat('a', 64), 1, 'application/x-blender')
    RETURNING id INTO f;
    INSERT INTO production.assets(slug, name, kind, tags)
    VALUES (test_slug, 'Smoke test', 'model', ARRAY['motorcycle']) RETURNING id INTO a;
    INSERT INTO production.asset_versions(asset_id, version, file_id, status, blender_datablock_type, blender_datablock_name)
    VALUES (a, 1, f, 'ready', 'collection', 'Model') RETURNING id INTO v1;
    INSERT INTO production.asset_versions(asset_id, version, file_id, status)
    VALUES (a, 2, f, 'draft') RETURNING id INTO v2;

    IF NOT EXISTS (SELECT 1 FROM production.available_assets WHERE asset_id = a AND asset_version_id = v1) THEN
        RAISE EXCEPTION 'A draft revision must not replace a ready revision';
    END IF;
    INSERT INTO production.episodes(slug, title) VALUES (test_slug, 'Smoke test') RETURNING id INTO e;
    INSERT INTO production.scripts(episode_id, version, body) VALUES (e, 1, 'Test') RETURNING id INTO s;
    INSERT INTO production.scenes(script_id, position, visual_direction, planned_duration_ms)
    VALUES (s, 1, 'Test', 4000) RETURNING id INTO sc1;
    INSERT INTO production.scenes(script_id, position, visual_direction, planned_duration_ms)
    VALUES (s, 2, 'Test', 3500) RETURNING id INTO sc2;
    INSERT INTO production.scene_assets(scene_id, asset_version_id, instance_key)
    VALUES (sc1, v1, 'model'), (sc2, v1, 'model'), (sc2, v1, 'second-model');

    UPDATE production.asset_versions SET status = 'ready' WHERE id = v2;
    IF NOT EXISTS (SELECT 1 FROM production.available_assets WHERE asset_id = a AND asset_version_id = v2)
        OR (SELECT count(*) FROM production.scene_assets WHERE asset_version_id = v1) <> 3 THEN
        RAISE EXCEPTION 'New revisions must not rewrite previously pinned scene versions';
    END IF;
    UPDATE production.episodes SET status = 'planning' WHERE id = e;
    IF (SELECT count(*) FROM production.episode_status_history WHERE episode_id = e) <> 2 THEN
        RAISE EXCEPTION 'Episode status history not recorded';
    END IF;
    BEGIN
        INSERT INTO production.media_files(storage_path, sha256, size_bytes, media_type)
        VALUES ('assets/../forbidden.blend', repeat('b', 64), 1, 'application/x-blender');
        RAISE EXCEPTION 'Traversal path unexpectedly accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    RAISE NOTICE 'Production catalog smoke test passed';
END;
$$;
ROLLBACK;
