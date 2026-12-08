"""Public seminar feed: what another website (for example the company site) may show of the seminars.

It carries only what the public seminar pages already show: published seminars, their schedule,
summary, banner and page URL, whether registration is open and the seat label the display mode
allows. Seminars whose recording is published also appear in the archive: with the recording link
when the recording is public, or with the request page when it requires a request (unlisted videos).
Nothing about registrants, hosts or join links is included.
"""

from __future__ import annotations

from zoneinfo import ZoneInfo

import frappe
from frappe.utils import get_datetime, get_system_timezone, get_url, now_datetime

from eventmeet.services import recording

UPCOMING_LIMIT = 20
ARCHIVE_LIMIT = 12
CACHE_KEY = "eventmeet:seminar_feed"
CACHE_SECONDS = 60

FIELDS = ["name", "title", "summary", "format", "starts_at", "ends_at", "banner_image", "route", "status"]


def _iso(value) -> str | None:
	if not value:
		return None
	return get_datetime(value).replace(tzinfo=ZoneInfo(get_system_timezone())).isoformat()


def _abs(path: str | None) -> str | None:
	if not path:
		return None
	return path if path.lower().startswith(("https://", "http://")) else get_url(path)


def _base(row) -> dict:
	return {
		"id": row.name,
		"title": row.title,
		"summary": row.summary or "",
		"format": row.format,
		"starts_at": _iso(row.starts_at),
		"ends_at": _iso(row.ends_at),
		"banner_image": _abs(row.banner_image),
		"url": _abs("/" + row.route.lstrip("/")) if row.route else None,
	}


def upcoming() -> list[dict]:
	"""Published seminars that have not ended, as on /seminars."""
	rows = frappe.get_all(
		"Seminar",
		filters={"published": 1, "status": ["in", ["Open", "Closed"]], "ends_at": [">=", now_datetime()]},
		fields=FIELDS,
		order_by="starts_at asc",
		limit=UPCOMING_LIMIT,
	)
	settings = frappe.get_cached_doc("Seminar Settings")
	items = []
	for row in rows:
		doc = frappe.get_doc("Seminar", row.name)
		tickets = doc.ticket_availability(settings)
		block = doc.get_registration_block_reason()
		sold_out = bool(tickets) and all(t["sold_out"] for t in tickets)
		open_ = not block and bool(tickets) and not sold_out
		# One label for the seminar: "Sold out", or the label of a single ticket type.
		label = None
		if sold_out:
			label = tickets[0]["label"]
		elif len(tickets) == 1:
			label = tickets[0]["label"]
		items.append({**_base(row), "registration_open": open_, "seats_label": label})
	return items


def archive() -> list[dict]:
	"""Ended published seminars whose recording is published, newest first."""
	rows = frappe.get_all(
		"Seminar",
		filters={
			"published": 1,
			"publish_recording": 1,
			"recording_url": ["is", "set"],
			"status": ["in", ["Open", "Closed", "Completed"]],
			"ends_at": ["<", now_datetime()],
		},
		fields=FIELDS + ["recording_url", "recording_duration", "recording_access"],
		order_by="starts_at desc",
		limit=ARCHIVE_LIMIT,
	)
	items = []
	for row in rows:
		item = {**_base(row), "recording_duration": row.recording_duration or ""}
		if recording.access_of(row) == recording.PUBLIC:
			item.update({"recording_access": "public", "recording_url": row.recording_url})
		else:
			# The link of an unlisted recording is never published: visitors request it.
			item.update({"recording_access": "request", "request_url": recording.request_url(row.name)})
		items.append(item)
	return items


def build() -> dict:
	return {"upcoming": upcoming(), "archive": archive(), "generated_at": _iso(now_datetime())}


def get() -> dict:
	"""The feed, cached briefly (it is read by other websites, each on its own schedule)."""
	key = f"{CACHE_KEY}:{frappe.local.lang}"
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return cached
	feed = build()
	frappe.cache.set_value(key, feed, expires_in_sec=CACHE_SECONDS)
	return feed


def clear_cache(*_args, **_kwargs):
	frappe.cache.delete_keys(CACHE_KEY)
