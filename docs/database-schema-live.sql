-- Canonical PostgreSQL schema at 0013_character_runes, verified 2026-12-22. Reference only.
-- Written with pg_dump 16 from a test database whose structure checksums match the live one.
--
-- PostgreSQL database dump
--


SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: active_characters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.active_characters (
    user_id integer NOT NULL,
    character_id integer NOT NULL
);


--
-- Name: activity_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.activity_events (
    id integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    actor_id integer,
    subject_id integer,
    event_type character varying(40) NOT NULL,
    resource_type character varying(20) NOT NULL,
    resource_id integer,
    success boolean NOT NULL
);


--
-- Name: activity_events_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.activity_events_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: activity_events_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.activity_events_id_seq OWNED BY public.activity_events.id;


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: auth_rate_limits; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.auth_rate_limits (
    key character varying(64) NOT NULL,
    expires_at bigint NOT NULL,
    count integer NOT NULL
);


--
-- Name: boss_assessment_parts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.boss_assessment_parts (
    assessment_id integer NOT NULL,
    "position" smallint NOT NULL,
    name character varying(40) NOT NULL,
    points smallint,
    maximum smallint NOT NULL,
    reason text NOT NULL,
    CONSTRAINT ck_assessment_part_points CHECK (((points >= 0) AND (points <= maximum)))
);


--
-- Name: boss_assessments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.boss_assessments (
    id integer NOT NULL,
    character_id integer NOT NULL,
    boss_id integer NOT NULL,
    build_id integer,
    build_name character varying(80) NOT NULL,
    character_level integer,
    rating character varying(20) NOT NULL,
    score smallint NOT NULL,
    method character varying(20) NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT ck_assessment_rating CHECK (((rating)::text = ANY ((ARRAY['Underprepared'::character varying, 'Reasonably Prepared'::character varying, 'Well Prepared'::character varying])::text[]))),
    CONSTRAINT ck_assessment_score CHECK (((score >= 0) AND (score <= 100)))
);


--
-- Name: boss_assessments_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.boss_assessments_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: boss_assessments_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.boss_assessments_id_seq OWNED BY public.boss_assessments.id;


--
-- Name: boss_encounters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.boss_encounters (
    id integer NOT NULL,
    character_id integer NOT NULL,
    boss_id integer NOT NULL,
    attempts smallint NOT NULL,
    defeated boolean NOT NULL,
    fought_on date NOT NULL,
    note character varying(300),
    CONSTRAINT ck_encounter_attempts CHECK (((attempts >= 1) AND (attempts <= 999)))
);


--
-- Name: boss_encounters_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.boss_encounters_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: boss_encounters_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.boss_encounters_id_seq OWNED BY public.boss_encounters.id;


--
-- Name: builds; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.builds (
    id integer NOT NULL,
    character_id integer NOT NULL,
    "position" integer NOT NULL,
    name character varying(80) NOT NULL,
    focus character varying(80),
    CONSTRAINT ck_build_position CHECK ((("position" >= 1) AND ("position" <= 5)))
);


--
-- Name: builds_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.builds_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: builds_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.builds_id_seq OWNED BY public.builds.id;


--
-- Name: catalog_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_items (
    id integer NOT NULL,
    category character varying(24) NOT NULL,
    game_id integer NOT NULL,
    name character varying(180) NOT NULL,
    item_type character varying(60),
    reinforcement character varying(12),
    source_revision character varying(40) NOT NULL,
    stats json DEFAULT '{}'::json NOT NULL
);


--
-- Name: catalog_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.catalog_items_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: catalog_items_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.catalog_items_id_seq OWNED BY public.catalog_items.id;


--
-- Name: catalog_sources; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.catalog_sources (
    revision character varying(40) NOT NULL,
    url character varying(300) NOT NULL,
    digest character varying(64) NOT NULL,
    availability character varying(12) DEFAULT 'quarantined'::character varying NOT NULL,
    provenance json DEFAULT '{}'::json NOT NULL
);


