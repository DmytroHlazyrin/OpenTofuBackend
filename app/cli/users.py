"""User management CLI commands."""

import asyncio
import sys

from app.core.logging import get_logger
from app.core.permissions import UserRole
from app.infrastructure import db_provider
from app.services.auth_service import AuthService

logger = get_logger(__name__)


async def create_user(
    username: str, password: str, role: str, is_active: bool = True
) -> None:
    """Create a new user."""
    try:
        user_role = UserRole(role)
    except ValueError:
        print(f"❌ Error: Invalid role '{role}'")
        print(f"   Valid roles: {', '.join([r.value for r in UserRole])}")
        sys.exit(1)

    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            existing = await auth_service.user_repository.get_by_username(username)
            if existing:
                print(f"❌ Error: User '{username}' already exists")
                sys.exit(1)

            user = await auth_service.create_user(
                username=username,
                password=password,
                role=user_role,
                is_active=is_active,
            )

            status = "✅ active" if is_active else "⚠️  inactive"
            print("✅ User created successfully!")
            print(f"   Username: {user.username}")
            print(f"   Role:     {user.role.value}")
            print(f"   Status:   {status}")

        except ValueError as e:
            print(f"❌ Error: {e}")
            sys.exit(1)
        except Exception as e:
            logger.error(f"Failed to create user: {e}", exc_info=True)
            print(f"❌ Error: Failed to create user - {e}")
            sys.exit(1)


async def list_users() -> None:
    """List all users."""
    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            users = await auth_service.user_repository.get_all()

            if not users:
                print("No users found.")
                return

            print()
            print("=" * 80)
            print(f"{'Username':<20} {'Role':<15} {'Status':<10} {'Created':<30}")
            print("=" * 80)

            for user in users:
                status = "active" if user.is_active else "inactive"
                created = user.created_at.strftime("%Y-%m-%d %H:%M:%S")
                user_line = (
                    f"{user.username:<20} {user.role.value:<15} "
                    f"{status:<10} {created:<30}"
                )
                print(user_line)

            print("=" * 80)
            print(f"Total users: {len(users)}")
            print()

        except Exception as e:
            logger.error(f"Failed to list users: {e}", exc_info=True)
            print(f"❌ Error: Failed to list users - {e}")
            sys.exit(1)


async def delete_user(username: str, force: bool = False) -> None:
    """Delete a user."""
    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            user = await auth_service.user_repository.get_by_username(username)

            if not user:
                print(f"❌ Error: User '{username}' not found")
                sys.exit(1)

            if not force:
                confirm = input(
                    f"⚠️  Are you sure you want to delete user '{username}'? (yes/no): "
                )
                if confirm.lower() != "yes":
                    print("❌ Deletion cancelled")
                    sys.exit(0)

            await auth_service.user_repository.delete(user)
            print(f"✅ User '{username}' deleted successfully")

        except Exception as e:
            logger.error(f"Failed to delete user: {e}", exc_info=True)
            print(f"❌ Error: Failed to delete user - {e}")
            sys.exit(1)


async def change_password(username: str, new_password: str) -> None:
    """Change user password."""
    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            user = await auth_service.user_repository.get_by_username(username)

            if not user:
                print(f"❌ Error: User '{username}' not found")
                sys.exit(1)

            await auth_service.change_password(user, new_password)
            print(f"✅ Password changed successfully for user '{username}'")

        except Exception as e:
            logger.error(f"Failed to change password: {e}", exc_info=True)
            print(f"❌ Error: Failed to change password - {e}")
            sys.exit(1)


async def change_role(username: str, new_role: str) -> None:
    """Change user role."""
    try:
        user_role = UserRole(new_role)
    except ValueError:
        print(f"❌ Error: Invalid role '{new_role}'")
        print(f"   Valid roles: {', '.join([r.value for r in UserRole])}")
        sys.exit(1)

    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            user = await auth_service.user_repository.get_by_username(username)

            if not user:
                print(f"❌ Error: User '{username}' not found")
                sys.exit(1)

            old_role = user.role.value
            user.role = user_role
            await session.commit()

            print(f"✅ Role changed successfully for user '{username}'")
            print(f"   Old role: {old_role}")
            print(f"   New role: {user_role.value}")

        except Exception as e:
            logger.error(f"Failed to change role: {e}", exc_info=True)
            print(f"❌ Error: Failed to change role - {e}")
            sys.exit(1)


