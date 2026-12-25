-- Vector search for RAGFlow. The API also does this on its first request;
-- running it here first just makes any permission problem show up early.
create extension if not exists vector with schema extensions;
