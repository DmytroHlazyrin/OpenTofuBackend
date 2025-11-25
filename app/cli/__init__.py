"""CLI commands for OpenTofu Backend management."""

from collections.abc import Callable

CLI_COMMANDS: dict[str, tuple[Callable, str]] = {}


def register_command(name: str, description: str) -> Callable:
    """Decorator to register CLI commands.

    Args:
        name: Command name
        description: Command description for help text
    """

    def decorator(func: Callable) -> Callable:
        CLI_COMMANDS[name] = (func, description)
        return func

    return decorator


from app.cli.health import cli as health_cli
from app.cli.users import cli as users_cli

register_command("health", "Check backend health (database, cache, etc.)")(health_cli)
register_command("users", "Manage users (create, list, delete, etc.)")(users_cli)

__all__ = ["CLI_COMMANDS", "health_cli", "register_command", "users_cli"]
