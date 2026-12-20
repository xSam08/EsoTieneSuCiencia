-- Owner-approved local voice states; files stay outside Git and PostgreSQL.
INSERT INTO production.voice_profiles(profile_key, provider, voice_key, language_code, rate, pitch)
VALUES ('samuel-energetico-v1', 'pocket-tts', 'samuel-energetico-v1', 'es-CO', '+0%', '+0Hz'),
       ('samuel-conversacional-v1', 'pocket-tts', 'samuel-conversacional-v1', 'es-CO', '+0%', '+0Hz');
