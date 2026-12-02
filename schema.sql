-- AI Lecture Assistant: database schema (PostgreSQL / Supabase)
-- Run this once in Supabase: SQL Editor -> New query -> paste -> Run

create table if not exists users (
    user_id     text primary key,              -- unique identifier (UUID, kept in the app URL)
    created_at  timestamptz not null default now()
);

create table if not exists lectures (
    lecture_id    bigint generated always as identity primary key,
    user_id       text not null references users(user_id),
    course_name   text not null,
    lecture_date  date not null default current_date,
    transcript    text not null,
    created_at    timestamptz not null default now()
);

create table if not exists notes (
    note_id     bigint generated always as identity primary key,
    lecture_id  bigint not null references lectures(lecture_id) on delete cascade,
    summary     text not null,
    key_points  text not null,                 -- one point per line
    glossary    text not null,                 -- "term: translation" per line
    created_at  timestamptz not null default now()
);

create table if not exists flashcards (
    card_id     bigint generated always as identity primary key,
    lecture_id  bigint not null references lectures(lecture_id) on delete cascade,
    question    text not null,
    answer      text not null
);

-- Tracking table 1: EVERY click / choice of the user
create table if not exists actions (
    action_id    bigint generated always as identity primary key,
    user_id      text not null references users(user_id),
    session_id   text not null,                -- one visit of the app (browser session)
    action_type  text not null,                -- open_app, navigate, upload_lecture, select_lecture,
                                               -- open_notes, close_notes, show_answer, hide_answer, ...
    target_id    bigint,                       -- lecture_id or card_id concerned (if any)
    details      text,                         -- extra info (page name, language, duration...)
    action_time  timestamptz not null default now()
);

-- Tracking table 2: time spent reading each lecture's notes
-- One row each time a user opens a lecture; last_seen_at is refreshed every 15 s while it stays open.
create table if not exists reading_time (
    reading_id    bigint generated always as identity primary key,
    user_id       text not null references users(user_id),
    session_id    text not null,
    lecture_id    bigint not null references lectures(lecture_id) on delete cascade,
    opened_at     timestamptz not null default now(),
    last_seen_at  timestamptz not null default now()
);

-- ===== Example tracking queries (slide 9c) =====

-- 1. Total time (minutes) each user spent on each lecture
-- select r.user_id, l.course_name, l.lecture_date,
--        round(extract(epoch from sum(r.last_seen_at - r.opened_at)) / 60, 1) as minutes
-- from reading_time r join lectures l on l.lecture_id = r.lecture_id
-- group by r.user_id, l.course_name, l.lecture_date
-- order by r.user_id, minutes desc;

-- 2. Number of clicks of each type, per user
-- select user_id, action_type, count(*) as nb
-- from actions group by user_id, action_type order by user_id, nb desc;

-- 3. Number of visits and actions per user per week
-- select user_id, date_trunc('week', action_time) as week,
--        count(distinct session_id) as nb_visits, count(*) as nb_actions
-- from actions group by user_id, week order by week, user_id;

-- 4. Full click history of one user, in order (replace the id)
-- select action_time, action_type, target_id, details
-- from actions where user_id = 'USER-ID-HERE' order by action_time;

-- 5. Users who generated notes but never opened them
-- select distinct a.user_id from actions a
-- where a.action_type = 'upload_lecture'
--   and not exists (select 1 from actions b
--                   where b.user_id = a.user_id and b.action_type = 'open_notes');
