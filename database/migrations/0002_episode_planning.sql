-- Extend planning data without changing applied migrations or media files.
-- The original narration column was canonical display text; preserve it.
ALTER TABLE production.scenes RENAME COLUMN narration TO subtitle_text;
ALTER TABLE production.scenes
    ADD COLUMN spoken_text text NOT NULL DEFAULT '',
    ADD COLUMN render_mode text NOT NULL DEFAULT 'motion_2d'
        CHECK (render_mode IN ('motion_2d', 'motion_2_5d', 'blender_3d'));
UPDATE production.scenes SET spoken_text = subtitle_text WHERE subtitle_text <> '';

CREATE TABLE production.research_sources (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    episode_id bigint NOT NULL REFERENCES production.episodes(id),
    title text NOT NULL CHECK (btrim(title) <> ''),
    source_url text NOT NULL CHECK (source_url ~ '^https?://[^[:space:]]+$'),
    publisher text NOT NULL DEFAULT '',
    notes text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'verified', 'rejected')),
    checked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (episode_id, source_url),
    UNIQUE (id, episode_id),
    CHECK (status <> 'verified' OR checked_at IS NOT NULL)
);

-- The redundant episode_id is intentional: composite foreign keys prevent
-- accidentally attaching a research source from another episode.
ALTER TABLE production.scripts ADD CONSTRAINT scripts_id_episode_unique UNIQUE (id, episode_id);
CREATE TABLE production.script_sources (
    script_id bigint NOT NULL,
    source_id bigint NOT NULL,
    episode_id bigint NOT NULL,
    claim_note text NOT NULL CHECK (btrim(claim_note) <> ''),
    PRIMARY KEY (script_id, source_id),
    FOREIGN KEY (script_id, episode_id) REFERENCES production.scripts(id, episode_id),
    FOREIGN KEY (source_id, episode_id) REFERENCES production.research_sources(id, episode_id)
);
CREATE INDEX script_sources_source_idx ON production.script_sources(source_id, episode_id);

CREATE TABLE production.script_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    script_id bigint NOT NULL REFERENCES production.scripts(id),
    reviewer text NOT NULL CHECK (btrim(reviewer) <> ''),
    decision text NOT NULL CHECK (decision IN ('approved', 'changes_requested')),
    notes text NOT NULL DEFAULT '',
    checklist jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(checklist) = 'object'),
    reviewed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX script_reviews_script_idx ON production.script_reviews(script_id, id DESC);

CREATE TABLE production.pronunciation_dictionary (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    language_code text NOT NULL DEFAULT 'es-CO' CHECK (btrim(language_code) <> ''),
    written_text text NOT NULL CHECK (btrim(written_text) <> ''),
    spoken_text text NOT NULL CHECK (btrim(spoken_text) <> ''),
    provider text NOT NULL DEFAULT '',
    voice_key text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'verified', 'disabled')),
    notes text NOT NULL DEFAULT '',
    verified_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK (voice_key = '' OR provider <> ''),
    CHECK (status <> 'verified' OR verified_at IS NOT NULL)
);
CREATE UNIQUE INDEX pronunciation_dictionary_scope_idx ON production.pronunciation_dictionary
    (language_code, lower(written_text), provider, voice_key);

-- Editorial candidate, not a verified voice pronunciation. The narration
-- engine must test it with the selected voice before automatic application.
INSERT INTO production.pronunciation_dictionary(language_code, written_text, spoken_text, notes)
VALUES ('es-CO', 'clutch', 'cloch', 'Editorial pronunciation candidate; verify with the selected voice.');
