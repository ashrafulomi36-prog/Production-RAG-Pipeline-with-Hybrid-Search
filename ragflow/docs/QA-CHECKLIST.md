# Manual QA checklist

The interface was built and type-checked but never opened in a real browser by its author's tooling. Walk through this on desktop (1440 px), laptop (1024), tablet (768) and phone (375), in dark and light themes, before sharing the site. Note failures in an issue.

**Landing (`/`)**
- [ ] Hero loads, both buttons work, animation is calm and stops with "reduce motion" enabled in the OS.
- [ ] Pipeline stages are clickable and the detail text changes; keyboard Tab and Enter work.
- [ ] No horizontal scrolling at 375 px.

**Auth**
- [ ] Register shows "check your email" (if confirmation is on); sign in lands on the dashboard; wrong password shows an error; sign out returns you to sign in; opening `/dashboard` signed out redirects.

**Workspace**
- [ ] Dashboard: quick upload works, recent list updates, status dots change from Preparing to Searchable.
- [ ] Documents: drag and drop, progress, too-large file message, scanned-PDF failure message, filter, preview opens the PDF, delete asks for confirmation.
- [ ] Chat: suggested questions, loading stages, answer with numbered citation buttons, clicking one opens the right page with the passage shown, copy button, "Not found" badge for an unanswerable question, scope chips narrow the answer.
- [ ] Search: results with page chips, highlighted terms, "Technical details" toggle, Open source.
- [ ] Bengali input and output display correctly (`dir="auto"`), including in citations.
- [ ] Two accounts: neither sees the other's documents.

**Demo (`/demo`, signed out)**
- [ ] Four sample cards, suggested questions per document, answers and citations work, preview opens, limits give a readable error after many questions.

**Accessibility**
- [ ] Everything reachable and operable by keyboard; focus rings visible; screen reader names on icon buttons; text readable in both themes.
