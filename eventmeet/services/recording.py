"""Seminar recordings: the archive and access to recordings that require a request.

Each seminar whose recording is published (Website > Recording) is either
- Public: the public feed carries the recording link, so another website can show a Watch button, or
- Registration Required (for unlisted videos): the link is never published. Visitors fill in the
  request form at /seminar-recording?seminar=<name> and receive a personal viewing page
  /seminar-recording?token=<token> by email. Each request is kept as a Seminar Recording Request
  (who asked, from where, and when they watched).
"""

from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.utils import cint, get_datetime, get_url, now_datetime, validate_email_address

from eventmeet.services.registration import _checked, _clean_text, clean_tracking

PUBLIC = "Public"
REGISTRATION_REQUIRED = "Registration Required"
ARCHIVE_STATUSES = ("Open", "Closed", "Completed")

_YOUTUBE = re.compile(
	r"^https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|live/|shorts/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)


def access_of(seminar) -> str:
	return PUBLIC if seminar.get("recording_access") == PUBLIC else REGISTRATION_REQUIRED


def in_archive(seminar) -> bool:
	"""The seminar has ended and its recording is published."""
	return bool(
		seminar.get("published")
		and cint(seminar.get("publish_recording"))
		and (seminar.get("recording_url") or "").strip()
		and seminar.get("status") in ARCHIVE_STATUSES
		and seminar.get("ends_at")
		and get_datetime(seminar.get("ends_at")) < now_datetime()
	)


def request_url(seminar_name: str) -> str:
	return get_url(f"/seminar-recording?seminar={seminar_name}")


def viewing_url(request) -> str:
	return get_url(f"/seminar-recording?token={request.access_token}")


def embed_url(recording_url: str | None) -> str | None:
	"""A privacy-enhanced YouTube embed URL, or None for other services (the page links to them)."""
	match = _YOUTUBE.match((recording_url or "").strip())
	return f"https://www.youtube-nocookie.com/embed/{match.group(1)}?rel=0" if match else None


def _requestable(seminar_name: str):
	seminar = frappe.get_doc("Seminar", seminar_name) if frappe.db.exists("Seminar", seminar_name) else None
	if not seminar or not in_archive(seminar) or access_of(seminar) != REGISTRATION_REQUIRED:
		frappe.throw(_("This recording is not available."), frappe.DoesNotExistError)
	return seminar


def create_request(
	seminar: str,
	attendee_name: str,
	email: str,
	company: str | None = None,
	tracking: dict | None = None,
	answers: dict | None = None,
) -> dict:
	"""Record a request and email the personal viewing page. Asking again resends the same page."""
	seminar_doc = _requestable(seminar)
	attendee_name = _clean_text(attendee_name, "Name", 140, required=True)
	email = validate_email_address(_clean_text(email, "Email", 140, required=True), throw=True).lower()
	company = _clean_text(company, "Company", 140, required=bool(seminar_doc.require_company))
	answers = answers or {}
	values = {"attendee_name": attendee_name, "company": company}
	if seminar_doc.ask_department:
		values["department"] = _clean_text(answers.get("department"), "Department", 140)
		values["job_title"] = _clean_text(answers.get("job_title"), "Job Title", 140)
	settings = frappe.get_cached_doc("Seminar Settings")
	if settings.require_privacy_consent:
		if not _checked(answers.get("privacy_consent")):
			frappe.throw(_("Please agree to the handling of personal information."))
		values["privacy_consent_at"] = now_datetime()
	if settings.ask_marketing_opt_in:
		values["marketing_opt_in"] = 1 if _checked(answers.get("marketing_opt_in")) else 0

	name = frappe.db.get_value("Seminar Recording Request", {"seminar": seminar, "email": email}, "name")
	if name:
		request = frappe.get_doc("Seminar Recording Request", name)
		request.update(values)
		request.save(ignore_permissions=True)
	else:
		request = frappe.get_doc(
			{
				"doctype": "Seminar Recording Request",
				"seminar": seminar,
				"email": email,
				"access_token": frappe.generate_hash(length=40),
				**values,
				**clean_tracking(tracking),
			}
		)
		# Guest path: authorization is the archive check above + rate limit on the endpoint.
		request.insert(ignore_permissions=True)

	from eventmeet.services.notifications import send_recording_access

	send_recording_access(request, seminar_doc)
	_mark_sent(request)
	# The same answer whether or not the address asked before.
	return {"ok": True}


def _mark_sent(request) -> None:
	frappe.db.set_value(
		"Seminar Recording Request", request.name, "last_sent_at", now_datetime(), update_modified=False
	)


# Sending the recording to the seminar's registrants (Seminar > Emails > Send Recording).
AUDIENCES = ("attended", "absent", "all")


def _attended(reg) -> bool:
	return bool(cint(reg.attended_online) or cint(reg.checked_in))


def _registrants(seminar_name: str, audience: str) -> list:
	rows = frappe.get_all(
		"Seminar Registration",
		filters={"seminar": seminar_name, "status": "Confirmed"},
		fields=[
			"name",
			"attendee_name",
			"email",
			"company",
			"department",
			"job_title",
			"marketing_opt_in",
			"privacy_consent_at",
			"attended_online",
			"checked_in",
			"utm_source",
			"utm_medium",
			"utm_campaign",
			"utm_term",
			"utm_content",
			"referrer",
		],
		order_by="creation asc",
	)
	seen, result = set(), []
	for row in rows:
		email = (row.email or "").strip().lower()
		if not email or email in seen:
			continue
		seen.add(email)
		row.email = email
		if audience == "attended" and not _attended(row):
			continue
		if audience == "absent" and _attended(row):
			continue
		result.append(row)
	return result


def _sent_emails(seminar_name: str) -> set:
	return set(
		frappe.get_all(
			"Seminar Recording Request",
			filters={"seminar": seminar_name, "last_sent_at": ("is", "set")},
			pluck="email",
		)
	)


def _sendable(seminar_name: str):
	seminar = frappe.get_doc("Seminar", seminar_name)
	seminar.check_permission("write")
	if not in_archive(seminar):
		frappe.throw(
			_(
				'Publish the recording first: the seminar must have ended, with a recording URL and "Show the recording in the archive" checked.'
			)
		)
	return seminar


def registrant_counts(seminar_name: str) -> dict:
	"""How many confirmed registrants each audience has, and how many of them already received the recording."""
	_sendable(seminar_name)
	sent = _sent_emails(seminar_name)
	counts = {}
	for audience in AUDIENCES:
		rows = _registrants(seminar_name, audience)
		counts[audience] = {"total": len(rows), "sent": sum(1 for r in rows if r.email in sent)}
	return counts


def send_to_registrants(seminar_name: str, audience: str, resend: bool = False) -> dict:
	"""Email each confirmed registrant of the audience a personal viewing page (no form to fill in).

	Registrants who already received the recording (from the form or an earlier sending) are skipped
	unless `resend`. The emails are queued and go out within a few minutes."""
	if audience not in AUDIENCES:
		frappe.throw(_("Choose who to send the recording to."))
	seminar = _sendable(seminar_name)
	from eventmeet.services.notifications import send_recording_access

	sent_before = _sent_emails(seminar_name)
	sent = skipped = 0
	for reg in _registrants(seminar_name, audience):
		if reg.email in sent_before and not resend:
			skipped += 1
			continue
		name = frappe.db.get_value(
			"Seminar Recording Request", {"seminar": seminar_name, "email": reg.email}, "name"
		)
		if name:
			request = frappe.get_doc("Seminar Recording Request", name)
		else:
			request = frappe.get_doc(
				{
					"doctype": "Seminar Recording Request",
					"seminar": seminar_name,
					"email": reg.email,
					"attendee_name": reg.attendee_name or reg.email,
					"company": reg.company,
					"department": reg.department,
					"job_title": reg.job_title,
					"marketing_opt_in": cint(reg.marketing_opt_in),
					"privacy_consent_at": reg.privacy_consent_at,
					"source": "Sent to Registrant",
					"registration": reg.name,
					"access_token": frappe.generate_hash(length=40),
					**{
						k: reg.get(k)
						for k in (
							"utm_source",
							"utm_medium",
							"utm_campaign",
							"utm_term",
							"utm_content",
							"referrer",
						)
					},
				}
			)
			request.insert(
				ignore_permissions=True
			)  # staff action: checked by _sendable (write on the Seminar)
		send_recording_access(request, seminar, audience="attended" if _attended(reg) else "absent")
		_mark_sent(request)
		sent += 1
	return {"sent": sent, "skipped": skipped}


def get_request_by_token(token: str | None):
	if not token or len(token) < 20:
		return None
	name = frappe.db.get_value("Seminar Recording Request", {"access_token": token}, "name")
	return frappe.get_doc("Seminar Recording Request", name) if name else None


def record_view(request) -> None:
	now = now_datetime()
	frappe.db.set_value(
		"Seminar Recording Request",
		request.name,
		{
			"view_count": cint(request.view_count) + 1,
			"first_viewed_at": request.first_viewed_at or now,
			"last_viewed_at": now,
		},
		update_modified=False,
	)