--
-- Name: characters; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.characters (
    id integer NOT NULL,
    user_id integer NOT NULL,
    name character varying(100) NOT NULL,
    vigor integer NOT NULL,
    mind integer DEFAULT 10 NOT NULL,
    endurance integer DEFAULT 10 NOT NULL,
    strength integer NOT NULL,
    dexterity integer NOT NULL,
    intelligence integer DEFAULT 10 NOT NULL,
    faith integer DEFAULT 10 NOT NULL,
    arcane integer DEFAULT 10 NOT NULL,
    starting_class character varying(20),
    level integer,
    talisman_slots smallint,
    runes integer,
    CONSTRAINT ck_character_arcane_range CHECK (((arcane >= 1) AND (arcane <= 99))),
    CONSTRAINT ck_character_dexterity_range CHECK (((dexterity >= 1) AND (dexterity <= 99))),
    CONSTRAINT ck_character_endurance_range CHECK (((endurance >= 1) AND (endurance <= 99))),
    CONSTRAINT ck_character_faith_range CHECK (((faith >= 1) AND (faith <= 99))),
    CONSTRAINT ck_character_intelligence_range CHECK (((intelligence >= 1) AND (intelligence <= 99))),
    CONSTRAINT ck_character_mind_range CHECK (((mind >= 1) AND (mind <= 99))),
    CONSTRAINT ck_character_runes_range CHECK (((runes >= 0) AND (runes <= 999999999))),
    CONSTRAINT ck_character_strength_range CHECK (((strength >= 1) AND (strength <= 99))),
    CONSTRAINT ck_character_talisman_slots CHECK (((talisman_slots >= 1) AND (talisman_slots <= 4))),
    CONSTRAINT ck_character_vigor_range CHECK (((vigor >= 1) AND (vigor <= 99)))
);


--
-- Name: characters_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.characters_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: characters_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.characters_id_seq OWNED BY public.characters.id;


--
-- Name: equipment_assignments; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.equipment_assignments (
    build_id integer NOT NULL,
    slot character varying(24) NOT NULL,
    item_id integer NOT NULL,
    category character varying(24) NOT NULL,
    upgrade_level smallint,
    CONSTRAINT ck_assignment_upgrade CHECK (((upgrade_level >= 0) AND (upgrade_level <= 255)))
);


--
-- Name: equipment_slot_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.equipment_slot_categories (
    slot character varying(24) NOT NULL,
    category character varying(24) NOT NULL
);


--
-- Name: item_categories; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.item_categories (
    code character varying(24) NOT NULL,
    name character varying(40) NOT NULL
);


--
-- Name: login_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.login_sessions (
    digest character varying(64) NOT NULL,
    user_id integer NOT NULL,
    expires_at bigint NOT NULL
);


--
-- Name: password_resets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.password_resets (
    user_id integer NOT NULL,
    digest character varying(64) NOT NULL,
    expires_at bigint NOT NULL
);


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id integer NOT NULL,
    username character varying(50) NOT NULL,
    email character varying(120) NOT NULL,
    password_hash character varying(255) NOT NULL,
    verification_status character varying(8) DEFAULT 'pending'::character varying NOT NULL,
    role character varying(8) DEFAULT 'user'::character varying NOT NULL,
    session_version integer DEFAULT 0 NOT NULL,
    created_at timestamp with time zone,
    CONSTRAINT ck_users_role CHECK (((role)::text = ANY ((ARRAY['user'::character varying, 'admin'::character varying])::text[]))),
    CONSTRAINT ck_users_verification_status CHECK (((verification_status)::text = ANY ((ARRAY['legacy'::character varying, 'pending'::character varying, 'verified'::character varying])::text[])))
);


--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: verification_challenges; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.verification_challenges (
    user_id integer NOT NULL,
    digest character varying(64) NOT NULL,
    issued_at bigint NOT NULL,
    attempts integer NOT NULL
);


--
-- Name: activity_events id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events ALTER COLUMN id SET DEFAULT nextval('public.activity_events_id_seq'::regclass);


--
-- Name: boss_assessments id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessments ALTER COLUMN id SET DEFAULT nextval('public.boss_assessments_id_seq'::regclass);


--
-- Name: boss_encounters id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_encounters ALTER COLUMN id SET DEFAULT nextval('public.boss_encounters_id_seq'::regclass);


