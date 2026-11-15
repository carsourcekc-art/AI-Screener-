"""Shared calendar news buckets; publication dates are never observation dates."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
import json
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

NEWS_TIMEZONE = ZoneInfo("America/New_York")
NEWS_BUCKETS = tuple(
    {"title": title, "date": prefix + " Date", "days": prefix + " Days Old",
     "url": "News URL" if week == 1 else prefix + " URL",
     "published": "News Published At" if week == 1 else prefix + " Published At",
     "summary": "News Summary" if week == 1 else prefix + " Summary",
     "source": "News Source" if week == 1 else prefix + " Source",
     "provenance": "News Provenance" if week == 1 else prefix + " Provenance",
     "status": "News Status" if week == 1 else prefix + " Status",
     "min_age": low, "max_age": high}
    for week, title, prefix, low, high in (
        (1, "News Title", "News", 0, 7), (2, "News 2w", "News 2w", 8, 14),
        (3, "News 3w", "News 3w", 15, 21), (4, "News 4w", "News 4w", 22, 28))
)
def news_slot(bucket, number):
    """Column names for one of four articles in a calendar bucket."""
    suffix = "" if number == 1 else f" {number}"
    return {key: bucket[key] + suffix for key in
            ("title", "date", "days", "url", "published", "summary", "source", "provenance", "status")}

NEWS_USER_COLUMNS = tuple(column for bucket in NEWS_BUCKETS
                          for number in range(1, 5) for slot in [news_slot(bucket, number)]
                          for column in (slot["title"], slot["date"], slot["days"], slot["url"]))
NEWS_HISTORY_COLUMNS = tuple(dict.fromkeys(column for bucket in NEWS_BUCKETS
                                         for number in range(1, 5) for slot in [news_slot(bucket, number)]
                                         for column in slot.values()))


# Display names are explicit; internal first-week fields remain legacy aliases.
WEEKLY_DIGEST_COLUMNS = tuple(
    f"Digest {week}w{suffix}" for week in range(1, 5)
    for suffix in ("", " Method", " Provider", " AI Status", " Evidence JSON", " Cutoff"))
WEEKLY_DISPLAY_COLUMNS = tuple(
    column for week in range(1, 5)
    for column in (f"News {week}w", f"News {week}w Date", f"News {week}w Days Old", f"Digest {week}w"))


def publication_value(value, precision=None):
    """Parse a genuine date or timezone-aware timestamp, without inventing time."""
    if isinstance(value, datetime):
        return value if value.tzinfo is not None and value.utcoffset() is not None else None
    if isinstance(value, date):
        return value
    text = "" if value is None else str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            stamp = parsedate_to_datetime(text)
        except (ValueError, TypeError, OverflowError):
            return None
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        return None
    return stamp


def cutoff_datetime(cutoff):
    value = publication_value(cutoff)
    if not isinstance(value, datetime):
        raise ValueError("news cutoff must be a timezone-aware timestamp")
    return value


def publication_date(value, precision=None):
    value = publication_value(value, precision)
    return value.astimezone(NEWS_TIMEZONE).date() if isinstance(value, datetime) else value


def calendar_age(value, cutoff, precision=None):
    """Return New York calendar days, rejecting actual times after cutoff."""
    end = cutoff_datetime(cutoff)
    published = publication_value(value, precision)
    if published is None or isinstance(published, datetime) and published > end:
        return None
    day = publication_date(published)
    age = (end.astimezone(NEWS_TIMEZONE).date() - day).days
    return age if age >= 0 else None


def publication_eligible(value, cutoff):
    """Date-only evidence cannot establish publication before a partial-day cutoff."""
    published = publication_value(value)
    age = calendar_age(value, cutoff)
    if age is None or age > 28:
        return False
    if not isinstance(published, datetime):
        day_end = datetime.combine(published, time(23, 59, 59), NEWS_TIMEZONE)
        return day_end <= cutoff_datetime(cutoff)
    return True


def history_start(cutoff):
    """Inclusive start of age28's New York day, including DST transitions."""
    day = cutoff_datetime(cutoff).astimezone(NEWS_TIMEZONE).date() - timedelta(days=28)
    return datetime.combine(day, time.min, NEWS_TIMEZONE)


def bucket_for_publication(value, cutoff, precision=None):
    age = calendar_age(value, cutoff, precision)
    return next((bucket["title"] for bucket in NEWS_BUCKETS
                 if age is not None and bucket["min_age"] <= age <= bucket["max_age"]), None)


def _url_key(url):
    parsed = urlparse(url)
    query = urlencode([(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                       if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}])
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/") or "/", "", query, ""))


