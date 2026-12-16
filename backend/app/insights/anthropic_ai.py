"""AI insights with Claude (optional; INSIGHTS_PROVIDER=anthropic and ANTHROPIC_API_KEY).

Only aggregated, non-personal metrics are sent: totals, per-source and per-application sums,
subscription and advertising figures for the selected period and the previous one, plus the
rules engine's findings as hints. No transaction rows, customer data or credentials.

The model answers in the user's interface language with schema-constrained JSON. Results are
cached in memory (``AI_CACHE_HOURS``) per workspace scope, period, language and data fingerprint,
so dashboards do not trigger a model call on every page view. Any failure (no key, network,
refusal, invalid output) falls back to the deterministic rules engine.
"""

import hashlib
import json
import logging
import threading
import time

from app.config import get_settings
from app.insights.base import InsightContext
from app.insights.rules import RuleBasedInsightProvider
from app.schemas import InsightOut
from app.services.analytics import arpu, churn_rate

log = logging.getLogger(__name__)

LANGUAGE_NAMES = {
    "en": "English", "az": "Azerbaijani", "tr": "Turkish", "ru": "Russian", "de": "German", "fr": "French",
    "es": "Spanish", "pt": "Portuguese", "it": "Italian", "ar": "Arabic", "zh": "Simplified Chinese",
    "ja": "Japanese", "ko": "Korean", "hi": "Hindi", "id": "Indonesian", "uk": "Ukrainian", "pl": "Polish",
    "nl": "Dutch", "fa": "Persian", "vi": "Vietnamese",
}  # fmt: skip

SCHEMA = {
    "type": "object",
    "properties": {
        "insights": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"type": "string", "enum": ["positive", "negative", "warning", "neutral"]},
                    "category": {
                        "type": "string",
                        "enum": ["revenue", "subscriptions", "advertising", "applications"],
                    },
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "metric_label": {"type": "string"},
                    "metric_value": {"type": "string"},
                },
                "required": ["severity", "category", "title", "body", "metric_label", "metric_value"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["insights"],
    "additionalProperties": False,
}

SYSTEM = (
    "You are the analytics assistant inside DevPulse, a revenue dashboard for independent app "
    "developers. You receive aggregated metrics as JSON (money in major units of the given currency). "
    "Write 3 to 6 short, specific insights a solo developer can act on: what changed, the most likely "
    "driver visible in the data, and one concrete next step. Use only numbers present in the data or "
    "simple arithmetic on them; never invent causes the data cannot show, and say when a change is too "
    "small or the data too thin to matter. "
    "Titles under 70 characters, bodies under 280 characters, metric_value formatted for the reader "
    "(currency code or %, e.g. '+12.4%' or '1,240 USD'). Write every text field in {language}."
)

_cache: dict[str, tuple[float, list[InsightOut]]] = {}
_lock = threading.Lock()


class AIUnavailable(RuntimeError):
    pass


def _client():
    """Anthropic client; separated so tests can replace it."""
    import anthropic

    return anthropic.Anthropic(api_key=get_settings().anthropic_api_key, timeout=90.0, max_retries=1)


def _major(minor: int | float, currency: str) -> float:
    from app.currency import minor_unit

    return round(minor / 10 ** minor_unit(currency), 2)


def summarize(ctx: InsightContext) -> dict:
    cur = ctx.currency

    def rev(r):
        t = r.total
        return {
            "gross": _major(t.gross, cur),
            "net": _major(t.net, cur),
            "subscriptions": _major(t.subscription, cur),
            "purchases": _major(t.purchases, cur),
            "ads": _major(t.ad_earnings, cur),
            "refunds": _major(t.refunds, cur),
            "store_commissions": _major(t.commissions, cur),
            "by_source": {k: _major(v.gross, cur) for k, v in r.by_source.items()},
            "by_app": {ctx.app_names.get(k, str(k)): _major(v.gross, cur) for k, v in r.by_app.items()},
        }

    def subs(s, r):
        return {
            "active_start": s.active_start,
            "active_end": s.active_end,
            "new": s.new,
            "cancellations": s.cancellations,
            "mrr_end": _major(s.mrr_end, cur),
            "monthly_churn_rate": churn_rate(s.cancellations, s.active_start, ctx.period.days),
            "arpu_monthly": _major(arpu(s) or 0, cur),
        }

    def ads(a):
        return {
            "impressions": a.impressions,
            "clicks": a.clicks,
            "earnings": _major(a.earnings, cur),
            "ecpm": _major(a.ecpm or 0, cur),
            "ctr": a.ctr,
        }

    return {
        "currency": cur,
        "period": {
            "start": ctx.period.start.isoformat(),
            "end": ctx.period.end.isoformat(),
            "days": ctx.period.days,
        },
        "current": {
            "revenue": rev(ctx.revenue),
            "subscriptions": subs(ctx.subs, ctx.revenue),
            "ads": ads(ctx.ads),
        },
        "previous_period": {
            "revenue": rev(ctx.revenue_prev),
            "subscriptions": subs(ctx.subs_prev, ctx.revenue_prev),
            "ads": ads(ctx.ads_prev),
        },
    }


