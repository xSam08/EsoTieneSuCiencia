-- Creative selection only; commercial provider permission is not asserted.
CREATE TABLE production.voice_profiles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    profile_key text NOT NULL UNIQUE,
    provider text NOT NULL,
    voice_key text NOT NULL,
    language_code text NOT NULL,
    rate text NOT NULL CHECK (rate ~ '^[+-][0-9]+%$'),
    pitch text NOT NULL CHECK (pitch ~ '^[+-][0-9]+Hz$'),
    created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO production.voice_profiles(profile_key, provider, voice_key, language_code, rate, pitch)
VALUES ('lorenzo-v1', 'edge-tts', 'es-CL-LorenzoNeural', 'es-CO', '+17%', '-9Hz');
-- The owner accepted the audition containing this pronunciation, with Lorenzo.
INSERT INTO production.pronunciation_dictionary(language_code, written_text, spoken_text, provider, voice_key, status, notes, verified_at)
VALUES ('es-CO', 'clutch', 'cloch', 'edge-tts', 'es-CL-LorenzoNeural', 'verified',
        'Accepted Lorenzo audition, December 20 2026.', now())
ON CONFLICT DO NOTHING;
ALTER TABLE production.voiceovers ADD COLUMN voice_profile_id bigint REFERENCES production.voice_profiles(id);
