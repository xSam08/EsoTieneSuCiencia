-- Application data lives exclusively in cp_app.production.
-- All stored paths use project-relative POSIX syntax, never host absolute paths.
CREATE TABLE production.media_files (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    storage_path text NOT NULL UNIQUE CHECK (
        storage_path ~ '^(assets|episodes|outputs)/[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*$'
    ),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    size_bytes bigint NOT NULL CHECK (size_bytes >= 0),
    media_type text NOT NULL CHECK (btrim(media_type) <> ''),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX media_files_sha256_idx ON production.media_files(sha256);

CREATE TABLE production.assets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    name text NOT NULL CHECK (btrim(name) <> ''),
    kind text NOT NULL CHECK (kind IN ('model', 'character', 'material', 'texture', 'sound', 'music', 'rig', 'animation', 'environment', 'other')),
    description text NOT NULL DEFAULT '',
    tags text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    archived_at timestamptz
);
CREATE INDEX assets_kind_idx ON production.assets(kind) WHERE archived_at IS NULL;
CREATE INDEX assets_tags_idx ON production.assets USING gin(tags);

CREATE TABLE production.asset_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asset_id bigint NOT NULL REFERENCES production.assets(id),
    version integer NOT NULL CHECK (version > 0),
    file_id bigint NOT NULL REFERENCES production.media_files(id),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'ready', 'retired')),
    -- Optional Blender library selector; one .blend may contain many reusable assets.
    blender_datablock_type text,
    blender_datablock_name text,
    metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metadata) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (asset_id, version),
    CHECK (
        (blender_datablock_type IS NULL AND blender_datablock_name IS NULL)
        OR (blender_datablock_type IS NOT NULL AND blender_datablock_type IN ('object', 'collection', 'material', 'node_group', 'action', 'world')
            AND blender_datablock_name IS NOT NULL AND btrim(blender_datablock_name) <> '')
    )
);
CREATE INDEX asset_versions_file_idx ON production.asset_versions(file_id);
CREATE INDEX asset_versions_ready_idx ON production.asset_versions(asset_id, version DESC) WHERE status = 'ready';

-- Additional textures, linked Blender libraries, preview files, etc.
CREATE TABLE production.asset_version_files (
    asset_version_id bigint NOT NULL REFERENCES production.asset_versions(id),
    file_id bigint NOT NULL REFERENCES production.media_files(id),
    purpose text NOT NULL CHECK (btrim(purpose) <> ''),
    PRIMARY KEY (asset_version_id, file_id, purpose)
);
CREATE INDEX asset_version_files_file_idx ON production.asset_version_files(file_id);

CREATE VIEW production.available_assets AS
SELECT a.id AS asset_id, a.slug, a.name, a.kind, a.description, a.tags,
       v.id AS asset_version_id, v.version, f.storage_path, f.sha256,
       f.media_type, v.blender_datablock_type, v.blender_datablock_name, v.metadata
FROM production.assets a
JOIN LATERAL (
    SELECT * FROM production.asset_versions av
    WHERE av.asset_id = a.id AND av.status = 'ready'
    ORDER BY av.version DESC LIMIT 1
) v ON true
JOIN production.media_files f ON f.id = v.file_id
WHERE a.archived_at IS NULL;

CREATE TABLE production.episodes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text NOT NULL UNIQUE CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title text NOT NULL CHECK (btrim(title) <> ''),
    premise text NOT NULL DEFAULT '',
    language_code text NOT NULL DEFAULT 'es-CO',
    status text NOT NULL DEFAULT 'idea' CHECK (status IN (
        'idea', 'research', 'scripting', 'planning', 'production',
        'review', 'approved', 'published', 'failed', 'archived'
    )),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX episodes_status_idx ON production.episodes(status);

CREATE TABLE production.episode_status_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    episode_id bigint NOT NULL REFERENCES production.episodes(id),
    previous_status text,
    new_status text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX episode_status_history_episode_idx ON production.episode_status_history(episode_id, id);

CREATE FUNCTION production.touch_episode() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;
CREATE TRIGGER episodes_touch BEFORE UPDATE ON production.episodes
FOR EACH ROW EXECUTE FUNCTION production.touch_episode();

