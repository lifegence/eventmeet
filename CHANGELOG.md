# Changelog

## 0.7.1 - 2026-12-08

### Added

- Seminar > Emails > **Send Recording**: email a personal viewing page to the seminar's confirmed registrants, with no
  form to fill in. Choose who: attended (joined online or checked in), did not attend, or all. Those who already
  received the recording are skipped unless "send again" is checked. Each sending is kept as a Seminar Recording
  Request (Delivery = Sent to Registrant, linked to the registration, with views), and the email text differs for
  attendees ("thank you for attending") and absentees. Staff endpoints `eventmeet.api.staff.recording_registrant_counts`
  and `send_recording_to_registrants` (Seminar Manager / System Manager).
- Seminar Recording Request: Delivery (Request Form / Sent to Registrant), Registration and Last Sent At.

### Fixed

- Emails meant to go out right after a guest's registration or recording request waited for the scheduler's queue
  flush (a few minutes): Frappe's `send_now` job checks the Email Queue permission of the user who enqueued it, which
  fails for Guest. They are now sent by `eventmeet.services.notifications.send_queued` (a background job, not
  whitelisted).
- Submitting the recording request form while signed in failed with a CSRF error (the page did not carry the token).

## 0.7.0 - 2026-12-08

### Added

- Recording access per seminar ("Website" > "Recording" > "Recording Access"): **Public** (the public feed carries the
  recording link, so a website can show a Watch button) or **Registration Required** (default; for unlisted videos).
  For Registration Required, the link is never published: visitors fill in the request form at
  `/seminar-recording?seminar=<name>` and receive a personal viewing page `/seminar-recording?token=<token>` by email
  (YouTube links are embedded with youtube-nocookie). Asking again resends the same page.
- Seminar Recording Request: who asked (name, company, email, optional department / job title, consent, opt-in),
  where they came from (UTM / referrer) and when they watched (views, first / last viewed). Listed under the
  seminar's Attendees. Created only from the request form.
- Guest endpoint `eventmeet.api.public.request_recording` (POST, rate-limited, honeypot).

### Changed

- Public seminar feed, archive items: `recording_access` is `public` (with `recording_url`) or `request` (with
  `request_url`, without the recording link).

## 0.6.0 - 2026-12-08

### Added

- Public seminar feed `GET /api/method/eventmeet.api.public.seminar_feed` (guest, read-only, rate-limited) for
  another website such as the company site. It returns the upcoming published seminars (as on `/seminars`, with
  page URL, whether registration is open and the seat label the display mode allows) and an archive of ended
  seminars whose recording is published. Nothing about registrants, hosts or join links is included. Cached for
  60 seconds and cleared when a seminar changes.
- Recording fields on the seminar ("Website" > "Recording"): Recording URL, Show Recording in the Archive and
  Recording Length.

## 0.5.3 - 2026-11-25

### Added

- Seat display mode for the seminar page: Exact (the number, as before), Threshold ("Seats available" until the
  seats left fall to a threshold, then "Only N seats left") and Hidden. Set in Seminar Settings, overridable per
  seminar and per ticket type. Templates receive only the number the mode allows (`t.remaining`) and a ready
  label (`t.label`).

## 0.5.2 - 2026-11-19

### Added

- External survey form per seminar ("Website" > "External Survey Form URL"): the survey request email and the
  registration status page link to it (e.g. Google Forms) instead of the built-in survey.
- The attendee email notes on the seminar form also say when the survey request is sent and where it links.

## 0.5.1 - 2026-11-19

### Fixed

- Seminar Feedback can no longer be created from the desk (the "+" in the seminar's Connections and "New" in
  the list opened an empty form, as every field is read-only). Answers come only from the survey link.

## 0.5.0 - 2026-11-19

### Added

- Registration form questions per seminar ("Tickets" > "Registration Form"): require the company, hide the
  phone number, ask for the department and job title, questions for the speakers, individual consultation
  and topics of interest (several can be chosen). Seminar Settings can require consent to the handling of
  personal information (with a privacy policy link; the time of consent is stored) and offer an optional,
  unchecked opt-in to further information. The seminar's Registrations tab shows consultation requests.
- Join information on a set day: with "Send Join Information At", registrants confirmed before that time
  receive the join URL and "How to Join" in a separate email at that time, and later registrants with their
  confirmation. Each registration records whether it was sent, so nobody receives it twice.
- Own join URL: an online seminar can send the same URL to every registrant instead of creating a Zoom
  session.
- Contact email (Seminar Settings or per seminar), shown on the registration page and in the emails.
- After registering, the page tells the registrant that the confirmation email was sent, when the join link
  follows and to check the spam folder.

- Operational notes on the seminar form: the "Online" tab explains how participants' microphone and camera are
  set (Zoom host settings, webinar, own join URL) and what saving sends to Zoom; "Attendee Emails" lists when
  each email is sent, computed from the seminar's times.

- Email design: the attendee emails share a card layout with a logo, an accent colour (buttons) and a footer,
  set in Seminar Settings > Email Design. Dates read "2026年11月30日（月）12:00〜13:00" in Japanese.
  "Emails > Preview" on a seminar shows each email for a sample registrant without sending anything.

