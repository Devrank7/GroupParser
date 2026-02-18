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


def merge_results(result_files: list[str], output_path: str, output_format: str = "both"):
    """Merge all discovery results into final output."""
    logger.info("=" * 60)
    logger.info("PHASE 3: Merging Results")
    logger.info("=" * 60)

    manager = ResultManager()
    for path in result_files:
        if path and os.path.exists(path):
            manager.add_file(path)

    groups = manager.filter()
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
def main(
    niche, location, platforms, deep, config_path, output,
    output_format, output_dir, generate_queries_flag, skip_google, skip_facebook_browser,
):
    """
    Discover Facebook groups and Telegram groups for a business niche.

    Examples:

        python run_discovery.py --niche "dentist" --location "Chicago, IL"

        python run_discovery.py --niche "realtor" --platforms facebook --deep

        python run_discovery.py --niche "chiropractor" --location "Denver" --skip-facebook-browser
    """
    if generate_queries_flag:
        queries = generate_queries(niche, location, platforms.split(",")[0] if "," not in platforms else "both")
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

    # Phase 3: Merge
    output_path = os.path.join(output_dir, output)
    summary, groups = merge_results(result_files, output_path, output_format)

    # Final report
    elapsed = time.time() - start_time
    click.echo(f"\n{'='*60}")
    click.echo(f"FINAL REPORT")
    click.echo(f"{'='*60}")
    click.echo(f"Total communities found:  {summary['total']}")
    click.echo(f"  Facebook groups:        {summary['facebook_groups']}")
    click.echo(f"  Location matched:       {summary['with_location_match']}")
    click.echo(f"  Avg relevance score:    {summary['avg_relevance']:.2f}")
    click.echo(f"  Discovery sources:      {', '.join(summary['discovery_sources'])}")
    click.echo(f"  Time elapsed:           {elapsed:.0f}s")
    click.echo(f"{'='*60}")

    if summary.get("top_facebook"):
        click.echo(f"\nTop Facebook groups:")
        for g in summary["top_facebook"]:
            m = f"{g['members']:,}" if g["members"] else "N/A"
            click.echo(f"  - {g['name']} ({m} members)")
            click.echo(f"    {g['url']}")

    click.echo(f"\nResults saved to:")
    base = os.path.join(output_dir, output)
    if output_format in ("json", "both"):
        click.echo(f"  {base}.json")
    if output_format in ("csv", "both"):
        click.echo(f"  {base}.csv")


if __name__ == "__main__":
    main()