async def toggle_active(username: str) -> None:
    """Activate or deactivate a user."""
    async with db_provider.get_session() as session:
        auth_service = AuthService(session)

        try:
            user = await auth_service.user_repository.get_by_username(username)

            if not user:
                print(f"❌ Error: User '{username}' not found")
                sys.exit(1)

            if user.is_active:
                await auth_service.deactivate_user(user)
                print(f"✅ User '{username}' deactivated")
            else:
                await auth_service.activate_user(user)
                print(f"✅ User '{username}' activated")

        except Exception as e:
            logger.error(f"Failed to toggle active status: {e}", exc_info=True)
            print(f"❌ Error: Failed to toggle active status - {e}")
            sys.exit(1)


def cli(args: list[str]) -> None:
    """CLI entry point for user management commands."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Manage OpenTofu Backend users",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Create an admin user
  manage.py users create admin password123 --role admin

  # Create a regular user
  manage.py users create dev_user dev_pass --role user

  # List all users
  manage.py users list

  # Change password
  manage.py users change-password admin_user new_password

  # Change role
  manage.py users change-role dev_user admin

  # Toggle active/inactive
  manage.py users toggle-active dev_user

  # Delete user
  manage.py users delete old_user --force
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Create user command
    create_parser = subparsers.add_parser("create", help="Create a new user")
    create_parser.add_argument("username", help="Username")
    create_parser.add_argument("password", help="Password")
    create_parser.add_argument(
        "--role",
        "-r",
        choices=[r.value for r in UserRole],
        default="user",
        help="User role (default: user)",
    )
    create_parser.add_argument(
        "--inactive",
        action="store_true",
        help="Create user as inactive",
    )

    # List users command
    subparsers.add_parser("list", help="List all users")

    # Delete user command
    delete_parser = subparsers.add_parser("delete", help="Delete a user")
    delete_parser.add_argument("username", help="Username to delete")
    delete_parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Force deletion without confirmation",
    )

    # Change password command
    password_parser = subparsers.add_parser(
        "change-password", help="Change user password"
    )
    password_parser.add_argument("username", help="Username")
    password_parser.add_argument("new_password", help="New password")

    # Change role command
    role_parser = subparsers.add_parser("change-role", help="Change user role")
    role_parser.add_argument("username", help="Username")
    role_parser.add_argument(
        "new_role",
        choices=[r.value for r in UserRole],
        help="New role",
    )

    # Toggle active command
    toggle_parser = subparsers.add_parser(
        "toggle-active",
        help="Activate or deactivate a user",
    )
    toggle_parser.add_argument("username", help="Username")

    parsed_args = parser.parse_args(args)

    if not parsed_args.command:
        parser.print_help()
        sys.exit(1)

    # Execute command
    if parsed_args.command == "create":
        asyncio.run(
            create_user(
                username=parsed_args.username,
                password=parsed_args.password,
                role=parsed_args.role,
                is_active=not parsed_args.inactive,
            )
        )
    elif parsed_args.command == "list":
        asyncio.run(list_users())
    elif parsed_args.command == "delete":
        asyncio.run(delete_user(username=parsed_args.username, force=parsed_args.force))
    elif parsed_args.command == "change-password":
        asyncio.run(
            change_password(
                username=parsed_args.username, new_password=parsed_args.new_password
            )
        )
    elif parsed_args.command == "change-role":
        asyncio.run(
            change_role(username=parsed_args.username, new_role=parsed_args.new_role)
        )
    elif parsed_args.command == "toggle-active":
        asyncio.run(toggle_active(username=parsed_args.username))
