"""Ad spend entered by hand or imported from a CSV file, for channels without an integration
(TikTok, Reddit, X, influencers, sponsorships …)."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.base import to_minor
from app.models import AdCampaign, Application
from app.repositories.metrics import MANUAL
from app.services.sync import find_app_by_store_id, replace_spend_days

MAX_ROWS = 20_000
MAX_ERRORS = 10
# Column names of the exports of the usual ad managers, lower-cased with only letters and digits.
COLUMNS = {
    "day": ("date", "day", "reportingstarts", "bydayday", "statdate", "datestart", "startdate"),
    "spend": ("spend", "cost", "amount", "amountspent", "totalspend", "totalcost", "spent", "localspend"),
    "currency": ("currency", "currencycode", "accountcurrency"),
    "app": ("app", "application", "appname", "bundleid", "packagename", "appid"),
    "campaign": ("campaign", "campaignname", "adsetname", "name"),
    "channel": ("channel", "source", "network", "platform", "mediasource"),
    "impressions": ("impressions", "impr", "views"),
    "clicks": ("clicks", "taps", "linkclicks", "swipes"),
    "installs": ("installs", "conversions", "results", "appinstalls", "downloads"),
}
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%d.%m.%Y", "%b %d, %Y", "%d %b %Y")


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(.*?\)", "", (name or "").lower()))


def parse_day(v: str) -> date | None:
    """Unambiguous dates only: 03/04/2026 is March in one country and April in another."""
    v = v.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(v[:10] if fmt == "%Y-%m-%d" else v, fmt).date()
        except ValueError:
            continue
    return None


def parse_number(v: str | None) -> float | None:
    """1234.5, 1,234.50, 1.234,50, $1 234 → a number; None when it is not one."""
    s = re.sub(r"[^\d.,\-]", "", v or "")
    if not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        # A single comma followed by exactly three digits separates thousands.
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def manual_campaign(
    db: Session, workspace_id: int, channel: str, name: str, application_id: int | None
) -> AdCampaign:
    """The manual campaign with this channel, name and application, created when it is new."""
    name = name or channel
    key = f"{channel.lower()}|{name.lower()}|{application_id or 0}"[:200]
    row = db.scalar(
        select(AdCampaign).where(
            AdCampaign.workspace_id == workspace_id,
            AdCampaign.provider == MANUAL,
            AdCampaign.external_id == key,
        )
    )
    if row is None:
        row = AdCampaign(
            workspace_id=workspace_id,
            application_id=application_id,
            provider=MANUAL,
            channel=channel[:60],
            external_id=key,
            name=name[:200],
            assigned_by_user=True,
            is_demo=False,
        )
        db.add(row)
        db.flush()
    return row


def _share(total: int, i: int, n: int) -> int:
    """Part i of n of a whole number, so that the parts add up to it exactly."""
    return total * (i + 1) // n - total * i // n


def add_manual_spend(db: Session, workspace_id: int, body) -> AdCampaign:
    campaign = manual_campaign(db, workspace_id, body.channel, body.campaign, body.application_id)
    n = (body.end - body.start).days + 1
    replace_spend_days(
        db,
        [
            dict(
                workspace_id=workspace_id,
                campaign_id=campaign.id,
                day=body.start + timedelta(days=i),
                spend_minor=_share(body.amount_minor, i, n),
                currency=body.currency.upper(),
                impressions=_share(body.impressions, i, n),
                clicks=_share(body.clicks, i, n),
                installs=_share(body.installs, i, n),
            )
            for i in range(n)
        ],
    )
    return campaign


@dataclass
class ImportResult:
    rows: int
    campaigns: int
    skipped: int
    errors: list[str]


class ImportFailed(ValueError):
    pass


def import_csv(
    db: Session,
    workspace_id: int,
    text: str,
    channel: str,
    application_id: int | None,
    currency: str,
    known_currency,
) -> ImportResult:
    """Import daily rows. Importing the same file again replaces those days instead of adding to them."""
    text = text.lstrip("\ufeff")
    header = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t", key=header.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    names = [_norm(h) for h in next((r for r in reader if any(r)), [])]
    index = {f: next((names.index(a) for a in al if a in names), None) for f, al in COLUMNS.items()}
    if index["day"] is None or index["spend"] is None:
        raise ImportFailed("The first line must name the columns, with at least a date and a spend column.")

    def cell(row: list[str], f: str) -> str:
        i = index[f]
        return row[i].strip() if i is not None and i < len(row) else ""

    apps = {
        a.name.strip().lower(): a.id
        for a in db.scalars(select(Application).where(Application.workspace_id == workspace_id))
    }
    days: dict[tuple[int, date], dict] = {}
    campaigns: dict[tuple, AdCampaign] = {}
    errors: list[str] = []
    skipped = count = 0
    for line, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        count += 1
        if count > MAX_ROWS:
            raise ImportFailed(f"A file can have {MAX_ROWS:,} rows. Split it into smaller ones.")
        day, amount = parse_day(cell(row, "day")), parse_number(cell(row, "spend"))
        cur = (cell(row, "currency") or currency).upper()
        problem = None
        if day is None:
            problem = f"“{cell(row, 'day')[:30]}” is not a date like 2026-12-31"
        elif day > date.today():
            problem = "the date is in the future"
        elif amount is None or amount < 0:
            problem = f"“{cell(row, 'spend')[:30]}” is not an amount"
        elif not known_currency(cur):
            problem = f"no exchange rate for {cur[:10]}"
        if problem:
            skipped += 1
            if len(errors) < MAX_ERRORS:
                errors.append(f"Line {line}: {problem}.")
            continue
        app_id = application_id
        if cell(row, "app"):
            app_id = apps.get(cell(row, "app").lower())
            if app_id is None:
                match = find_app_by_store_id(db, workspace_id, cell(row, "app"))
                app_id = match.id if match else application_id
        ch = (cell(row, "channel") or channel or "Import")[:60]
        key = (ch, cell(row, "campaign"), app_id)
        if key not in campaigns:
            campaigns[key] = manual_campaign(db, workspace_id, *key)
        cid = campaigns[key].id
        item = days.setdefault(
            (cid, day),
            dict(
                workspace_id=workspace_id,
                campaign_id=cid,
                day=day,
                spend_minor=0,
                currency=cur,
                impressions=0,
                clicks=0,
                installs=0,
            ),
        )
        if item["currency"] != cur:
            skipped += 1
            if len(errors) < MAX_ERRORS:
                errors.append(f"Line {line}: the same campaign and day appears in two currencies.")
            continue
        item["spend_minor"] += to_minor(amount, cur)
        for f in ("impressions", "clicks", "installs"):
            item[f] += int(parse_number(cell(row, f)) or 0)
    replace_spend_days(db, list(days.values()))
    return ImportResult(count - skipped, len(campaigns), skipped, errors)
