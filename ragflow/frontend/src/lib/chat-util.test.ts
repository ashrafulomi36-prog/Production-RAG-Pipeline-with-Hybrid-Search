import assert from "node:assert/strict";
import { test } from "node:test";
import { bucketOf, filterByTitle, groupByRecency, makeTitle } from "./chat-util.ts";

const now = new Date(2026, 11, 17, 15, 30); // 17 Dec 2026, afternoon
const at = (daysAgo: number, hour = 9) => new Date(2026, 11, 17 - daysAgo, hour).toISOString();

test("a title is one line, cut at a word, with an ellipsis only when cut", () => {
  assert.equal(makeTitle("  What is the\n RRF constant? "), "What is the RRF constant?");
  assert.equal(makeTitle(""), "New chat");
  const long = makeTitle("word ".repeat(40));
  assert.ok(long.endsWith("…") && long.length <= 61);
  assert.equal(makeTitle("x".repeat(100)).length, 61);
});

test("chats fall into calendar-day buckets, not 24-hour windows", () => {
  assert.equal(bucketOf(at(0, 0), now), "Today");
  assert.equal(bucketOf(at(1, 23), now), "Yesterday"); // late last night is still yesterday
  assert.equal(bucketOf(at(7), now), "Previous 7 days");
  assert.equal(bucketOf(at(8), now), "Previous 30 days");
  assert.equal(bucketOf(at(31), now), "Older");
});

test("groups come newest first and empty groups are left out", () => {
  const items = [
    { id: "old", updated_at: at(60) },
    { id: "new", updated_at: at(0, 14) },
    { id: "earlier", updated_at: at(0, 8) },
    { id: "week", updated_at: at(3) },
  ];
  const groups = groupByRecency(items, now);
  assert.deepEqual(groups.map((g) => g.label), ["Today", "Previous 7 days", "Older"]);
  assert.deepEqual(groups[0].items.map((i) => i.id), ["new", "earlier"]);
  assert.deepEqual(groupByRecency([], now), []);
});

test("the title filter ignores case and blank input", () => {
  const items = [{ title: "Refund policy" }, { title: "বাংলা প্রশ্ন" }, { title: "Chunk size" }];
  assert.equal(filterByTitle(items, "REFUND").length, 1);
  assert.equal(filterByTitle(items, "  ").length, 3);
  assert.equal(filterByTitle(items, "প্রশ্ন").length, 1);
});
