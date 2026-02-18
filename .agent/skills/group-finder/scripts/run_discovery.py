#!/usr/bin/env python3
"""
Main orchestrator for group discovery.

Runs all discovery channels in sequence, merges results,
and outputs a unified report.

Usage:
    python run_discovery.py --niche "dentist" --location "Chicago, IL" --platforms facebook,telegram
    python run_discovery.py --niche "realtor" --platforms facebook --deep
    python run_discovery.py --generate-queries --niche "chiropractor" --location "Denver"
"""

import json
import os
import sys
import time
import logging
from dataclasses import asdict
from pathlib import Path

import click

# Add scripts directory to path
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from google_dorker import GoogleDorker, generate_queries
from result_manager import ResultManager, Group
from telegram_discoverer import TelegramDiscoverer
from telegram_notifier import send_results_to_telegram

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def load_config(config_path: str) -> dict:
    """Load configuration from JSON file."""
    if os.path.exists(config_path):
        with open(config_path) as f:
            return json.load(f)
    return {}


def run_google_dorking(niche: str, location: str, platforms: str, config: dict, output_dir: str) -> str:
    """Run Google dorking discovery."""
    logger.info("=" * 60)
    logger.info("PHASE 1: Google Dorking")
    logger.info("=" * 60)

    dorker = GoogleDorker(config)
    groups = dorker.discover(niche, location, platforms)

    output_path = os.path.join(output_dir, "google_dork_results.json")
    with open(output_path, "w") as f:
        json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

    logger.info(f"Google dorking: {len(groups)} groups found -> {output_path}")
    return output_path


def run_facebook_discovery(niche: str, location: str, config: dict, output_dir: str) -> str:
    """Run Facebook group discovery (requires cookies)."""
    logger.info("=" * 60)
    logger.info("PHASE 2: Facebook Discovery")
    logger.info("=" * 60)

    cookies_path = config.get("facebook_cookies_path", "cookies.json")
    if not os.path.exists(cookies_path):
        logger.warning(
            f"Facebook cookies not found at {cookies_path}. "
            "Skipping Facebook browser scraping. "
            "Facebook groups from Google dorking are still included."
        )
        return ""

    try:
        import asyncio
        from facebook_discoverer import FacebookGroupScraper

        scraper = FacebookGroupScraper(
            cookies_path=cookies_path,
            proxy=config.get("proxy"),
            headless=config.get("facebook_headless", True),
        )
        groups = asyncio.run(scraper.discover(niche, location))

        output_path = os.path.join(output_dir, "facebook_results.json")
        with open(output_path, "w") as f:
            json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

        logger.info(f"Facebook discovery: {len(groups)} groups found -> {output_path}")
        return output_path

    except ImportError:
        logger.warning(
            "Playwright not installed. Skipping Facebook browser scraping. "
            "Install: pip install playwright playwright-stealth && python -m playwright install chromium"
        )
        return ""
    except Exception as e:
        logger.error(f"Facebook discovery failed: {e}")
        return ""


