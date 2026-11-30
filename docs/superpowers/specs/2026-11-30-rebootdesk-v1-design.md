# RebootDesk V1 Design

Date: 30 November 2026. Camp: Reboot Camp 2026, 3 to 6 December, National Stadium, Surulere.

## Intent

RebootDesk is a private tool for Reboot Camp info desk team members (70 to 100 people serving about
12,000 attendees). It exists to stop three things going wrong at the desk:

1. A team member guesses an answer because checking the FAQ is slow.
2. A question nobody could answer is written on paper and lost.
3. A found item is not logged, or is released with no record of who took it.

V1 is pitched to the general team lead. If approved, the same version goes live to the whole team on
Thursday 3 December, so V1 is built on its real foundations and is not a throwaway demo.

## Who uses it

- **Team members** (no passcode for now; the unit has yet to decide whether to add a shared team
  passcode, and it can be switched on without a code change): ask Ezra, show links and QR codes to attendees, read
  announcements, log questions, open the Lost and Found form.
- **Leads and online desk members** (a separate admin passcode): answer logged questions, edit what
  Ezra knows, manage links and announcements.

Attendees never use it.

## Goals

- Ezra answers a team member's question from the camp knowledge base in a few seconds, shows the
  source of every answer, and says "I'm not sure" when the answer is not there.
- A question Ezra cannot answer is logged in a form, shows on the admin dashboard, and once answered
  is visible to the member who logged it and known to Ezra from then on.
- Links carry over from the CCI Ajah Info Desk unchanged: QR code to show, link to copy.
- Leads post announcements the whole team sees; Ezra knows them too.
- Works on a phone first, and on a laptop.

## Non-goals for V1

- Lost and Found search and collection records on real data. The sheet is not yet shared with the
  app. V1 opens the existing Google Form and records sheet, and shows search and "record collection"
  working on clearly labelled example items, so the lead can see how it will work.
- Scenario and code-of-conduct guidance in Ezra (lost child, missing person, unhappy attendee). The
  text has not been supplied.
- Any WhatsApp integration. Members message on WhatsApp themselves.
- Shift scheduling, per-person accounts, vector search, uploaded QR images, the sliding banner.
- AWS. A later version may move there.

## Anti-goals

- Ezra inventing an answer, a phone number or a web address.
- Any personal phone number, team-only link, passcode or key in the public repository.
- A team member locked out or kept waiting at the desk because the backend was asleep or a free AI
  limit ran out.

## Approaches considered

1. **Reuse the Ajah stack unchanged (Google Sheet as the store).** Least new code. Rejected: the
   owner does not want the knowledge base in a sheet, saves are slow, and Google's per-minute request
   limits are a risk with 80 people logging at once.
2. **Vector database for the knowledge base.** Rejected for V1: the knowledge base is about 5,500
   words, which a paid model reads whole on every question. Retrieval would add a step that can fetch
   the wrong passage, plus an embedding service to run.
3. **Postgres on Supabase, whole knowledge base sent with each question (chosen).** One store for
   knowledge, questions, links and announcements. pgvector is available in the same database if the
   knowledge base grows several times over.

## Decided

- **Look:** the published mock-ups are the reference (`docs/mockups/index.html` for the team page,
  `docs/mockups/admin.html` for admin; kept out of the repository). Team page: the Ajah Info Desk
  page with tabs Links, Announcements, Questions, Lost & Found, Ezra hovering bottom-right, moving
  announcements bar, no sliding banner. Admin: the Ajah dashboard layout in the same dark and red
  colours, with sections Questions, Ezra's Knowledge, Links & QR Codes, Announcements.
- **Hosting:** Next.js on Vercel; FastAPI on Render's paid always-on plan; Supabase Postgres in the
  same region as Render.
- **AI:** a paid main model, a paid backup on a second provider, then plain keyword matching. The
  model is chosen by a small test on real FAQ questions.
- **Ezra's input per question:** the whole knowledge base, all visible announcements, the link list,
  the last three exchanges of the chat, and the question.
- **Sources:** every Ezra answer lists the entries it used. Tapping a source shows the entry word for
  word. An answer with no source is treated as "not sure" and offers a "Log this question" button
  that carries the question into the form. The one exception: well-known public information about
  CCI in general (the kind on joincci.org) may be answered without a camp source, and is labelled
  "Public knowledge about CCI, not from the camp documents". It never covers camp times, places,
  people or phone numbers.
- **Speed:** the backend keeps the knowledge base in memory and reloads it only when an admin saves.
- **Questions form fields:** your name, your desk, the attendee's question, how the attendee gets the
  answer (I will message them on WhatsApp / They will come back to the desk / No follow-up needed),
  attendee's name and number (optional).
- **Desks:** Central Information Desk, Lost and Found, Lagos Region, South West Region, South South
  Region, Northern Region, Europe Region, United States and Canada Region, Australia Region, Online
  Information Desk.
- **"Log a question" is also a link tile**, so it comes up in link search.
- **Answering:** the admin answer box has a ticked "Teach Ezra this answer" option.
- **No limit on Ezra questions per person.** The AI provider's spend limit is the guard.

## Builder's calls (not yet confirmed by the owner)

- Sign-in uses a token kept in the browser and sent with each request, not a cross-site cookie.
  iPhone Safari blocks cookies between two different sites, and the site and backend are on
  different domains.
- A member's name is asked for in the question form, not at sign-in; the phone remembers it.
  "My questions" is matched on that name.
- While there is no team passcode, anyone who has the web address can open the team page and ask
  Ezra for the contact numbers in the knowledge base. The owner has been told.
- Tokens last 7 days, long enough to cover the camp.
- Seed data (knowledge entries and links) is loaded from files kept outside the repository.
- The backend can run with an in-memory store (`DATABASE_URL=memory`) for tests and local preview.

## Left to the builder

File layout, SQL, exact prompt wording, and CSS, within the mock-ups and the rules above.
