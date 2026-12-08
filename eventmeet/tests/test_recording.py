from unittest.mock import patch

import frappe
from frappe.utils import add_to_date, now_datetime

from eventmeet.api import public
from eventmeet.services import feed, recording
from eventmeet.tests.utils import SeminarTestCase, capture_mail, make_seminar

VIDEO = "https://youtu.be/dQw4w9WgXcQ"


def ended_seminar(access="Registration Required", **kwargs):
	doc = make_seminar(recording_url=VIDEO, publish_recording=1, recording_access=access, **kwargs)
	starts = add_to_date(now_datetime(), days=-3)
	frappe.db.set_value("Seminar", doc.name, {"starts_at": starts, "ends_at": add_to_date(starts, hours=1)})
	return frappe.get_doc("Seminar", doc.name)


def page(**form):
	from eventmeet.www import seminar_recording

	saved = frappe.form_dict
	frappe.form_dict = frappe._dict(form)
	try:
		context = frappe._dict()
		seminar_recording.get_context(context)
		return context
	finally:
		frappe.form_dict = saved


class TestRecordingAccess(SeminarTestCase):
	def setUp(self):
		frappe.db.delete("Seminar Recording Request")
		frappe.db.delete("Seminar Registration")
		frappe.db.delete("Seminar")
		feed.clear_cache()
		self.addCleanup(feed.clear_cache)
		self.mails = capture_mail(self)
		frappe.db.set_single_value(
			"Seminar Settings", {"require_privacy_consent": 0, "ask_marketing_opt_in": 0}
		)
		frappe.clear_document_cache("Seminar Settings", "Seminar Settings")

	def request(self, seminar, email="taro@example.co.jp", **kwargs):
		return recording.create_request(seminar.name, "Taro", email, kwargs.pop("company", "ACME"), **kwargs)

	def test_feed_hides_the_link_of_a_request_only_recording(self):
		gated = ended_seminar()
		item = next(i for i in feed.archive() if i["id"] == gated.name)
		self.assertEqual(item["recording_access"], "request")
		self.assertNotIn("recording_url", item)
		self.assertIn(f"/seminar-recording?seminar={gated.name}", item["request_url"])
		self.assertNotIn("dQw4w9WgXcQ", frappe.as_json(feed.build()))

	def test_feed_gives_the_link_of_a_public_recording(self):
		open_ = ended_seminar(access="Public")
		item = next(i for i in feed.archive() if i["id"] == open_.name)
		self.assertEqual(item["recording_access"], "public")
		self.assertEqual(item["recording_url"], VIDEO)
		self.assertNotIn("request_url", item)

	def test_default_access_requires_a_request(self):
		self.assertEqual(make_seminar().recording_access, "Registration Required")

	def test_request_creates_a_record_and_emails_a_personal_page(self):
		self.request(ended_seminar(), tracking={"utm_source": "lifegence.com"})
		req = frappe.get_last_doc("Seminar Recording Request")
		self.assertEqual(req.email, "taro@example.co.jp")
		self.assertEqual(req.utm_source, "lifegence.com")
		self.assertEqual(len(req.access_token), 40)
		self.assertEqual(len(self.mails), 1)
		self.assertEqual(self.mails[0]["recipients"], ["taro@example.co.jp"])
		self.assertIn(f"/seminar-recording?token={req.access_token}", self.mails[0]["rendered"])
		self.assertNotIn("dQw4w9WgXcQ", self.mails[0]["rendered"])

	def test_asking_again_resends_the_same_page(self):
		seminar = ended_seminar()
		self.request(seminar)
		token = frappe.get_last_doc("Seminar Recording Request").access_token
		self.request(seminar, email="TARO@example.co.jp")
		self.assertEqual(frappe.db.count("Seminar Recording Request"), 1)
		self.assertEqual(len(self.mails), 2)
		self.assertIn(token, self.mails[1]["rendered"])

	def test_refused_when_not_requestable(self):
		cases = [
			ended_seminar(access="Public"),
			make_seminar(recording_url=VIDEO, publish_recording=1),  # not ended yet
			ended_seminar(published=0),
		]
		hidden = ended_seminar()
		frappe.db.set_value("Seminar", hidden.name, "publish_recording", 0)
		cases.append(frappe.get_doc("Seminar", hidden.name))
		for seminar in cases:
			with self.assertRaises(frappe.DoesNotExistError):
				self.request(seminar)
		self.assertEqual(frappe.db.count("Seminar Recording Request"), 0)

	def test_company_and_consent_rules(self):
		seminar = ended_seminar(require_company=1)
		with self.assertRaises(frappe.ValidationError):
			self.request(seminar, company="")
		frappe.db.set_single_value("Seminar Settings", "require_privacy_consent", 1)
		frappe.clear_document_cache("Seminar Settings", "Seminar Settings")
		with self.assertRaises(frappe.ValidationError):
			self.request(seminar)
		self.request(seminar, answers={"privacy_consent": "1"})
		self.assertTrue(frappe.get_last_doc("Seminar Recording Request").privacy_consent_at)

	def test_viewing_page_embeds_the_video_and_counts_views(self):
		self.request(ended_seminar())
		req = frappe.get_last_doc("Seminar Recording Request")
		context = page(token=req.access_token)
		self.assertEqual(context.embed_url, "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0")
		page(token=req.access_token)
		req.reload()
		self.assertEqual(req.view_count, 2)
		self.assertTrue(req.first_viewed_at)

	def test_viewing_page_closes_when_the_recording_is_unpublished(self):
		seminar = ended_seminar()
		self.request(seminar)
		req = frappe.get_last_doc("Seminar Recording Request")
		frappe.db.set_value("Seminar", seminar.name, "publish_recording", 0)
		self.assertIsNone(page(token=req.access_token).request)
		self.assertIsNone(page(token="x" * 40).request)

	def test_request_page_only_for_requestable_seminars(self):
		gated = ended_seminar()
		self.assertEqual(page(seminar=gated.name).seminar_name, gated.name)
		self.assertEqual(page(seminar=ended_seminar(access="Public").name).seminar_name, "")
		self.assertEqual(page(seminar="<script>").seminar_name, "")

	def test_embed_url(self):
		for url in (
			"https://www.youtube.com/watch?v=dQw4w9WgXcQ",
			"https://youtu.be/dQw4w9WgXcQ",
			"https://www.youtube.com/live/dQw4w9WgXcQ",
		):
			self.assertTrue(recording.embed_url(url).endswith("/embed/dQw4w9WgXcQ?rel=0"), url)
		self.assertIsNone(recording.embed_url("https://vimeo.com/123"))

	def test_guest_endpoint_and_honeypot(self):
		seminar = ended_seminar()
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with patch.object(frappe.local, "request_ip", "127.0.0.9", create=True):
			self.assertEqual(
				public.request_recording(seminar.name, "Taro", "t@example.co.jp", "ACME"), {"ok": True}
			)
			with self.assertRaises(frappe.ValidationError):
				public.request_recording(seminar.name, "Bot", "b@example.co.jp", "ACME", website="x")


