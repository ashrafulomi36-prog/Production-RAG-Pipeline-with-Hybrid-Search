-- Chat history for RAGFlow. Run once in the Supabase SQL editor (or `supabase db push`).
-- The browser talks to these tables directly with the signed-in user's token, so
-- Row Level Security is the only thing separating one user's chats from another's.

create table if not exists public.conversations (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null default auth.uid() references auth.users (id) on delete cascade,
  title       text not null default 'New chat' check (char_length(title) between 1 and 120),
  pinned      boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists public.chat_turns (
  id               uuid primary key default gen_random_uuid(),
  conversation_id  uuid not null references public.conversations (id) on delete cascade,
  user_id          uuid not null default auth.uid() references auth.users (id) on delete cascade,
  question         text not null check (char_length(question) between 1 and 2000),
  response         jsonb not null,
  created_at       timestamptz not null default now()
);

create index if not exists conversations_user_recent on public.conversations (user_id, pinned desc, updated_at desc);
create index if not exists chat_turns_conversation on public.chat_turns (conversation_id, created_at);

alter table public.conversations enable row level security;
alter table public.chat_turns    enable row level security;

-- A user sees and changes only their own rows.
drop policy if exists conversations_owner on public.conversations;
create policy conversations_owner on public.conversations
  for all to authenticated
  using (user_id = (select auth.uid()))
  with check (user_id = (select auth.uid()));

-- A turn must belong to the user AND sit in one of the user's own conversations,
-- so nobody can write into someone else's chat by guessing its id.
drop policy if exists chat_turns_owner on public.chat_turns;
create policy chat_turns_owner on public.chat_turns
  for all to authenticated
  using (user_id = (select auth.uid()))
  with check (
    user_id = (select auth.uid())
    and exists (
      select 1 from public.conversations c
      where c.id = conversation_id and c.user_id = (select auth.uid())
    )
  );

-- Keep the "last active" time current so recent chats sort to the top.
create or replace function public.touch_conversation() returns trigger
language plpgsql security invoker set search_path = public as $$
begin
  update public.conversations set updated_at = now() where id = new.conversation_id;
  return new;
end $$;

drop trigger if exists chat_turns_touch on public.chat_turns;
create trigger chat_turns_touch after insert on public.chat_turns
  for each row execute function public.touch_conversation();

-- No access for anonymous visitors, and nothing beyond what the policies allow.
revoke all on public.conversations, public.chat_turns from anon;
grant select, insert, update, delete on public.conversations, public.chat_turns to authenticated;
