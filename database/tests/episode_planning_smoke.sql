-- Rollback-only test for the planning contract. No actual episode is created.
BEGIN;
DO $$
DECLARE
    e1 bigint;
    e2 bigint;
    s1 bigint;
    source1 bigint;
    source2 bigint;
    sc bigint;
    test_slug text := 'planning-smoke-' || txid_current()::text;
BEGIN
    INSERT INTO production.episodes(slug, title)
    VALUES (test_slug || '-a', 'Synthetic episode A') RETURNING id INTO e1;
    INSERT INTO production.episodes(slug, title)
    VALUES (test_slug || '-b', 'Synthetic episode B') RETURNING id INTO e2;
    INSERT INTO production.research_sources(episode_id, title, source_url, status, checked_at)
    VALUES (e1, 'Synthetic source', 'https://example.invalid/a', 'verified', now())
    RETURNING id INTO source1;
    INSERT INTO production.research_sources(episode_id, title, source_url)
    VALUES (e2, 'Unrelated source', 'https://example.invalid/b') RETURNING id INTO source2;
    INSERT INTO production.scripts(episode_id, version, body)
    VALUES (e1, 1, 'Synthetic script') RETURNING id INTO s1;
    INSERT INTO production.script_sources(script_id, source_id, episode_id, claim_note)
    VALUES (s1, source1, e1, 'Synthetic claim');
    BEGIN
        INSERT INTO production.script_sources(script_id, source_id, episode_id, claim_note)
        VALUES (s1, source2, e1, 'Incorrect episode');
        RAISE EXCEPTION 'Cross-episode source must not be accepted';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
    INSERT INTO production.scenes(script_id, position, subtitle_text, spoken_text,
                                  visual_direction, render_mode, planned_duration_ms)
    VALUES (s1, 1, 'El clutch', 'El cloch', 'Synthetic animation', 'motion_2_5d', 4000)
    RETURNING id INTO sc;
    IF NOT EXISTS (
        SELECT 1 FROM production.scenes WHERE id = sc AND subtitle_text = 'El clutch'
        AND spoken_text = 'El cloch' AND render_mode = 'motion_2_5d'
    ) THEN RAISE EXCEPTION 'Spoken text and canonical subtitles were not preserved';
    END IF;
    BEGIN
        UPDATE production.scenes SET render_mode = 'unknown' WHERE id = sc;
        RAISE EXCEPTION 'Unknown rendering mode must not be accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
    INSERT INTO production.script_reviews(script_id, reviewer, decision, checklist)
    VALUES (s1, 'Synthetic reviewer', 'changes_requested', '{"technical_accuracy": false}');
    INSERT INTO production.pronunciation_dictionary(language_code, written_text, spoken_text)
    VALUES ('es-CO', test_slug, 'synthetic');
    IF NOT EXISTS (
        SELECT 1 FROM production.pronunciation_dictionary
        WHERE language_code = 'es-CO' AND written_text = test_slug AND status = 'draft'
    ) THEN RAISE EXCEPTION 'New pronunciation must default to draft';
    END IF;
    BEGIN
        INSERT INTO production.pronunciation_dictionary(language_code, written_text, spoken_text)
        VALUES ('es-CO', upper(test_slug), 'duplicate');
        RAISE EXCEPTION 'Case-insensitive duplicate dictionary entry must not be accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    RAISE NOTICE 'Episode planning database smoke test passed';
END;
$$;
ROLLBACK;
