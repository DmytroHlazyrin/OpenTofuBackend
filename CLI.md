# Management CLI

OpenTofu Backend includes a management CLI (`manage.py`) for administrative tasks.

## Quick Start

```bash
# Show available commands
docker compose exec app python manage.py

# Show help for specific command
docker compose exec app python manage.py users --help
docker compose exec app python manage.py health --help
```

## Makefile Shortcuts

Convenient shortcuts are available in the Makefile:

```bash
# Create user
make user-create USERNAME=admin PASSWORD=admin123 ROLE=admin

# List users
make user-list

# Change password
make user-change-password USERNAME=admin PASSWORD=newpass

# Change role
make user-change-role USERNAME=user ROLE=admin

# Toggle active/inactive status
make user-toggle USERNAME=user

# Delete user
make user-delete USERNAME=old_user [FORCE=true]

# Health check
make health
```

## Direct CLI Usage

### User Management

```bash
# Create user with specific role
docker compose exec app python manage.py users create <username> <password> --role <admin|user|readonly>

# Create inactive user
docker compose exec app python manage.py users create <username> <password> --role user --inactive

# Force override existing user
docker compose exec app python manage.py users create <username> <password> --role admin --force

# List all users
docker compose exec app python manage.py users list

# Delete user
docker compose exec app python manage.py users delete <username>

# Force delete without confirmation
docker compose exec app python manage.py users delete <username> --force

# Change password
docker compose exec app python manage.py users change-password <username> <new_password>

# Change role
docker compose exec app python manage.py users change-role <username> <new_role>

# Toggle active/inactive status
docker compose exec app python manage.py users toggle-active <username>
```

### Health Check

```bash
# Check backend health
docker compose exec app python manage.py health
```

## User Roles

- **admin**: Full access (state operations + admin operations)
- **user**: State operations only
- **readonly**: Read-only access to states

See [RBAC.md](RBAC.md) for detailed permissions.

## Adding New Commands

The CLI uses a dynamic command registration system. To add a new command:

1. Create a new file in `app/cli/` (e.g., `app/cli/mycommand.py`)
2. Import `register_command` from `app.cli`
3. Define your command function
4. Register it with the decorator

Example:

```python
# app/cli/mycommand.py
import argparse
from app.cli import register_command

@register_command("mycommand", "Description of my command")
def cli(args):
    """Command entry point."""
    if isinstance(args, argparse.ArgumentParser):
        # Define arguments
        args.add_argument("--option", help="An option")
        return
    
    # Command logic
    print(f"Running mycommand with option: {args.option}")
```

3. Import in `app/cli/__init__.py`:

```python
from app.cli.mycommand import cli as mycommand_cli
register_command("mycommand", "Description")(mycommand_cli)
```

The command will automatically appear in `manage.py --help` output.

## Architecture

```
manage.py              # Main CLI entry point
app/cli/
├── __init__.py       # CLI registration system
├── users.py          # User management
└── health.py         # Health check
```

The CLI is designed to work both inside and outside Docker containers.
