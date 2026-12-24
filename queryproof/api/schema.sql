create table if not exists users (
  id            uuid primary key default gen_random_uuid(),
  email         text not null unique check (email = lower(email)),
  password_hash text not null,
  role          text not null default 'viewer' check (role in ('viewer', 'developer', 'admin')),
  created_at    timestamptz not null default now()
);

create table if not exists queries (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references users (id) on delete cascade,
  kind        text not null check (kind in ('sql', 'question')),
  text        text not null,
  status      text not null default 'queued'
              check (status in ('queued', 'running', 'done', 'failed')),
  result      jsonb,
  error       text,
  created_at  timestamptz not null default now(),
  started_at  timestamptz,
  finished_at timestamptz
);

create index if not exists queries_by_user on queries (user_id, created_at desc);
create index if not exists queries_waiting on queries (created_at)
  where status in ('queued', 'running');