def registrant(seminar, email, attended=False, status="Confirmed", checked_in=False, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "Seminar Registration",
			"seminar": seminar.name,
			"attendee_name": kwargs.pop("attendee_name", email.split("@")[0]),
			"email": email,
			"company": kwargs.pop("company", "ACME"),
			"status": status,
			"access_token": frappe.generate_hash(length=40),
			**kwargs,
		}
	)
	doc.flags.ignore_validate = True
	doc.flags.ignore_mandatory = True
	doc.db_insert()
	frappe.db.set_value(
		"Seminar Registration",
		doc.name,
		{"attended_online": int(attended), "checked_in": int(checked_in)},
		update_modified=False,
	)
	return doc


class TestSendRecordingToRegistrants(SeminarTestCase):
	def setUp(self):
		frappe.db.delete("Seminar Recording Request")
		frappe.db.delete("Seminar Registration")
		frappe.db.delete("Seminar")
		feed.clear_cache()
		self.addCleanup(feed.clear_cache)
		self.mails = capture_mail(self)
		self.seminar = ended_seminar()
		registrant(self.seminar, "a@example.co.jp", attended=True, utm_source="newsletter")
		registrant(self.seminar, "b@example.co.jp", checked_in=True)
		registrant(self.seminar, "c@example.co.jp")
		registrant(self.seminar, "d@example.co.jp", attended=True, status="Cancelled")

	def test_counts_by_audience(self):
		counts = recording.registrant_counts(self.seminar.name)
		self.assertEqual(counts["attended"], {"total": 2, "sent": 0})
		self.assertEqual(counts["absent"], {"total": 1, "sent": 0})
		self.assertEqual(counts["all"], {"total": 3, "sent": 0})

	def test_sends_personal_pages_to_attendees_only(self):
		result = recording.send_to_registrants(self.seminar.name, "attended")
		self.assertEqual(result, {"sent": 2, "skipped": 0})
		self.assertEqual(
			sorted(m["recipients"][0] for m in self.mails), ["a@example.co.jp", "b@example.co.jp"]
		)
		self.assertIn("Thank you for attending", self.mails[0]["rendered"])
		req = frappe.get_doc(
			"Seminar Recording Request", {"seminar": self.seminar.name, "email": "a@example.co.jp"}
		)
		self.assertEqual(req.source, "Sent to Registrant")
		self.assertTrue(req.registration)
		self.assertTrue(req.last_sent_at)
		self.assertEqual(req.utm_source, "newsletter")
		self.assertIn(req.access_token, self.mails[0]["rendered"])

	def test_absent_registrants_get_their_own_wording(self):
		recording.send_to_registrants(self.seminar.name, "absent")
		self.assertEqual([m["recipients"][0] for m in self.mails], ["c@example.co.jp"])
		self.assertIn("could not join on the day", self.mails[0]["rendered"])

	def test_skips_those_who_already_received_it_unless_resend(self):
		recording.create_request(
			self.seminar.name, "A", "a@example.co.jp", "ACME", answers={"privacy_consent": "1"}
		)
		self.mails.clear()
		self.assertEqual(recording.send_to_registrants(self.seminar.name, "all"), {"sent": 2, "skipped": 1})
		self.assertEqual(recording.registrant_counts(self.seminar.name)["all"], {"total": 3, "sent": 3})
		self.mails.clear()
		self.assertEqual(
			recording.send_to_registrants(self.seminar.name, "all", resend=True), {"sent": 3, "skipped": 0}
		)
		self.assertEqual(frappe.db.count("Seminar Recording Request", {"seminar": self.seminar.name}), 3)

	def test_requires_a_published_recording(self):
		frappe.db.set_value("Seminar", self.seminar.name, "publish_recording", 0)
		with self.assertRaises(frappe.ValidationError):
			recording.send_to_registrants(self.seminar.name, "attended")
		self.assertEqual(self.mails, [])

	def test_staff_endpoints_are_for_managers(self):
		from eventmeet.api import staff

		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			staff.send_recording_to_registrants(self.seminar.name, "all")
		with self.assertRaises(frappe.PermissionError):
			staff.recording_registrant_counts(self.seminar.name)


class TestImmediateEmail(SeminarTestCase):
	def test_queued_mail_is_sent_by_eventmeet_job(self):
		from eventmeet.services import notifications

		with patch("frappe.enqueue") as enqueue:
			notifications._send_after_commit(frappe._dict(name="EQ-1"))
		self.assertEqual(enqueue.call_args.args[0], "eventmeet.services.notifications.send_queued")

	def test_send_queued_works_for_a_guest(self):
		from eventmeet.services import notifications

		record = frappe._dict(status="Not Sent", sent=False)
		record.send = lambda: record.update(sent=True)
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with patch("frappe.email.doctype.email_queue.email_queue.EmailQueue.find", return_value=record):
			notifications.send_queued("EQ-1")
		self.assertTrue(record.sent)

	def test_request_page_carries_the_csrf_token_for_signed_in_users(self):
		self.assertTrue(page(seminar="x").csrf_token)
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertEqual(page(seminar="x").csrf_token, "")