class AnthropicInsightProvider:
    name = "anthropic"
    description = "Insights written by Claude from aggregated metrics; falls back to the rules engine."

    def __init__(self) -> None:
        self.rules = RuleBasedInsightProvider()

    def generate(self, ctx: InsightContext, cache_scope: str = "") -> list[InsightOut]:
        return self.generate_with_meta(ctx, cache_scope)[0]

    def generate_with_meta(
        self, ctx: InsightContext, cache_scope: str = ""
    ) -> tuple[list[InsightOut], str | None]:
        """Returns (insights, fallback_reason). fallback_reason is None when Claude answered."""
        try:
            return self.generate_ai(ctx, cache_scope), None
        except AIUnavailable as e:
            log.info("AI insights unavailable: %s", e)
            return self.rules.generate(ctx), str(e)

    def generate_ai(self, ctx: InsightContext, cache_scope: str = "") -> list[InsightOut]:
        cfg = get_settings()
        if not cfg.anthropic_api_key:
            raise AIUnavailable("ANTHROPIC_API_KEY is not set.")
        data = summarize(ctx)
        hints = [f"{i.severity}: {i.title}" for i in self.rules.generate(ctx)]
        payload = json.dumps({"metrics": data, "rule_based_findings": hints}, sort_keys=True)
        lang = ctx.lang if ctx.lang in LANGUAGE_NAMES else "en"
        key = hashlib.sha256(f"{cache_scope}|{lang}|{cfg.anthropic_model}|{payload}".encode()).hexdigest()
        now = time.time()
        with _lock:
            hit = _cache.get(key)
            if hit and now - hit[0] < cfg.ai_cache_hours * 3600:
                return hit[1]
        items = self._call(payload, lang)
        with _lock:
            _cache[key] = (now, items)
            for k in [k for k, (t, _) in _cache.items() if now - t > cfg.ai_cache_hours * 3600]:
                _cache.pop(k, None)
        return items

    def _call(self, payload: str, lang: str) -> list[InsightOut]:
        cfg = get_settings()
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover - dependency is in requirements.txt
            raise AIUnavailable("The anthropic package is not installed.") from e
        try:
            resp = _client().beta.messages.create(
                model=cfg.anthropic_model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=SYSTEM.format(language=LANGUAGE_NAMES[lang]),
                messages=[{"role": "user", "content": payload}],
                output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
            )
        except anthropic.AuthenticationError as e:
            raise AIUnavailable("The Anthropic API key was rejected.") from e
        except anthropic.RateLimitError as e:
            raise AIUnavailable("The Anthropic API rate limit was reached.") from e
        except anthropic.APIStatusError as e:
            raise AIUnavailable(f"The Anthropic API returned HTTP {e.status_code}.") from e
        except anthropic.APIConnectionError as e:
            raise AIUnavailable("The Anthropic API could not be reached.") from e
        if resp.stop_reason == "refusal":
            raise AIUnavailable("The model declined to answer.")
        if resp.stop_reason == "max_tokens":
            raise AIUnavailable("The model response was cut off.")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            raw = json.loads(text)["insights"]
        except (ValueError, KeyError, TypeError) as e:
            raise AIUnavailable("The model returned invalid JSON.") from e
        out = []
        for n, i in enumerate(raw[:8]):
            out.append(
                InsightOut(
                    id=f"ai-{n}",
                    severity=i["severity"],
                    category=i["category"],
                    title=i["title"][:160],
                    body=i["body"][:600],
                    metric_label=i.get("metric_label") or None,
                    metric_value=i.get("metric_value") or None,
                    link={
                        "revenue": "/revenue",
                        "subscriptions": "/subscriptions",
                        "advertising": "/advertising",
                    }.get(i["category"]),
                )
            )
        if not out:
            raise AIUnavailable("The model returned no insights.")
        return out