def run_apify_discovery(niche: str, location: str, apify_token: str, output_dir: str) -> str:
    """Run Apify cloud scraping for Facebook groups (uses Apify API)."""
    logger.info("=" * 60)
    logger.info("PHASE 2.5: Apify Cloud Scraping")
    logger.info("=" * 60)

    try:
        import httpx

        client = httpx.Client(timeout=120)
        # Use Apify's Facebook Groups Scraper actor
        actor_id = "apify~facebook-groups-scraper"
        run_url = f"https://api.apify.com/v2/acts/{actor_id}/runs"

        search_query = f"{niche} {location}".strip() if location else niche
        payload = {
            "searchQueries": [search_query],
            "maxGroups": 100,
            "proxy": {"useApifyProxy": True},
        }
        headers = {
            "Authorization": f"Bearer {apify_token}",
            "Content-Type": "application/json",
        }

        logger.info(f"Starting Apify actor: {actor_id} for query: {search_query}")
        resp = client.post(run_url, json=payload, headers=headers, timeout=10)

        if resp.status_code in (200, 201):
            run_data = resp.json().get("data", {})
            run_id = run_data.get("id")
            if run_id:
                # Wait for completion (poll every 10s, max 5 min)
                import time as _time
                status_url = f"https://api.apify.com/v2/actor-runs/{run_id}"
                for _ in range(30):
                    _time.sleep(10)
                    status_resp = client.get(status_url, headers=headers)
                    status = status_resp.json().get("data", {}).get("status", "")
                    if status == "SUCCEEDED":
                        # Fetch results
                        dataset_id = status_resp.json().get("data", {}).get("defaultDatasetId")
                        if dataset_id:
                            items_url = f"https://api.apify.com/v2/datasets/{dataset_id}/items"
                            items_resp = client.get(items_url, headers=headers)
                            items = items_resp.json() if items_resp.status_code == 200 else []

                            # Convert to our Group format
                            from dataclasses import asdict as _asdict
                            groups = []
                            for item in items:
                                groups.append({
                                    "platform": "facebook",
                                    "name": item.get("name", ""),
                                    "url": item.get("url", ""),
                                    "description": item.get("description", ""),
                                    "members": item.get("membersCount", 0),
                                    "privacy": item.get("privacy", "unknown"),
                                    "discovered_via": "apify_scraper",
                                    "niche_relevance": 0.5,
                                    "location_match": False,
                                    "raw_snippet": "",
                                })

                            output_path = os.path.join(output_dir, "apify_results.json")
                            with open(output_path, "w") as f:
                                json.dump(groups, f, indent=2, ensure_ascii=False)
                            logger.info(f"Apify scraping: {len(groups)} groups found -> {output_path}")
                            return output_path
                        break
                    elif status in ("FAILED", "ABORTED", "TIMED-OUT"):
                        logger.warning(f"Apify run {run_id} ended with status: {status}")
                        break
                else:
                    logger.warning("Apify run timed out (5 min)")
        else:
            logger.warning(f"Apify API returned {resp.status_code}: {resp.text[:200]}")

    except ImportError:
        logger.warning("httpx not installed — skipping Apify")
    except Exception as e:
        logger.error(f"Apify discovery failed: {e}")

    return ""


def run_telegram_discovery(niche: str, location: str, config: dict, output_dir: str) -> str:
    """Run Telegram group discovery (requires Telethon session or falls back to Google dorking)."""
    logger.info("=" * 60)
    logger.info("PHASE 2.5: Telegram Discovery")
    logger.info("=" * 60)

    # Check for Telegram credentials
    telegram_config = config.get("telegram", {})
    session_path = telegram_config.get("session_path", "")
    api_id = telegram_config.get("api_id", 0)
    api_hash = telegram_config.get("api_hash", "")

    if not session_path or not api_id or not api_hash:
        logger.warning(
            "Telegram credentials not configured (session_path, api_id, api_hash). "
            "Attempting Google dorking for Telegram groups only (site:t.me). "
            "For full discovery, add Telegram credentials to config."
        )
        # Fall back to Google dorking for t.me links only
        try:
            from telegram_discoverer import GoogleDorkChannel
            dork_channel = GoogleDorkChannel(config)
            groups = dork_channel.discover(niche, location)

            if groups:
                output_path = os.path.join(output_dir, "telegram_results.json")
                with open(output_path, "w") as f:
                    json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)
                logger.info(f"Telegram Google dorking: {len(groups)} groups found -> {output_path}")
                return output_path
            else:
                logger.info("Telegram Google dorking: 0 groups found")
                return ""
        except Exception as e:
            logger.error(f"Telegram Google dorking failed: {e}")
            return ""

    try:
        import asyncio

        discoverer = TelegramDiscoverer(
            session_path=session_path,
            api_id=api_id,
            api_hash=api_hash,
            config=config,
        )
        groups = asyncio.run(discoverer.discover(niche, location))

        output_path = os.path.join(output_dir, "telegram_results.json")
        with open(output_path, "w") as f:
            json.dump([asdict(g) for g in groups], f, indent=2, ensure_ascii=False)

        logger.info(f"Telegram discovery: {len(groups)} groups found -> {output_path}")
        return output_path

    except ImportError:
        logger.warning(
            "Telethon not installed. Skipping full Telegram discovery. "
            "Install: pip install telethon"
        )
        return ""
    except Exception as e:
        logger.error(f"Telegram discovery failed: {e}")
        return ""