--
-- Name: builds id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.builds ALTER COLUMN id SET DEFAULT nextval('public.builds_id_seq'::regclass);


--
-- Name: catalog_items id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items ALTER COLUMN id SET DEFAULT nextval('public.catalog_items_id_seq'::regclass);


--
-- Name: characters id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.characters ALTER COLUMN id SET DEFAULT nextval('public.characters_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Name: active_characters active_characters_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_characters
    ADD CONSTRAINT active_characters_pkey PRIMARY KEY (user_id);


--
-- Name: activity_events activity_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events
    ADD CONSTRAINT activity_events_pkey PRIMARY KEY (id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: auth_rate_limits auth_rate_limits_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.auth_rate_limits
    ADD CONSTRAINT auth_rate_limits_pkey PRIMARY KEY (key);


--
-- Name: boss_assessment_parts boss_assessment_parts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessment_parts
    ADD CONSTRAINT boss_assessment_parts_pkey PRIMARY KEY (assessment_id, "position");


--
-- Name: boss_assessments boss_assessments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessments
    ADD CONSTRAINT boss_assessments_pkey PRIMARY KEY (id);


--
-- Name: boss_encounters boss_encounters_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_encounters
    ADD CONSTRAINT boss_encounters_pkey PRIMARY KEY (id);


--
-- Name: builds builds_character_id_position_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.builds
    ADD CONSTRAINT builds_character_id_position_key UNIQUE (character_id, "position");


--
-- Name: builds builds_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.builds
    ADD CONSTRAINT builds_pkey PRIMARY KEY (id);


--
-- Name: catalog_items catalog_items_category_game_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_category_game_id_key UNIQUE (category, game_id);


--
-- Name: catalog_items catalog_items_id_category_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_id_category_key UNIQUE (id, category);


--
-- Name: catalog_items catalog_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_pkey PRIMARY KEY (id);


--
-- Name: catalog_sources catalog_sources_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_sources
    ADD CONSTRAINT catalog_sources_pkey PRIMARY KEY (revision);


--
-- Name: characters characters_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.characters
    ADD CONSTRAINT characters_pkey PRIMARY KEY (id);


--
-- Name: equipment_assignments equipment_assignments_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_assignments
    ADD CONSTRAINT equipment_assignments_pkey PRIMARY KEY (build_id, slot);


--
-- Name: equipment_slot_categories equipment_slot_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_slot_categories
    ADD CONSTRAINT equipment_slot_categories_pkey PRIMARY KEY (slot, category);


--
-- Name: item_categories item_categories_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.item_categories
    ADD CONSTRAINT item_categories_pkey PRIMARY KEY (code);


--
-- Name: login_sessions login_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_sessions
    ADD CONSTRAINT login_sessions_pkey PRIMARY KEY (digest);


--
-- Name: password_resets password_resets_digest_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_resets
    ADD CONSTRAINT password_resets_digest_key UNIQUE (digest);


--
-- Name: password_resets password_resets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_resets
    ADD CONSTRAINT password_resets_pkey PRIMARY KEY (user_id);


--
-- Name: users users_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: users users_username_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);


--
-- Name: verification_challenges verification_challenges_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verification_challenges
    ADD CONSTRAINT verification_challenges_pkey PRIMARY KEY (user_id);


--
-- Name: ix_activity_events_subject_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_activity_events_subject_id ON public.activity_events USING btree (subject_id);


--
-- Name: ix_boss_assessments_history; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_boss_assessments_history ON public.boss_assessments USING btree (character_id, boss_id);


--
-- Name: ix_boss_encounters_progress; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_boss_encounters_progress ON public.boss_encounters USING btree (character_id, boss_id);


--
-- Name: ix_catalog_search; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_catalog_search ON public.catalog_items USING btree (category, name, id);


--
-- Name: ix_login_sessions_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_login_sessions_user_id ON public.login_sessions USING btree (user_id);


--
-- Name: uq_characters_id_user_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_characters_id_user_id ON public.characters USING btree (id, user_id);


--
-- Name: active_characters active_characters_character_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_characters
    ADD CONSTRAINT active_characters_character_id_fkey FOREIGN KEY (character_id) REFERENCES public.characters(id) ON DELETE CASCADE;


--
-- Name: active_characters active_characters_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_characters
    ADD CONSTRAINT active_characters_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: activity_events activity_events_actor_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events
    ADD CONSTRAINT activity_events_actor_id_fkey FOREIGN KEY (actor_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: activity_events activity_events_subject_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.activity_events
    ADD CONSTRAINT activity_events_subject_id_fkey FOREIGN KEY (subject_id) REFERENCES public.users(id) ON DELETE SET NULL;


--
-- Name: boss_assessment_parts boss_assessment_parts_assessment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessment_parts
    ADD CONSTRAINT boss_assessment_parts_assessment_id_fkey FOREIGN KEY (assessment_id) REFERENCES public.boss_assessments(id) ON DELETE CASCADE;


--
-- Name: boss_assessments boss_assessments_boss_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessments
    ADD CONSTRAINT boss_assessments_boss_id_fkey FOREIGN KEY (boss_id) REFERENCES public.catalog_items(id);


--
-- Name: boss_assessments boss_assessments_build_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessments
    ADD CONSTRAINT boss_assessments_build_id_fkey FOREIGN KEY (build_id) REFERENCES public.builds(id) ON DELETE SET NULL;


--
-- Name: boss_assessments boss_assessments_character_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_assessments
    ADD CONSTRAINT boss_assessments_character_id_fkey FOREIGN KEY (character_id) REFERENCES public.characters(id) ON DELETE CASCADE;


--
-- Name: boss_encounters boss_encounters_boss_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_encounters
    ADD CONSTRAINT boss_encounters_boss_id_fkey FOREIGN KEY (boss_id) REFERENCES public.catalog_items(id);


--
-- Name: boss_encounters boss_encounters_character_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.boss_encounters
    ADD CONSTRAINT boss_encounters_character_id_fkey FOREIGN KEY (character_id) REFERENCES public.characters(id) ON DELETE CASCADE;


--
-- Name: builds builds_character_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.builds
    ADD CONSTRAINT builds_character_id_fkey FOREIGN KEY (character_id) REFERENCES public.characters(id) ON DELETE CASCADE;


--
-- Name: catalog_items catalog_items_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_category_fkey FOREIGN KEY (category) REFERENCES public.item_categories(code);


--
-- Name: catalog_items catalog_items_source_revision_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.catalog_items
    ADD CONSTRAINT catalog_items_source_revision_fkey FOREIGN KEY (source_revision) REFERENCES public.catalog_sources(revision);


--
-- Name: characters characters_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.characters
    ADD CONSTRAINT characters_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: equipment_assignments equipment_assignments_build_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_assignments
    ADD CONSTRAINT equipment_assignments_build_id_fkey FOREIGN KEY (build_id) REFERENCES public.builds(id) ON DELETE CASCADE;


--
-- Name: equipment_assignments equipment_assignments_item_id_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_assignments
    ADD CONSTRAINT equipment_assignments_item_id_category_fkey FOREIGN KEY (item_id, category) REFERENCES public.catalog_items(id, category);


--
-- Name: equipment_assignments equipment_assignments_slot_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_assignments
    ADD CONSTRAINT equipment_assignments_slot_category_fkey FOREIGN KEY (slot, category) REFERENCES public.equipment_slot_categories(slot, category);


--
-- Name: equipment_slot_categories equipment_slot_categories_category_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.equipment_slot_categories
    ADD CONSTRAINT equipment_slot_categories_category_fkey FOREIGN KEY (category) REFERENCES public.item_categories(code);


--
-- Name: active_characters fk_active_character_owner; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.active_characters
    ADD CONSTRAINT fk_active_character_owner FOREIGN KEY (character_id, user_id) REFERENCES public.characters(id, user_id) ON DELETE CASCADE;


--
-- Name: login_sessions login_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_sessions
    ADD CONSTRAINT login_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: password_resets password_resets_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.password_resets
    ADD CONSTRAINT password_resets_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- Name: verification_challenges verification_challenges_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.verification_challenges
    ADD CONSTRAINT verification_challenges_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id) ON DELETE CASCADE;


--
-- PostgreSQL database dump complete
--