def eligible_stories(stories, cutoff, *, require_verified=True):
    """Return distinct dated stories newest first, keeping original precision."""
    accepted = []
    for item in stories:
        if require_verified and item.get("publication_verified") is not True:
            continue
        content = item.get("content") or item
        title = str(content.get("title") or "").strip()
        link = content.get("canonicalUrl") or content.get("url") or ""
        url = str(link.get("url") or "") if isinstance(link, dict) else str(link)
        raw = content.get("pubDate") or content.get("published_at")
        age = calendar_age(raw, cutoff)
        if not title or urlparse(url).scheme not in {"http", "https"} or not urlparse(url).hostname or not publication_eligible(raw, cutoff):
            continue
        published = publication_value(raw)
        # Midnight is used only for ordering a date-only source; never exported.
        order = published if isinstance(published, datetime) else datetime.combine(published, time.min, NEWS_TIMEZONE)
        accepted.append({"title": title, "url": url, "published_at": str(raw), "age": age,
                         "date": publication_date(published), "order": order.astimezone(timezone.utc),
                         "publication_verified": item.get("publication_verified") is True,
                         "summary": str(content.get("summary") or content.get("description") or ""),
                         "source": item.get("discovery_provider") or item.get("source") or content.get("source") or "",
                         "provenance": item.get("provenance") or ("publisher_verified" if item.get("publication_verified") is True else "source_supplied_not_publisher_checked")})
    distinct, urls, titles = [], set(), set()
    for story in sorted(accepted, key=lambda item: (item["order"], item["url"]), reverse=True):
        url = _url_key(story["url"])
        title = re.sub(r"[^a-z0-9]", "", story["title"].lower())
        if url in urls or title in titles:
            continue
        distinct.append(story)
        urls.add(url)
        titles.add(title)
    return distinct


def bucket_fields(stories, cutoff, empty_status="NEWS_SOURCE_UNVERIFIED", *, require_verified=True):
    distinct = eligible_stories(stories, cutoff, require_verified=require_verified)
    output = {column: None for column in NEWS_HISTORY_COLUMNS}
    for bucket in NEWS_BUCKETS:
      matching = [row for row in distinct if bucket["min_age"] <= row["age"] <= bucket["max_age"]][:4]
      for number in range(1, 5):
        slot = news_slot(bucket, number)
        story = matching[number - 1] if len(matching) >= number else None
        output[slot["status"]] = (("VERIFIED_OBSERVED_HEADLINE" if story["publication_verified"]
                                     else "DATED_SOURCE_HEADLINE") if story else empty_status)
        if story:
            output.update({slot["title"]: story["title"], slot["date"]: story["date"].strftime("%m/%d/%y"),
                           slot["days"]: f'{story["age"]}d', slot["url"]: story["url"],
                           slot["published"]: story["published_at"], slot["summary"]: story["summary"],
                           slot["source"]: story["source"], slot["provenance"]: story["provenance"]})
    return output


def ensure_news_columns(frame):
    """Keep new user/export columns present even when a stage has no news rows."""
    out = frame.copy()
    for column in NEWS_HISTORY_COLUMNS:
        if column not in out:
            out[column] = None
    return out


def unresolved_candidates(stories, cutoff, existing=None):
    """Keep original unusable source evidence separate from dated news fields."""
    try:
        unresolved = json.loads(str(existing or "[]"))
        if not isinstance(unresolved, list):
            unresolved = []
    except (ValueError, TypeError):
        unresolved = []
    for item in stories:
        story = item.get("content") or item
        title = str(story.get("title") or "").strip()
        if title.lower() in {"", "nan", "none", "<na>"}:
            continue
        raw = story.get("pubDate") or story.get("published_at")
        parsed = publication_value(raw)
        age = calendar_age(raw, cutoff)
        link = story.get("canonicalUrl") or story.get("url") or ""
        url = str(link.get("url") or "") if isinstance(link, dict) else str(link)
        reason = ("unknown_publication" if parsed is None else "after_cutoff" if age is None
                  else "outside_28day_window" if age > 28 else "date_only_after_cutoff"
                  if not publication_eligible(raw, cutoff) else "missing_source_url"
                  if urlparse(url).scheme not in {"http", "https"} or not urlparse(url).hostname else None)
        if reason:
            candidate = {"title": title, "url": url, "published_at": str(raw) if raw is not None else "",
                         "reason": reason}
            if candidate not in unresolved:
                unresolved.append(candidate)
    return unresolved


