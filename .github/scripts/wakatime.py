"""Refresh the WakaTime section of the profile README."""

import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

START = "<!--START_SECTION:waka-->"
END = "<!--END_SECTION:waka-->"
TOKEN_HELP = (
    "Set WAKATIME_API_KEY to a personal OAuth token with read_stats from https://wakatime.com/oauth"
)


def get_stats(period, token):
    request = Request(
        f"https://wakatime.com/api/v1/users/current/stats/{period}",
        headers={"Authorization": f"Bearer {token}"},
    )
    # WakaTime can return 202 while it recalculates a range, especially all_time.
    for delay in (0, 10, 20, 40, 60, 60):
        time.sleep(delay)
        try:
            with urlopen(request, timeout=30) as response:
                if response.status == 200:
                    data = json.load(response)["data"]
                    if data.get("is_up_to_date", True):
                        return data
                reason = "statistics are still being calculated"
        except HTTPError as error:
            if error.code in (401, 403):
                raise SystemExit(f"WakaTime returned HTTP {error.code}. {TOKEN_HELP}") from None
            if error.code != 429 and error.code < 500:
                raise
            reason = f"HTTP {error.code}"
        except (URLError, TimeoutError) as error:
            reason = str(error)
        print(f"WakaTime {period}: {reason}", flush=True)
    raise SystemExit(f"Could not fetch current WakaTime statistics for {period}.")


def row(name, text, percent):
    filled = round(percent / 4)
    bar = "⣿" * filled + "⣀" * (25 - filled)
    return f"{name:<25}{text:<20}{bar}   {percent:05.2f} %"


def ai_category(stats):
    return next((item for item in stats["categories"] if item["name"] == "AI Coding"), None)


def ai_summary(week):
    coding = ai_category(week)
    sessions = week.get("ai_sessions")
    if not coding or not sessions:
        return "No AI Coding Activity Tracked This Week"

    added = week.get("ai_additions", 0)
    manual = week.get("human_additions", 0)
    ai_share = 100 * added / (added + manual or 1)
    manual_changes = manual + week.get("human_deletions", 0)
    total_changes = manual_changes + added + week.get("ai_deletions", 0)
    manual_share = 100 * manual_changes / (total_changes or 1)
    prompts = week.get("ai_prompt_events_total", 0)
    length = week.get("ai_prompt_length_avg", 0)
    per_session = week.get("ai_prompt_events_avg_per_session", prompts / sessions)

    lines = [
        f"⏱ AI Coding Time: {coding['text']} ({coding['percent']}%)",
        f"✍️ {added:,} lines written by AI, {manual:,} lines written by hand ({ai_share:.2f}% AI-written)",
        f"🔤 {week.get('ai_input_tokens', 0):,} Input Tokens, {week.get('ai_output_tokens', 0):,} Output Tokens",
        f"💵 ${week.get('ai_model_total_cost', 0):.2f} Estimated AI Cost This Week",
        f"🧠 {sessions:,} AI Sessions, {prompts:,} AI Prompts",
    ]
    models = week.get("ai_model_breakdown") or []
    if models:
        total = sum(model["lines"] for model in models) or 1
        lines.append(
            "\n".join(
                row(model["name"], f"{model['lines']:,} lines", 100 * model["lines"] / total)
                for model in models[:5]
            )
        )

    reliance = "Balanced"
    if ai_share >= 66:
        reliance = "AI-Driven"
    elif ai_share < 33:
        reliance = "Hands-On"

    style = "Detailed"
    if length > 1500:
        style = "Verbose"
    elif length < 500:
        style = "Concise"
    session_style = "Iterative" if per_session > 1.5 else "One-Shot"
    review = "Hands-On Reviewer" if manual_share >= 50 else "High AI Trust"
    lines.append(
        "🔎 AI Coding Insights:\n"
        f"🤖 {reliance} — {ai_share:.2f}% of written lines came from AI\n"
        f"📝 {style} Prompter — average {length:,.0f} characters per prompt\n"
        f"🔁 {session_style} Prompter — average {per_session:.1f} prompts per session\n"
        f"🚀 {review} — {manual_share:.2f}% of changed lines were hand-edited"
    )
    return "\n\n".join(lines)


def render(week, lifetime):
    sections = []
    total_ai = ai_category(lifetime)
    if total_ai:
        duration = quote(total_ai["text"])
        sections.append(
            f"![AI Code Time](https://img.shields.io/badge/AI%20Code%20Time-{duration}-blue?style=flat)"
        )

    sections.append("📊 **This Week I Spent My Time On**")
    activity = [f"🕑︎ Time Zone: {week['timezone']}"]
    for key, label in (
        ("languages", "💬 Programming Languages"),
        ("editors", "🔥 Editors"),
        ("operating_systems", "💻 Operating System"),
    ):
        rows = "\n".join(row(item["name"], item["text"], item["percent"]) for item in week[key][:5])
        activity.append(f"{label}:\n{rows or 'No Activity Tracked This Week'}")
    sections.append("```text\n" + "\n\n".join(activity) + "\n```")
    sections.append("🤖 **AI Coding This Week**")
    sections.append(f"```text\n{ai_summary(week)}\n```")
    sections.append(f"Last Updated on {datetime.now(UTC):%Y/%m/%d %H:%M:%S} UTC")
    return "\n\n".join(sections)


def main():
    token = os.environ.get("WAKATIME_TOKEN", "").strip()
    if not token:
        raise SystemExit(TOKEN_HELP)

    readme = Path("README.md")
    content = readme.read_text(encoding="utf-8")
    before, start, rest = content.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end or START in rest or END in before or END in after:
        raise SystemExit("Expected exactly one WakaTime section in README.md.")

    week = get_stats("last_7_days", token)
    lifetime = get_stats("all_time", token)
    readme.write_text(f"{before}{start}\n{render(week, lifetime)}\n{end}{after}", encoding="utf-8")


if __name__ == "__main__":
    main()
