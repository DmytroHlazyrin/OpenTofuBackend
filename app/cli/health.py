"""Health check CLI commands."""

import argparse
import asyncio

from app.infrastructure import cache_provider, db_provider


async def check_health() -> None:
    """Check health of all services."""
    print("OpenTofu Backend - Health Check")
    print("=" * 50)
    print()

    print("📊 Database:", end=" ")
    try:
        db_healthy = await db_provider.health_check()
        if db_healthy:
            print("✅ Healthy")
        else:
            print("❌ Unhealthy")
    except Exception as e:
        print(f"❌ Error: {e}")

    print("💾 Redis:   ", end=" ")
    try:
        cache_healthy = await cache_provider.health_check()
        if cache_healthy:
            print("✅ Healthy")
        else:
            print("❌ Unhealthy")
    except Exception as e:
        print(f"❌ Error: {e}")

    print()
    print("=" * 50)


def cli(args: list[str]) -> None:
    """Health check CLI entry point."""
    parser = argparse.ArgumentParser(description="Check backend health")
    parser.parse_args(args)

    asyncio.run(check_health())
