#!/usr/bin/env python
"""Management CLI for OpenTofu Backend."""

import sys

from app.cli import CLI_COMMANDS
from app.core.logging import setup_logging


def print_help() -> None:
    """Print main help message with all available commands."""
    print("OpenTofu Backend Management CLI")
    print()
    print("Usage: manage.py <command> [options]")
    print()
    print("Available commands:")

    max_len = max(len(cmd) for cmd in CLI_COMMANDS.keys()) if CLI_COMMANDS else 0

    for command in sorted(CLI_COMMANDS.keys()):
        _, description = CLI_COMMANDS[command]
        print(f"  {command:<{max_len}}  {description}")

    print()
    print("For command-specific help:")
    print("  manage.py <command> --help")


def main() -> None:
    """Main CLI entry point."""
    setup_logging()

    if len(sys.argv) < 2:
        print_help()
        sys.exit(1)

    command = sys.argv[1]

    if command in ("-h", "--help", "help"):
        print_help()
        sys.exit(0)

    if command in CLI_COMMANDS:
        cli_func, _ = CLI_COMMANDS[command]
        cli_func(sys.argv[2:])
    else:
        print(f"Error: Unknown command '{command}'")
        print()
        print("Available commands: " + ", ".join(sorted(CLI_COMMANDS.keys())))
        print()
        print("Run 'manage.py --help' for more information")
        sys.exit(1)


if __name__ == "__main__":
    main()
