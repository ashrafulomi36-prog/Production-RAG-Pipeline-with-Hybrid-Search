# Chat history

Signed-in chats are saved in your Supabase project and listed in the sidebar: **Pinned** first, then
recent chats, with **View all** (grouped by Today, Yesterday, Previous 7 days...), a title filter, and
rename, pin and delete from each chat's `...` menu. Ctrl/Cmd+K searches chats, documents and actions.
The public demo does not save anything.

## Set it up once

1. In Supabase open **SQL Editor > New query**.
2. Paste the whole file `supabase/migrations/20261217000000_chat_history.sql` and press **Run**. It is safe to run twice.
3. Reload the app. Until this is done the sidebar says "Chat history is not set up yet" and chats still work, they are just not saved.

## What is stored

Two tables, `conversations` (title, pinned, times) and `chat_turns` (your question and the answer with its
citations, including the cited passage text). Nothing is stored for signed-out visitors.

## Who can read it

Only you. The browser reads the tables directly with your sign-in token, so **Row Level Security** is the only
barrier, and the policies allow a user to see and change only their own rows, and to add turns only to their own
chats. `backend/tests/test_chat_history_rls.py` runs the migration on a real PostgreSQL and checks that another
user can neither read, change, delete nor write into your chats, and that signed-out visitors have no access.
(That test is skipped unless `pgserver` and `psycopg2-binary` are installed.) The Supabase project owner and
anyone with its service key can still read the data.

## Deleting

Deleting a chat in the sidebar deletes its turns. Deleting your Supabase user deletes all of your chats.