CREATE FUNCTION production.record_episode_status() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO production.episode_status_history(episode_id, previous_status, new_status)
        VALUES (NEW.id, NULL, NEW.status);
    ELSIF OLD.status IS DISTINCT FROM NEW.status THEN
        INSERT INTO production.episode_status_history(episode_id, previous_status, new_status)
        VALUES (NEW.id, OLD.status, NEW.status);
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER episodes_status_history AFTER INSERT OR UPDATE ON production.episodes
FOR EACH ROW EXECUTE FUNCTION production.record_episode_status();

CREATE TABLE production.scripts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    episode_id bigint NOT NULL REFERENCES production.episodes(id),
    version integer NOT NULL CHECK (version > 0),
    body text NOT NULL CHECK (btrim(body) <> ''),
    status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'superseded')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (episode_id, version)
);
CREATE UNIQUE INDEX scripts_one_approved_idx ON production.scripts(episode_id) WHERE status = 'approved';

CREATE TABLE production.scenes (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    script_id bigint NOT NULL REFERENCES production.scripts(id),
    position integer NOT NULL CHECK (position > 0),
    narration text NOT NULL DEFAULT '',
    visual_direction text NOT NULL CHECK (btrim(visual_direction) <> ''),
    planned_duration_ms integer NOT NULL CHECK (planned_duration_ms > 0),
    scene_spec jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(scene_spec) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (script_id, position),
    UNIQUE (id, script_id)
);

CREATE TABLE production.scene_assets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scene_id bigint NOT NULL REFERENCES production.scenes(id),
    asset_version_id bigint NOT NULL REFERENCES production.asset_versions(id),
    instance_key text NOT NULL CHECK (btrim(instance_key) <> ''),
    instance_spec jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(instance_spec) = 'object'),
    UNIQUE (scene_id, instance_key)
);
CREATE INDEX scene_assets_version_idx ON production.scene_assets(asset_version_id);

CREATE TABLE production.voiceovers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scene_id bigint NOT NULL REFERENCES production.scenes(id),
    version integer NOT NULL CHECK (version > 0),
    file_id bigint NOT NULL REFERENCES production.media_files(id),
    provider text NOT NULL CHECK (btrim(provider) <> ''),
    voice_key text NOT NULL CHECK (btrim(voice_key) <> ''),
    spoken_text text NOT NULL,
    duration_ms integer NOT NULL CHECK (duration_ms > 0),
    settings jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(settings) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (scene_id, version)
);
CREATE INDEX voiceovers_file_idx ON production.voiceovers(file_id);

CREATE TABLE production.render_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    script_id bigint NOT NULL REFERENCES production.scripts(id),
    scene_id bigint,
    kind text NOT NULL CHECK (kind IN ('scene_render', 'episode_assembly')),
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    attempt integer NOT NULL DEFAULT 0 CHECK (attempt >= 0),
    max_attempts integer NOT NULL DEFAULT 3 CHECK (max_attempts > 0),
    request jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(request) = 'object'),
    error_message text,
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    FOREIGN KEY (scene_id, script_id) REFERENCES production.scenes(id, script_id),
    CHECK (attempt <= max_attempts),
    CHECK ((kind = 'scene_render' AND scene_id IS NOT NULL) OR (kind = 'episode_assembly' AND scene_id IS NULL))
);
CREATE INDEX render_jobs_queue_idx ON production.render_jobs(created_at, id) WHERE status = 'queued';
CREATE INDEX render_jobs_script_idx ON production.render_jobs(script_id);
CREATE INDEX render_jobs_scene_idx ON production.render_jobs(scene_id);

CREATE TABLE production.artifacts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint NOT NULL REFERENCES production.render_jobs(id),
    file_id bigint NOT NULL REFERENCES production.media_files(id),
    kind text NOT NULL CHECK (kind IN ('video', 'image', 'audio', 'subtitle', 'blend', 'log', 'other')),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (job_id, file_id, kind)
);
CREATE INDEX artifacts_file_idx ON production.artifacts(file_id);

CREATE TABLE production.publications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    artifact_id bigint NOT NULL REFERENCES production.artifacts(id),
    platform text NOT NULL CHECK (btrim(platform) <> ''),
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'published', 'failed')),
    external_id text,
    public_url text,
    published_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (artifact_id, platform),
    UNIQUE (platform, external_id),
    CHECK (status <> 'published' OR (published_at IS NOT NULL AND external_id IS NOT NULL))
);