### Changed

- Reminders are checked every 10 minutes instead of hourly, and a seminar can set its own "Send Reminder
  Hours Before" (e.g. 2 hours). The reminder includes "How to Join".
- Confirmation, join information, reminder and cancellation emails are sent from a background job right
  after the commit instead of waiting for the scheduler's email queue flush (up to a few minutes).
- Registrants confirmed after the reminder time do not receive the reminder minutes after the confirmation
  (online seminars: when the confirmation gave the join link).
- When a delayed Zoom registration succeeds, the registrant receives the join information instead of a second
  confirmation email.

## 0.4.0 - 2026-11-18

### Added

- Registration sources: the seminar pages remember the UTM parameters of the landing URL
  (`utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, `utm_content`) and the referring page for the
  browser tab, and the registration form sends them. They are stored in a new "Source" section of the
  Seminar Registration (filterable by source and campaign) and shown in the seminar's Registrations tab.
  Malformed values are dropped instead of blocking the registration.

## 0.3.0 - 2026-10-13

### Added

- Recurring internal meetings: "Series > Repeat..." creates the later meetings of a series (weekdays,
  weekly, every 2 weeks, monthly on the same date or the same weekday; up to 52 meetings, by count or
  end date), optionally sending the invitations. Each occurrence is a separate meeting with its own
  online meeting, invitations, attendance and minutes. "Update Following Meetings" copies a meeting's
  details to the later ones (each keeps its date) and "Cancel This and Following Meetings" cancels
  them, notifying invited attendees.
- Google Meet: Conferencing Settings > "Calendar for Organizers outside Workspace". Google Meet meetings
  of organizers outside the Workspace domains are created in that account's calendar and the organizer
  is invited as a guest; previously they were rejected. Changing the account affects only new meetings.
- Seminar form: registrations at a glance. Connections (registrations and feedback with counts),
  indicators (confirmed / capacity, pending payment, checked in) and a Registrations tab listing the
  attendees.
- Internal meetings: the invitation is emailed to the organizer too, including for Google Meet (Google
  does not email organizers about their own events). Conferencing Settings > "Send Invitations to the
  Organizer" (on by default) turns it off.

### Changed

- Google Meet invitations sent by email (the organizer copy, "Send to Selected Attendees") now carry an
  .ics with the Google event's UID, so calendars merge it with the Google Calendar event instead of
  adding a second one.

## 0.2.1 - 2026-10-06

- Website design: a **Custom** design. Custom CSS now applies only when Custom is selected (on top of
  the Standard design), so switching to another built-in design no longer mixes it with your CSS; the
  CSS is kept for when you switch back. Sites with the Standard design and Custom CSS are moved to
  Custom on migrate.
- Sample custom CSS and header / footer HTML in `examples/website-design`, with screenshots in the
  website design guide.

## 0.2.0 - 2026-10-06

### Added

- Website design for the public pages (`/seminars`, seminar pages, registration status, survey):
  - Seminar Settings > Website Design: four built-in designs (Standard, Corporate, Friendly, Minimal),
    Custom CSS with design tokens (CSS variables), sanitized Header HTML and Footer HTML;
  - template overrides from another app through the `eventmeet_website_templates` hook; the pages are
    split into blocks that can be overridden one by one;
  - an example theme app in `examples/eventmeet_theme_example` and a guide in `docs/en` / `docs/ja`.

### Fixed

- A seminar's banner image replaced the site logo in the navbar of its page.

Fixes found while verifying Zoom seminars against a live Zoom Pro account:

- Zoom: registrants are always sent a last name (the name is split on the first space, `-` if there is
  none). Zoom rejected registrants with "The parameter is required: last_name", so no personal join
  link was issued.
- A registration deadline left at its default (the start time) now moves with the start time;
  previously, moving the start later closed registration early.
- Zoom guide: current App Marketplace menus, report timing, and notes from the verification.

## 0.1.0 - 2026-10-06

First public release.

- Seminars (online, on-site, hybrid): program, speakers, venues, preparation tasks synced with ToDo,
  ticket types with per-ticket capacity, public pages at `/seminars`, registration with a bot trap and
  rate limit.
- Stripe Checkout for paid tickets, including asynchronous methods, Stripe invoices as receipts,
  refunds, reconciliation of missed webhooks and manual confirmation.
- Zoom: registration-based meetings and webinars created, updated and cancelled with the seminar; a
  personal join link per registrant; hosts allocated from a pool of licensed accounts; attendance
  import; AI Companion summaries for internal meetings.
- QR check-in, reminder emails and a feedback survey.
- Internal meetings: agenda, internal attendees and external guests, invitations (to everyone or to
  ticked attendees), minutes and action items synced with ToDo. Only the organizer (or a manager) can
  change the schedule, attendees and agenda or send invitations; other attendees edit the minutes
  and action items.
- Google Meet for internal meetings: event in the organizer's Google Calendar through domain-wide
  delegation, Google Calendar invitations, attendance import via the Meet REST API, and Gemini
  "Take notes for me" import.
- Japanese translation.
- Setup guides in English and Japanese (`docs/en`, `docs/ja`).