def merge_results(
    result_files: list[str],
    output_path: str,
    output_format: str = "both",
    min_members: int = 0,
    min_relevance: float = 0.0,
    min_posts_per_day: int = 0,
):
    """Merge all discovery results into final output."""
    logger.info("=" * 60)
    logger.info("PHASE 3: Merging Results")
    logger.info("=" * 60)

    manager = ResultManager()
    for path in result_files:
        if path and os.path.exists(path):
            manager.add_file(path)

    groups = manager.filter(
        min_members=min_members,
        min_relevance=min_relevance,
        min_posts_per_day=min_posts_per_day,
    )
    groups = manager.sort(groups, by="members")

    base, ext = os.path.splitext(output_path)
    if output_format in ("json", "both"):
        manager.export_json(groups, f"{base}.json")
    if output_format in ("csv", "both"):
        manager.export_csv(groups, f"{base}.csv")

    summary = manager.summary(groups)
    return summary, groups


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@click.command()
@click.option("--niche", required=True, help="Business niche to search for (e.g. 'dentist', 'realtor')")
@click.option("--location", default="", help="City/region (e.g. 'Chicago, IL')")
@click.option("--platforms", default="facebook,telegram", help="Comma-separated: facebook,telegram")
@click.option("--deep", is_flag=True, help="Enable deep discovery (sidebar/wiki mining)")
@click.option("--config", "config_path", default="config.json", help="Path to config file")
@click.option("--output", default="results", help="Output file base name")
@click.option("--format", "output_format", type=click.Choice(["json", "csv", "both"]), default="both")
@click.option("--output-dir", default=".", help="Directory for output files")
@click.option("--generate-queries", "generate_queries_flag", is_flag=True, help="Only generate and print search queries")
@click.option("--skip-google", is_flag=True, help="Skip Google dorking phase")
@click.option("--skip-facebook-browser", is_flag=True, help="Skip Facebook browser scraping")
@click.option("--skip-telegram", is_flag=True, help="Skip Telegram discovery")
@click.option("--min-members", default=0, type=int, help="Minimum member count filter (e.g. 500)")
@click.option("--min-relevance", default=0.0, type=float, help="Minimum relevance score 0-1 (e.g. 0.3)")
@click.option("--min-posts-per-day", default=0, type=int, help="Minimum posts per day filter (e.g. 10)")
@click.option("--telegram-bot-token", default="", help="Telegram bot token to send results to")
@click.option("--telegram-chat-id", default="", help="Telegram chat ID (auto-detected if empty)")
def main(
    niche, location, platforms, deep, config_path, output,
    output_format, output_dir, generate_queries_flag, skip_google, skip_facebook_browser,
    skip_telegram, min_members, min_relevance, min_posts_per_day,
    telegram_bot_token, telegram_chat_id,
):
    """
    Discover Facebook groups and Telegram groups for a business niche.

    Examples:

        python run_discovery.py --niche "dentist" --location "Chicago, IL"

        python run_discovery.py --niche "realtor" --platforms facebook --deep

        python run_discovery.py --niche "chiropractor" --location "Denver" --skip-facebook-browser
    """
    if generate_queries_flag:
        platform_str = platforms.split(",")[0] if "," not in platforms else "both"
        queries = generate_queries(niche, location, platform_str)
        click.echo(f"Generated {len(queries)} queries:\n")
        for q in queries:
            click.echo(f"  {q['query']}")
        return

    os.makedirs(output_dir, exist_ok=True)
    config = load_config(config_path)
    platform_list = [p.strip().lower() for p in platforms.split(",")]

    start_time = time.time()
    result_files = []

    click.echo(f"\n{'='*60}")
    click.echo(f"GROUP FINDER — Discovery Pipeline")
    click.echo(f"{'='*60}")
    click.echo(f"Niche:     {niche}")
    click.echo(f"Location:  {location or '(global)'}")
    click.echo(f"Platforms: {', '.join(platform_list)}")
    click.echo(f"Deep mode: {'yes' if deep else 'no'}")
    if min_members > 0:
        click.echo(f"Min members: {min_members:,}")
    if min_relevance > 0:
        click.echo(f"Min relevance: {min_relevance}")
    if min_posts_per_day > 0:
        click.echo(f"Min posts/day: {min_posts_per_day}")
    click.echo(f"{'='*60}\n")

    # Phase 1: Google dorking
    if not skip_google:
        plat_str = "both" if len(platform_list) > 1 else platform_list[0]
        path = run_google_dorking(niche, location, plat_str, config, output_dir)
        result_files.append(path)

    # Phase 2: Facebook browser scraping
    if "facebook" in platform_list and not skip_facebook_browser:
        path = run_facebook_discovery(niche, location, config, output_dir)
        if path:
            result_files.append(path)

    # Phase 2.5: Apify cloud scraping (if token configured)
    if "facebook" in platform_list:
        apify_token = config.get("apify_token") or os.getenv("APIFY_TOKEN")
        if apify_token:
            path = run_apify_discovery(niche, location, apify_token, output_dir)
            if path:
                result_files.append(path)
        else:
            logger.info("Apify token not configured — skipping cloud scraping (optional)")

    # Phase 3: Telegram discovery (Telethon + Google dorking for t.me)
    if "telegram" in platform_list and not skip_telegram:
        path = run_telegram_discovery(niche, location, config, output_dir)
        if path:
            result_files.append(path)

    # Phase 3: Merge
    output_path = os.path.join(output_dir, output)
    summary, groups = merge_results(
        result_files, output_path, output_format,
        min_members=min_members, min_relevance=min_relevance,
        min_posts_per_day=min_posts_per_day,
    )

    # Final report
    elapsed = time.time() - start_time
    click.echo(f"\n{'='*60}")
    click.echo(f"FINAL REPORT")
    click.echo(f"{'='*60}")
    click.echo(f"Total communities found:  {summary['total']}")
    click.echo(f"  Facebook groups:        {summary['facebook_groups']}")
    click.echo(f"  Telegram groups:        {summary.get('telegram_groups', 0)}")
    click.echo(f"  Location matched:       {summary['with_location_match']}")
    click.echo(f"  Avg relevance score:    {summary['avg_relevance']:.2f}")
    click.echo(f"  Discovery sources:      {', '.join(summary['discovery_sources'])}")
    if min_members > 0:
        click.echo(f"  Min members filter:     {min_members:,}")
    if min_relevance > 0:
        click.echo(f"  Min relevance filter:   {min_relevance}")
    if min_posts_per_day > 0:
        click.echo(f"  Min posts/day filter:   {min_posts_per_day}")
    # Show activity stats
    groups_with_activity = [g for g in groups if (g.posts_per_day or 0) > 0]
    if groups_with_activity:
        avg_ppd = sum(g.posts_per_day for g in groups_with_activity) / len(groups_with_activity)
        max_ppd = max(g.posts_per_day for g in groups_with_activity)
        click.echo(f"  Groups with activity:   {len(groups_with_activity)}")
        click.echo(f"  Avg posts/day:          {avg_ppd:.0f}")
        click.echo(f"  Max posts/day:          {max_ppd}")
    click.echo(f"  Time elapsed:           {elapsed:.0f}s")
    click.echo(f"{'='*60}")

    if summary.get("top_facebook"):
        click.echo(f"\nTop Facebook groups:")
        for g in summary["top_facebook"]:
            m = f"{g['members']:,}" if g["members"] else "N/A"
            click.echo(f"  - {g['name']} ({m} members)")
            click.echo(f"    {g['url']}")

    if summary.get("top_telegram"):
        click.echo(f"\nTop Telegram groups:")
        for g in summary["top_telegram"]:
            m = f"{g['members']:,}" if g["members"] else "N/A"
            click.echo(f"  - {g['name']} ({m} members)")
            click.echo(f"    {g['url']}")

    click.echo(f"\nResults saved to:")
    base = os.path.join(output_dir, output)
    if output_format in ("json", "both"):
        click.echo(f"  {base}.json")
    if output_format in ("csv", "both"):
        click.echo(f"  {base}.csv")

    # --- Send results to Telegram bot ---
    bot_token = telegram_bot_token or config.get("telegram_bot_token", "")
    chat_id = telegram_chat_id or config.get("telegram_chat_id", "")
    if bot_token and groups:
        click.echo(f"\nSending results to Telegram bot...")
        group_dicts = [asdict(g) for g in groups]
        ok = send_results_to_telegram(
            group_dicts,
            bot_token=bot_token,
            chat_id=chat_id,
            niche=niche,
            location=location,
        )
        if ok:
            click.echo("Results sent to Telegram bot successfully!")
        else:
            click.echo("Failed to send results to Telegram bot (check logs).")
    elif bot_token and not groups:
        click.echo("\nNo groups to send to Telegram bot.")


if __name__ == "__main__":
    main()
