"""Guest endpoints used by the public seminar pages (see docs/security/guest-endpoint-audit.md)."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit

from eventmeet.services import feed, recording, registration


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def register(
	seminar: str,
	ticket_type: str,
	attendee_name: str,
	email: str,
	company: str | None = None,
	phone: str | None = None,
	website: str | None = None,
	utm_source: str | None = None,
	utm_medium: str | None = None,
	utm_campaign: str | None = None,
	utm_term: str | None = None,
	utm_content: str | None = None,
	referrer: str | None = None,
	department: str | None = None,
	job_title: str | None = None,
	interests: str | list | None = None,
	question: str | None = None,
	consultation_requested: str | int | None = None,
	privacy_consent: str | int | None = None,
	marketing_opt_in: str | int | None = None,
):
	if website:
		# Honeypot field that is hidden from humans.
		frappe.throw(_("Registration could not be completed."))
	tracking = {
		"utm_source": utm_source,
		"utm_medium": utm_medium,
		"utm_campaign": utm_campaign,
		"utm_term": utm_term,
		"utm_content": utm_content,
		"referrer": referrer,
	}
	answers = {
		"department": department,
		"job_title": job_title,
		"interests": interests,
		"question": question,
		"consultation_requested": consultation_requested,
		"privacy_consent": privacy_consent,
		"marketing_opt_in": marketing_opt_in,
	}
	return registration.create_registration(
		seminar, ticket_type, attendee_name, email, company, phone, tracking=tracking, answers=answers
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def submit_feedback(
	token: str, rating: int | str, comments: str | None = None, would_recommend: int | str | None = None
):
	registration.submit_feedback(token, rating, comments, would_recommend)
	return {"ok": True}


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=120, seconds=10 * 60)
def seminar_feed():
	"""Upcoming seminars and the recording archive, for another website (see services/feed.py)."""
	return feed.get()


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=10 * 60)
def request_recording(
	seminar: str,
	attendee_name: str,
	email: str,
	company: str | None = None,
	website: str | None = None,
	utm_source: str | None = None,
	utm_medium: str | None = None,
	utm_campaign: str | None = None,
	utm_term: str | None = None,
	utm_content: str | None = None,
	referrer: str | None = None,
	department: str | None = None,
	job_title: str | None = None,
	privacy_consent: str | int | None = None,
	marketing_opt_in: str | int | None = None,
):
	"""Request access to a recording that requires a request; the viewing page is emailed."""
	if website:
		# Honeypot field that is hidden from humans.
		frappe.throw(_("The request could not be completed."))
	tracking = {
		"utm_source": utm_source,
		"utm_medium": utm_medium,
		"utm_campaign": utm_campaign,
		"utm_term": utm_term,
		"utm_content": utm_content,
		"referrer": referrer,
	}
	answers = {
		"department": department,
		"job_title": job_title,
		"privacy_consent": privacy_consent,
		"marketing_opt_in": marketing_opt_in,
	}
	return recording.create_request(
		seminar, attendee_name, email, company, tracking=tracking, answers=answers
	)
