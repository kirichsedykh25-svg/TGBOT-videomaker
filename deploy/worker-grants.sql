-- Created once on the core with a random password, never a database owner.
-- Reapplied after migrations (including table replacement).
GRANT USAGE ON SCHEMA public TO cliply_worker;
GRANT SELECT, UPDATE ON jobs TO cliply_worker;
GRANT SELECT, UPDATE (settings, balance, videos_done) ON users TO cliply_worker;
GRANT SELECT (id, user_id, tokens, stars, rub) ON payments TO cliply_worker;
GRANT INSERT, SELECT ON activity_events, llm_calls TO cliply_worker;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO cliply_worker;
