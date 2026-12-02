-- AI Lecture Assistant: database schema (PostgreSQL / Supabase)
-- Run this once in Supabase: SQL Editor -> New query -> paste -> Run

create table if not exists users (
    user_id     text primary key,              -- unique identifier (UUID)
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

-- Tracking table: one row per user action in the app
create table if not exists actions (
    action_id    bigint generated always as identity primary key,
    user_id      text not null references users(user_id),
    action_type  text not null,                -- open_app, upload_lecture, view_notes, flip_card
    target_id    bigint,                       -- lecture_id or card_id concerned (if any)
    action_time  timestamptz not null default now()
);

-- Example tracking queries (for slide 9c)

-- 1. How many times did each user open their notes?
-- select user_id, count(*) as nb_views
-- from actions where action_type = 'view_notes'
-- group by user_id order by nb_views desc;

-- 2. Number of actions per user per week
-- select user_id, date_trunc('week', action_time) as week, count(*) as nb_actions
-- from actions group by user_id, week order by week, user_id;

-- 3. Users who uploaded a lecture but never opened the notes
-- select distinct a.user_id from actions a
-- where a.action_type = 'upload_lecture'
--   and not exists (select 1 from actions b
--                   where b.user_id = a.user_id and b.action_type = 'view_notes');
