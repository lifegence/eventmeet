import frappe
from frappe import _

from eventmeet import website
from eventmeet.services import recording

no_cache = 1


def get_context(context):
	"""/seminar-recording?seminar=<name>: request form. /seminar-recording?token=<token>: viewing page."""
	context.title = _("Seminar Recording")
	context.metatags = {"robots": "noindex, nofollow"}
	context.no_breadcrumbs = True
	context.show_sidebar = False
	# frappe.call sends this token; without it a signed-in user's POST is refused (CSRFTokenError).
	context.csrf_token = frappe.sessions.get_csrf_token() if frappe.session.user != "Guest" else ""
	context.request = None
	context.seminar = None
	context.seminar_name = ""  # echoed into the page script only when it names a requestable seminar
	token = frappe.form_dict.get("token")
	if token:
		request = recording.get_request_by_token(token)
		if request:
			seminar = frappe.get_doc("Seminar", request.seminar)
			if recording.in_archive(seminar):
				context.request = request
				context.seminar = seminar
				context.embed_url = recording.embed_url(seminar.recording_url)
				context.recording_url = seminar.recording_url
				recording.record_view(request)
		context.mode = "view"
		return website.apply(context, "recording")

	context.mode = "request"
	name = frappe.form_dict.get("seminar")
	if name and frappe.db.exists("Seminar", name):
		seminar = frappe.get_doc("Seminar", name)
		if recording.in_archive(seminar) and recording.access_of(seminar) == recording.REGISTRATION_REQUIRED:
			context.seminar = seminar
			context.seminar_name = seminar.name
	settings = frappe.get_cached_doc("Seminar Settings")
	context.privacy_consent = {
		"required": bool(settings.require_privacy_consent),
		"url": settings.privacy_policy_url,
		"label": settings.privacy_consent_label or _("I agree to the handling of personal information."),
	}
	context.marketing_opt_in = {
		"ask": bool(settings.ask_marketing_opt_in),
		"label": settings.marketing_opt_in_label
		or _("I would like to receive information about future events."),
	}
	return website.apply(context, "recording")