def rebucket_news_frame(frame, cutoff):
    """Revalidate a new run's saved source rows after lossless checkpoint merges.

    This operates only on the supplied working frame, never historical files.
    Dates without source precision stay empty rather than inherit a run clock.
    """
    out = ensure_news_columns(frame)
    def saved_text(value):
        # CSV round trips turn empty optional metadata into NaN. Passing NaN
        # through eligible_stories would export the literal string "nan" and
        # invalidate a digest bound to otherwise unchanged dated evidence.
        return value if isinstance(value, str) else ""

    slots = [(slot["title"], slot["url"], slot["published"], slot["summary"], slot["source"], slot["provenance"])
             for bucket in NEWS_BUCKETS for number in range(1, 5) for slot in [news_slot(bucket, number)]]
    for index, row in out.iterrows():
        stories = [{"title": row.get(title), "url": row.get(url), "published_at": row.get(stamp),
                    "summary": saved_text(row.get(summary)), "source": saved_text(row.get(source)),
                    "provenance": saved_text(row.get(provenance)),
                    "publication_verified": row.get(next((bucket["status"] for bucket in NEWS_BUCKETS
                         if bucket["title"] == title), "")) == "VERIFIED_OBSERVED_HEADLINE"}
                   for title, url, stamp, summary, source, provenance in slots]
        from .issuer_matching import direct_issuer_title
        ticker, company = str(row.get("Ticker") or row.get("Yahoo Ticker") or ""), row.get("Company")
        if isinstance(company, str) and company.strip() and company.lower() != "nan":
            def associated(story):
                return (story.get("source") == "Finviz (public quote page)" or
                        direct_issuer_title(story["title"], ticker, company))
            rejected = [story for story in stories if isinstance(story.get("title"), str)
                        and story["title"].strip() and not associated(story)]
            stories = [story for story in stories if isinstance(story.get("title"), str)
                       and associated(story)]
            if rejected:
                if "News Rejected Associations" not in out:
                    out["News Rejected Associations"] = None
                out.at[index, "News Rejected Associations"] = json.dumps(rejected, default=str)
                # Invalidate only summaries that could use the rejected story.
                # A rejected older bucket must not erase a valid first-week digest.
                rejected_titles = {story["title"] for story in rejected}
                for week, bucket in enumerate(NEWS_BUCKETS, 1):
                    titles = [row.get(bucket["title"])]
                    if week == 1:
                        titles.extend(row.get("News Title" + suffix) for suffix in (" 2", " 3", " 4"))
                    if not any(isinstance(title, str) and title in rejected_titles for title in titles):
                        continue
                    prefix = f"Digest {week}w"
                    columns = [column for column in WEEKLY_DIGEST_COLUMNS
                               if column == prefix or column.startswith(prefix + " ")]
                    if week == 1:
                        columns += ["Daily Digest", "Daily Digest Method", "Daily Digest Provider",
                                    "News Evidence JSON"]
                    for column in columns:
                        if column in out:
                            out.at[index, column] = None
                    status = "Daily Digest AI Status" if week == 1 else prefix + " AI Status"
                    if status in out:
                        out.at[index, status] = "NEWS_ASSOCIATION_REJECTED"
        unresolved = unresolved_candidates(stories, cutoff, row.get("News Unresolved Candidates"))
        if unresolved:
            if "News Unresolved Candidates" not in out:
                out["News Unresolved Candidates"] = None
            out.at[index, "News Unresolved Candidates"] = json.dumps(unresolved, ensure_ascii=False)
        fields = bucket_fields(stories, cutoff, require_verified=False)
        for bucket in NEWS_BUCKETS:
            if fields[bucket["title"]] is None:
                old_status = row.get(bucket["status"])
                if isinstance(old_status, str) and old_status.strip() and old_status not in {
                        "EXISTING_SOURCE", "EXISTING_SOURCE_PARTIAL", "VERIFIED_OBSERVED_HEADLINE", "DATED_SOURCE_HEADLINE"}:
                    fields[bucket["status"]] = old_status
        current = [story for story in eligible_stories(stories, cutoff, require_verified=False) if story["age"] <= 7]
        for slot, suffix in enumerate(("", " 2", " 3", " 4")):
            story = current[slot] if len(current) > slot else None
            fields["News Title" + suffix] = story["title"] if story else None
            fields["News URL" + suffix] = story["url"] if story else None
            fields["News Published At" + suffix] = story["published_at"] if story else None
            fields["News Summary" + suffix] = story["summary"] if story else None
            fields["News Source" + suffix] = story["source"] if story else None
            fields["News Provenance" + suffix] = story["provenance"] if story else None
        latest = publication_value(current[0]["published_at"]) if current else None
        fields["News Time"] = (latest.astimezone(NEWS_TIMEZONE).strftime("%Y-%m-%d %I:%M %p ET")
                               if isinstance(latest, datetime) else latest.isoformat() if latest else None)
        for week, bucket in enumerate(NEWS_BUCKETS, 1):
            def text(value):
                return value.strip() if isinstance(value, str) else ""
            inputs = [news_slot(bucket, number)[key] for number in range(1, 5)
                      for key in ("title", "url", "published", "summary", "source", "provenance")]
            if any(text(row.get(column)) != text(fields.get(column)) for column in inputs):
                prefix = f"Digest {week}w"
                for column in WEEKLY_DIGEST_COLUMNS:
                    if column in out and (column == prefix or column.startswith(prefix + " ")):
                        out.at[index, column] = None
                if week == 1:
                    for column in ("Daily Digest", "Daily Digest Method", "Daily Digest Provider",
                                   "Daily Digest AI Status", "News Evidence JSON"):
                        if column in out:
                            out.at[index, column] = None
        for column, value in fields.items():
            if column not in out:
                out[column] = None
            if out[column].dtype.kind not in {"O", "U", "S"}:
                out[column] = out[column].astype(object)
            out.at[index, column] = value
    return out
