// Pure helpers for the chat history. No imports, so they can be tested with `npm test`.

export type Bucket = "Today" | "Yesterday" | "Previous 7 days" | "Previous 30 days" | "Older";

const ORDER: Bucket[] = ["Today", "Yesterday", "Previous 7 days", "Previous 30 days", "Older"];

/** A chat title taken from its first question: one line, cut at a word, at most 60 characters. */
export function makeTitle(question: string): string {
  const flat = question.replace(/\s+/g, " ").trim();
  if (flat.length <= 60) return flat || "New chat";
  const cut = flat.slice(0, 60);
  const space = cut.lastIndexOf(" ");
  return `${(space > 30 ? cut.slice(0, space) : cut).trimEnd()}…`;
}

function startOfDay(date: Date): number {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
}

export function bucketOf(updatedAt: string, now: Date = new Date()): Bucket {
  const days = Math.round((startOfDay(now) - startOfDay(new Date(updatedAt))) / 86_400_000);
  if (days <= 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days <= 7) return "Previous 7 days";
  if (days <= 30) return "Previous 30 days";
  return "Older";
}

/** Chats grouped like ChatGPT's sidebar, newest first, empty groups left out. */
export function groupByRecency<T extends { updated_at: string }>(
  items: T[],
  now: Date = new Date(),
): { label: Bucket; items: T[] }[] {
  const groups = new Map<Bucket, T[]>();
  for (const item of [...items].sort((a, b) => b.updated_at.localeCompare(a.updated_at))) {
    const bucket = bucketOf(item.updated_at, now);
    groups.set(bucket, [...(groups.get(bucket) ?? []), item]);
  }
  return ORDER.filter((label) => groups.has(label)).map((label) => ({ label, items: groups.get(label)! }));
}

/** Case-insensitive title filter. */
export function filterByTitle<T extends { title: string }>(items: T[], text: string): T[] {
  const needle = text.trim().toLowerCase();
  return needle ? items.filter((item) => item.title.toLowerCase().includes(needle)) : items;
}
