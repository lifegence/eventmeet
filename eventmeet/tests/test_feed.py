import frappe
from frappe.utils import add_to_date, now_datetime

from eventmeet.api import public
from eventmeet.services import feed
from eventmeet.services import registration as reg_service
from eventmeet.tests.utils import SeminarTestCase, make_seminar


def set_seat_display(mode=None, threshold=None):
	frappe.db.set_single_value(
		"Seminar Settings", {"seat_display": mode, "seat_display_threshold": threshold}
	)
	frappe.clear_document_cache("Seminar Settings", "Seminar Settings")


def past_seminar(**kwargs):
	"""A seminar that has ended (created in the future, then moved to the past like a finished event)."""
	doc = make_seminar(**kwargs)
	starts = add_to_date(now_datetime(), days=-3)
	frappe.db.set_value("Seminar", doc.name, {"starts_at": starts, "ends_at": add_to_date(starts, hours=1)})
	return doc


class TestSeminarFeed(SeminarTestCase):
	def setUp(self):
		frappe.db.delete("Seminar Registration")
		frappe.db.delete("Seminar")
		set_seat_display(None, None)
		feed.clear_cache()
		self.addCleanup(feed.clear_cache)

	def ids(self, items):
		return [i["id"] for i in items]

	def test_upcoming_lists_published_open_and_closed_seminars_only(self):
		shown = make_seminar(title="Shown")
		closed = make_seminar(status="Closed", title="Closed")
		draft = make_seminar(status="Draft", title="Draft")
		hidden = make_seminar(title="Hidden", published=0)
		ids = self.ids(feed.upcoming())
		self.assertIn(shown.name, ids)
		self.assertIn(closed.name, ids)
		self.assertNotIn(draft.name, ids)
		self.assertNotIn(hidden.name, ids)

	def test_upcoming_is_sorted_and_excludes_ended(self):
		later = make_seminar(starts_at=add_to_date(now_datetime(), days=20))
		sooner = make_seminar(starts_at=add_to_date(now_datetime(), days=2))
		ended = past_seminar()
		ids = self.ids(feed.upcoming())
		self.assertEqual(ids[:2], [sooner.name, later.name])
		self.assertNotIn(ended.name, ids)

	def test_item_has_absolute_url_and_timezone(self):
		seminar = make_seminar(summary="About it")
		item = next(i for i in feed.upcoming() if i["id"] == seminar.name)
		self.assertTrue(item["url"].startswith(("http://", "https://")))
		self.assertTrue(item["url"].endswith("/" + seminar.route))
		self.assertRegex(item["starts_at"], r"[+-]\d\d:\d\d$")
		self.assertEqual(item["summary"], "About it")
		self.assertTrue(item["registration_open"])

	def test_no_private_fields(self):
		seminar = make_seminar(internal_notes="secret")
		reg_service.create_registration(seminar.name, "General", "A", "a@example.com", "ACME", "")
		data = frappe.as_json(feed.build())
		for leak in ("secret", "a@example.com", "internal_notes", "join_url", "capacity", "venue"):
			self.assertNotIn(leak, data)

	def test_seat_label_follows_display_mode(self):
		set_seat_display("Hidden", None)
		seminar = make_seminar(capacity=5)
		item = next(i for i in feed.upcoming() if i["id"] == seminar.name)
		self.assertEqual(item["seats_label"], frappe._("Seats available"))
		self.assertNotIn('"5', frappe.as_json(item))

	def test_sold_out_closes_registration(self):
		seminar = make_seminar(capacity=1)
		reg_service.create_registration(seminar.name, "General", "A", "a@example.com", "ACME", "")
		item = next(i for i in feed.upcoming() if i["id"] == seminar.name)
		self.assertFalse(item["registration_open"])
		self.assertEqual(item["seats_label"], frappe._("Sold out"))

	def test_closed_seminar_is_listed_but_not_open(self):
		seminar = make_seminar(status="Closed")
		item = next(i for i in feed.upcoming() if i["id"] == seminar.name)
		self.assertFalse(item["registration_open"])

	def test_archive_needs_ended_seminar_and_published_recording(self):
		shown = past_seminar(
			recording_url="https://youtu.be/abc",
			publish_recording=1,
			recording_duration="45 min",
			recording_access="Public",
		)
		not_published = past_seminar(recording_url="https://youtu.be/def", publish_recording=0)
		no_url = past_seminar()
		future = make_seminar(recording_url="https://youtu.be/ghi", publish_recording=1)
		items = feed.archive()
		self.assertEqual(self.ids(items), [shown.name])
		self.assertEqual(items[0]["recording_url"], "https://youtu.be/abc")
		self.assertEqual(items[0]["recording_duration"], "45 min")
		for other in (not_published, no_url, future):
			self.assertNotIn(other.name, self.ids(items))

	def test_recording_url_must_be_http(self):
		with self.assertRaises(frappe.ValidationError):
			make_seminar(recording_url="javascript:alert(1)")

	def test_clearing_the_url_unpublishes_the_recording(self):
		seminar = make_seminar(recording_url="https://youtu.be/abc", publish_recording=1)
		seminar.reload()
		seminar.recording_url = ""
		seminar.save(ignore_permissions=True)
		self.assertEqual(seminar.publish_recording, 0)

	def test_feed_is_cached_and_cleared_on_seminar_change(self):
		first = make_seminar(title="First")
		self.assertEqual(self.ids(feed.get()["upcoming"]), [first.name])
		second = make_seminar(title="Second", starts_at=add_to_date(now_datetime(), days=30))
		self.assertEqual(self.ids(feed.get()["upcoming"]), [first.name, second.name])

	def test_guest_endpoint(self):
		seminar = make_seminar()
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		data = public.seminar_feed()
		self.assertIn(seminar.name, self.ids(data["upcoming"]))
		self.assertIn("archive", data)
