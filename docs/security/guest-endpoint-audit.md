# Guest endpoint audit — eventmeet

Every `allow_guest=True` endpoint and every guest-reachable page, with its authorization,
input validation and rate limiting. Update this table whenever a guest path changes.

| Endpoint / page | Method | Authorization | Input validation | Rate limit |
|---|---|---|---|---|
| `eventmeet.api.public.register` | POST | Seminar must be published, `Open`, before `registration_closes_at`; capacity checked under a row lock on the Seminar | name/email/company/phone trimmed and length-limited, email validated, ticket must be an enabled ticket of the seminar, honeypot field `website`; optional `utm_*` / `referrer` are informational only: unknown keys ignored, markup and non-printable characters removed, truncated (140 / 500), referrer kept only if http(s); form answers (`department`, `job_title`, `interests`, `question`, `consultation_requested`, `marketing_opt_in`) are kept only for questions the seminar asks, trimmed and length-limited, topics limited to the seminar's options; `privacy_consent` required when the settings require it | 10 / 10 min / IP |
| `eventmeet.api.public.submit_feedback` | POST | 40-char random `access_token` of a **Confirmed** registration; seminar must have started; one feedback per registration | rating 1–5, comments ≤ 5000 chars | 10 / 10 min / IP |
| `eventmeet.api.public.seminar_feed` | GET | None (read-only). Only published seminars: upcoming = `Open`/`Closed` not yet ended; archive = ended with `publish_recording` and a recording URL | No input. Output limited to the fields the public pages show (title, summary, format, schedule, banner, page URL), `registration_open`, the seat label allowed by the display mode, and for the archive the recording length plus either the recording URL (Public) or the request page URL (Registration Required; the recording URL is not included). No registrant, host, join link, capacity or internal data | 120 / 10 min / IP; response cached 60 s |
| `eventmeet.api.public.request_recording` | POST | Seminar must be published, ended, recording published with a recording URL, and Recording Access = Registration Required | name/company/email trimmed and length-limited, email validated, company required when the seminar requires it, department/job title only when the seminar asks, privacy consent when the settings require it, honeypot `website`, `utm_*` / `referrer` cleaned as for registration. Same answer for a new or repeated request (resends the same viewing page) | 10 / 10 min / IP |
| `eventmeet.api.webhooks.stripe` | POST | `Stripe-Signature` HMAC-SHA256 over the raw body with the webhook signing secret, 300 s timestamp tolerance | Only `checkout.session.*` events are processed; checkout id must match the registration; `amount_total` and currency must match the registration | Stripe-side |
| `eventmeet.api.webhooks.zoom` | POST | `x-zm-signature` HMAC-SHA256 (`v0:{timestamp}:{body}`) with the Zoom secret token, 300 s tolerance. **Also enforced for `endpoint.url_validation`**, otherwise the endpoint would be an HMAC signing oracle | Only `meeting.ended`, `webinar.ended`, `meeting.summary_completed` change state (status flag / enqueue summary import) | Zoom-side |
| `/seminars`, `/seminars/<name>` | GET | Published seminars only (WebsiteGenerator `published`) | — | — |
| `/seminar-registration?token=` | GET | `access_token` (≥ 20 chars, exact match) | Output escaped with `| e` | — |
| `/seminar-feedback?token=` | GET | `access_token` of a Confirmed registration | Only the stored token is echoed into the page script | — |
| `/seminar-recording?seminar=` | GET | Shows the form only for a requestable seminar (as above); the seminar name echoed into the page script is the stored name | — | — |
| `/seminar-recording?token=` | GET | 40-char random `access_token` of a Seminar Recording Request (≥ 20 chars, exact match) and the recording still in the archive; records the view | Output escaped with `\| e`; YouTube embedded via youtube-nocookie | — |
| `/seminar-checkin?token=` | GET | Login required; roles Seminar Staff / Seminar Manager / System Manager | Only the stored token is echoed into the page script | — |

`ignore_permissions=True` writes reachable from these paths are limited to
`Seminar Registration`, `Seminar Feedback`, `Seminar Recording Request` and `Conference Session`, and happen only after the
checks listed above.

Note: Frappe's Jinja environment does not auto-escape. All guest-supplied values in web pages
and emails are rendered with `| e`.

Staff (not guest) endpoints added in 0.7.1: `eventmeet.api.staff.recording_registrant_counts` (GET) and `eventmeet.api.staff.send_recording_to_registrants` (POST) are restricted with `frappe.only_for(Seminar Manager, System Manager)` and also check write permission on the Seminar.
