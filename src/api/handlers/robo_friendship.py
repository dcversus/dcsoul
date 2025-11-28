import logging
import os
from typing import Optional

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from src.core.tools.robo_friendship_tool import RoboFriendshipTool
from src.core.types.shared_types import JSONValue

"""
Robo-Friendship Handler
=======================

Handler for robo-friendship commands and rumors management.
Implements PRP-000 Robo-Friendship functionality for cross-bot communication.
"""


logger = logging.getLogger(__name__)
router = Router()

# Get admin IDs from environment
admin_ids_env = os.getenv("TG_ADMIN_IDS") or os.getenv("ADMIN_IDS", "")
ADMIN_IDS = [int(id.strip()) for id in admin_ids_env.split(",") if id.strip()]


async def is_admin(user_id: int) -> bool:
    """Check if user is an admin.

    Args:
        user_id: User ID to check

    Returns:
        True if user is admin
    """
    return user_id in ADMIN_IDS


@router.message(F.text.startswith("/robofriend"))
async def handle_robo_friend_add(message: Message, __state: FSMContext):
    """Handle robo-friend addition command (admin only)."""
    user_id = message.from_user.id if message.from_user else 0

    if not is_admin(user_id):
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators."
        )
        return

    try:
        # Parse command arguments
        command_parts = (message.text or "").split()
        if len(command_parts) < 3:
            await message.reply(
                "🤖 **Add Robo-Friend**\n\n"
                "Usage: `/robofriend <base_url> <name>`\n\n"
                "Example: `/robofriend https://bot.example.com MyFriendBot`\n\n"
                "• `<base_url>`: Base URL of the target bot instance\n"
                "• `<name>`: Name/identifier for the robo-friend"
            )
            return

        base_url = command_parts[1]
        name = " ".join(command_parts[2:])  # Allow names with spaces

        # Validate base URL
        if not base_url.startswith(("http://", "https://")):
            await message.reply(
                "⚠️ **Invalid URL**\n\nBase URL must start with `http://` or `https://`"
            )
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=True)

        # Add robo-friend
        result = await tool.add_robo_friend(base_url, name)

        if result["success"]:
            response = "✅ **Robo-Friend Added Successfully!**\n\n"
            if result["friendship"]:
                friend = result["friendship"]
                response += f"🤖 **Name:** {friend['name']}\n"
                response += f"🌐 **Base URL:** {friend['base_url']}\n"
                response += f"🆔 **Friendship ID:** `{friend['id']}`\n"
                response += f"📊 **Status:** {friend['status']}\n"
                response += f"🕐 **Created:** {friend['created_at']}\n\n"
            response += (
                "The robo-friend will attempt to establish connection and sync rumors."
            )
        else:
            response = "❌ **Failed to Add Robo-Friend**\n\n"
            response += f"Error: {result['message']}"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error adding robo-friend: {e}")
        await message.reply(
            "❌ **Add Failed**\n\nFailed to add robo-friend. Please try again later."
        )


@router.message(F.text.startswith("/unrobofriend"))
async def handle_robo_friend_remove(message: Message, __state: FSMContext):
    """Handle robo-friend removal command (admin only)."""
    user_id = message.from_user.id if message.from_user else 0

    if not is_admin(user_id):
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators."
        )
        return

    try:
        # Parse friendship ID
        command_parts = (message.text or "").split()
        if len(command_parts) < 2:
            await message.reply(
                "🤖 **Remove Robo-Friend**\n\n"
                "Usage: `/unrobofriend <friendship_id>`\n\n"
                "Example: `/unrobofriend 123`\n\n"
                "Get friendship IDs from `/robo_friends` command"
            )
            return

        try:
            friendship_id = int(command_parts[1])
        except ValueError:
            await message.reply("⚠️ **Invalid ID. Please use a numeric friendship ID.**")
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=True)

        # Remove robo-friend
        result = await tool.remove_robo_friend(friendship_id)

        if result["success"]:
            response = "✅ **Robo-Friend Removed Successfully**\n\n"
            response += f"🆔 **Removed Friendship ID:** `{friendship_id}`\n\n"
            response += "The robo-friend connection has been terminated."
        else:
            response = "❌ **Failed to Remove Robo-Friend**\n\n"
            response += f"Error: {result['message']}"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error removing robo-friend: {e}")
        await message.reply(
            "❌ **Remove Failed**\n\n"
            "Failed to remove robo-friend. Please try again later."
        )


@router.message(F.text.startswith("/block_robofriend"))
async def handle_robo_friend_block(message: Message, __state: FSMContext):
    """Handle robo-friend block command (admin only)."""
    user_id = message.from_user.id if message.from_user else 0

    if not is_admin(user_id):
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators."
        )
        return

    try:
        # Parse arguments
        command_parts = (message.text or "").split()
        if len(command_parts) < 3:
            await message.reply(
                "🚫 **Block Robo-Friend**\n\n"
                "Usage: `/block_robofriend <friendship_id> <reason>`\n\n"
                'Example: `/block_robofriend 123 "Spam rumors"`\n\n'
                "• `<friendship_id>`: Numeric ID of the friendship\n"
                "• `<reason>`: Reason for blocking (in quotes if contains spaces)"
            )
            return

        try:
            friendship_id = int(command_parts[1])
        except ValueError:
            await message.reply("⚠️ **Invalid ID. Please use a numeric friendship ID.**")
            return

        reason = " ".join(command_parts[2:])  # Allow reasons with spaces

        if len(reason.strip()) < 3:
            await message.reply(
                "⚠️ **Reason too short. Please provide a meaningful reason.**"
            )
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=True)

        # Block robo-friend
        result = await tool.block_robo_friend(friendship_id, reason)

        if result["success"]:
            response = "✅ **Robo-Friend Blocked Successfully**\n\n"
            response += f"🆔 **Blocked Friendship ID:** `{friendship_id}`\n"
            response += f"📝 **Reason:** {reason}\n\n"
            response += "The robo-friend will no longer receive updates or rumors."
        else:
            response = "❌ **Failed to Block Robo-Friend**\n\n"
            response += f"Error: {result['message']}"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error blocking robo-friend: {e}")
        await message.reply(
            "❌ **Block Failed**\n\n"
            "Failed to block robo-friend. Please try again later."
        )


@router.message(F.text.startswith("/unblock_robofriend"))
async def handle_robo_friend_unblock(message: Message, __state: FSMContext):
    """Handle robo-friend unblock command (admin only)."""
    user_id = message.from_user.id if message.from_user else 0

    if not is_admin(user_id):
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators."
        )
        return

    try:
        # Parse friendship ID
        command_parts = (message.text or "").split()
        if len(command_parts) < 2:
            await message.reply(
                "🤖 **Unblock Robo-Friend**\n\n"
                "Usage: `/unblock_robofriend <friendship_id>`\n\n"
                "Example: `/unblock_robofriend 123`\n\n"
                "Get friendship IDs from `/robo_friends` command"
            )
            return

        try:
            friendship_id = int(command_parts[1])
        except ValueError:
            await message.reply("⚠️ **Invalid ID. Please use a numeric friendship ID.**")
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=True)

        # Unblock robo-friend
        result = await tool.unblock_robo_friend(friendship_id)

        if result["success"]:
            response = "✅ **Robo-Friend Unblocked Successfully**\n\n"
            response += f"🆔 **Unblocked Friendship ID:** `{friendship_id}`\n\n"
            response += "The robo-friend can now receive updates and rumors again."
        else:
            response = "❌ **Failed to Unblock Robo-Friend**\n\n"
            response += f"Error: {result['message']}"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error unblocking robo-friend: {e}")
        await message.reply(
            "❌ **Unblock Failed**\n\n"
            "Failed to unblock robo-friend. Please try again later."
        )


@router.message(F.text.startswith("/robo_friends"))
async def handle_robo_friends_list(message: Message, __state: FSMContext):
    """Handle robo-friends list command (friends and admins only)."""
    user_id = message.from_user.id if message.from_user else 0

    # Check if user is admin or friend
    is_user_admin = is_admin(user_id)
    if not is_user_admin:
        # TODO: Add friend check when friend system is implemented
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators and friends."
        )
        return

    try:
        # Parse optional status filter
        command_parts = (message.text or "").split()
        status_filter = None
        if len(command_parts) > 1:
            status_filter = command_parts[1].lower()

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=is_user_admin)

        # Get robo-friends list
        result = await tool.get_robo_friends(status=status_filter, limit=20)

        friends = result["friends"]
        total = result["total"]
        hidden_count = result["hidden_count"]
        stats = result["stats"]

        if not friends:
            response = "🤖 **Robo-Friends List**\n\n"
            response += "No robo-friends found matching your criteria.\n\n"

            if is_user_admin:
                response += "💡 **Admin Tip:** Add robo-friends with `/robofriend <base_url> <name>`"
        else:
            response = f"🤖 **Robo-Friends List** ({total} total"
            if hidden_count > 0:
                response += f", {hidden_count} hidden"
            response += ")\n\n"

            for i, friend in enumerate(friends, 1):
                status_emoji = {
                    "pending": "⏳",
                    "active": "✅",
                    "blocked": "🚫",
                    "error": "❌",
                }.get(friend["status"], "❓")

                response += f"{i}. {status_emoji} **{friend['name']}**\n"
                response += f"   🆔 ID: `{friend['id']}`\n"
                response += f"   🌐 URL: {friend['base_url']}\n"
                response += f"   📊 Status: {friend['status']}\n"
                response += f"   🕐 Created: {friend['created_at']}\n"

                if friend.get("last_summary"):
                    response += f"   📝 Latest: {friend['last_summary'][:100]}{'...' if len(friend['last_summary']) > 100 else ''}\n"

                if friend.get("block_reason"):
                    response += f"   🚫 Blocked: {friend['block_reason']}\n"

                response += "\n"

            # Add stats summary
            response += "📊 **Statistics**\n"
            response += f"• Total: {stats['total_friends']}\n"
            response += f"• Active: {stats['active_friends']}\n"
            response += f"• Blocked: {stats['blocked_friends']}\n"
            response += f"• Pending: {stats['pending_friends']}\n"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error listing robo-friends: {e}")
        await message.reply(
            "❌ **List Failed**\n\n"
            "Failed to retrieve robo-friends list. Please try again later."
        )


@router.message(F.text.startswith("/rumors"))
async def handle_rumors(message: Message, __state: FSMContext):
    """Handle rumors command (friends and admins only)."""
    user_id = message.from_user.id if message.from_user else 0

    # Check if user is admin or friend
    is_user_admin = is_admin(user_id)
    if not is_user_admin:
        # TODO: Add friend check when friend system is implemented
        await message.reply(
            "⚠️ **Access Denied**\n\nThis command is only available to administrators and friends."
        )
        return

    try:
        # Parse optional filters
        command_parts = (message.text or "").split()
        friendship_id = None
        platform = None
        limit = 20

        if len(command_parts) > 1:
            try:
                friendship_id = int(command_parts[1])
            except ValueError:
                # Might be platform filter instead
                platform = command_parts[1].lower()

        if len(command_parts) > 2 and friendship_id is None:
            try:
                friendship_id = int(command_parts[2])
            except ValueError:
                platform = command_parts[2].lower()

        if len(command_parts) > 3 and command_parts[3].isdigit():
            limit = min(int(command_parts[3]), 50)  # Max 50 rumors

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=is_user_admin)

        # Get rumors
        rumors = await tool.get_rumors(
            friendship_id=friendship_id, platform=platform, limit=limit
        )

        if not rumors:
            response = "📝 **Latest Rumors**\n\n"
            response += "No rumors found matching your criteria.\n\n"
            response += "💡 **Tip:** Rumors are updated when robo-friends sync their conversations."
        else:
            response = f"📝 **Latest Rumors** ({len(rumors)} shown)\n\n"

            for i, rumor in enumerate(rumors, 1):
                platform_emoji = {"telegram": "✈️", "discord": "💬", "web": "🌐"}.get(
                    rumor["platform"], "❓"
                )

                response += f"{i}. {platform_emoji} **{rumor['room_name']}**\n"
                response += f"   🆔 Friendship ID: `{rumor['friendship_id']}`\n"
                response += f"   🏠 Room ID: `{rumor['room_id']}`\n"
                response += f"   🕐 Time: {rumor['timestamp']}\n"
                response += f"   📝 Summary: {rumor['last_summary'][:200]}{'...' if len(rumor['last_summary']) > 200 else ''}\n"

                if rumor.get("agent_vad_reaction"):
                    response += f"   🎭 Reaction: {rumor['agent_vad_reaction']}\n"

                response += "\n"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error getting rumors: {e}")
        await message.reply(
            "❌ **Rumors Failed**\n\nFailed to retrieve rumors. Please try again later."
        )


@router.message(F.text.startswith("/link"))
async def handle_account_link(message: Message, __state: FSMContext):
    """Handle account linking command with PIN verification."""
    user_id = message.from_user.id if message.from_user else 0

    try:
        # Parse platform
        command_parts = (message.text or "").split()
        if len(command_parts) < 2:
            await message.reply(
                "🔗 **Link Account**\n\n"
                "Usage: `/link <platform>`\n\n"
                "Available platforms:\n"
                "• `telegram` - Link with Telegram account\n"
                "• `discord` - Link with Discord account\n"
                "• `web` - Link with web account\n\n"
                "The bot will generate a 6-digit PIN code that you'll need to enter on the target platform."
            )
            return

        platform = command_parts[1].lower()
        valid_platforms = ["telegram", "discord", "web"]

        if platform not in valid_platforms:
            await message.reply(
                f"⚠️ **Invalid Platform**\n\n"
                f"Valid platforms are: {', '.join(valid_platforms)}"
            )
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=False)

        # Create account link request
        result = await tool.create_account_link(platform)

        if result["success"] and result["pin_code"]:
            response = "✅ **Account Link Request Created**\n\n"
            response += f"🔗 **Target Platform:** {platform.title()}\n"
            response += f"🔢 **PIN Code:** `{result['pin_code']}`\n"
            response += f"⏰ **Expires:** {result['expires_at']}\n\n"
            response += f"Enter this PIN code on your {platform.title()} account to complete the linking.\n\n"
            response += "💡 **Tip:** The PIN expires in 24 hours. Keep it secure!"
        else:
            response = "❌ **Link Request Failed**\n\n"
            response += f"Error: {result['message']}"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error creating account link: {e}")
        await message.reply(
            "❌ **Link Failed**\n\n"
            "Failed to create account link request. Please try again later."
        )


@router.message(F.text.startswith("/unlink"))
async def handle_account_unlink(message: Message, __state: FSMContext):
    """Handle account unlinking command."""
    user_id = message.from_user.id if message.from_user else 0

    try:
        # TODO: Implement unlink functionality when service supports it
        # For now, show linked accounts
        tool = RoboFriendshipTool(user_id=user_id, is_admin=False)

        # Get linked accounts
        linked_accounts = await tool.get_linked_accounts()

        if not linked_accounts:
            await message.reply(
                "🔗 **Linked Accounts**\n\n"
                "You don't have any linked accounts.\n\n"
                "Link accounts with `/link <platform>`"
            )
            return

        response = "🔗 **Your Linked Accounts**\n\n"
        for i, account in enumerate(linked_accounts, 1):
            platform_emoji = {"telegram": "✈️", "discord": "💬", "web": "🌐"}.get(
                account["platform"], "❓"
            )

            response += f"{i}. {platform_emoji} **{account['platform'].title()}**\n"
            response += f"   🆔 Platform User ID: `{account['platform_user_id']}`\n"
            response += f"   🕐 Linked: {account['linked_at']}\n"
            response += f"   ⭐ Primary: {'Yes' if account['is_primary'] else 'No'}\n\n"

        response += "💡 **Tip:** Use `/link <platform>` to link more accounts.\n"
        response += (
            "⚠️ **Note:** Account unlinking will be available in a future update."
        )

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error handling unlink: {e}")
        await message.reply(
            "❌ **Unlink Failed**\n\n"
            "Failed to retrieve linked accounts. Please try again later."
        )


@router.message(F.text.startswith("/verify_pin"))
async def handle_pin_verification(message: Message, __state: FSMContext):
    """Handle PIN verification command."""
    user_id = message.from_user.id if message.from_user else 0

    try:
        # Parse PIN code
        command_parts = (message.text or "").split()
        if len(command_parts) < 2:
            await message.reply(
                "🔢 **Verify PIN**\n\n"
                "Usage: `/verify_pin <pin_code>`\n\n"
                "Example: `/verify_pin 123456`\n\n"
                "Enter the 6-digit PIN code you received on the other platform."
            )
            return

        pin_code = command_parts[1]

        # Validate PIN format
        if not pin_code.isdigit() or len(pin_code) != 6:
            await message.reply(
                "⚠️ **Invalid PIN Format**\n\n"
                "PIN code must be exactly 6 digits (e.g., 123456)"
            )
            return

        # Get robo-friendship tool
        tool = RoboFriendshipTool(user_id=user_id, is_admin=False)

        # Verify PIN
        result = await tool.verify_account_link(pin_code)

        if result["success"]:
            response = "✅ **Account Linking Successful!**\n\n"
            response += f"🔢 **PIN Verified:** {pin_code}\n"
            response += "Your accounts are now linked. You can now access features across platforms.\n\n"
            response += "💡 **Tip:** Use `/unlink` to see all your linked accounts."
        else:
            response = "❌ **PIN Verification Failed**\n\n"
            response += f"Error: {result['message']}\n\n"
            response += "Please check:\n"
            response += "• PIN code is correct\n"
            response += "• PIN hasn't expired\n"
            response += "• You're using the correct account"

        await message.reply(response)

    except Exception as e:
        logger.error(f"Error verifying PIN: {e}")
        await message.reply(
            "❌ **Verification Failed**\n\n"
            "Failed to verify PIN. Please try again later."
        )


def create_help_response() -> str:
    """Create help response for robo-friendship commands."""
    return (
        "🤖 **Robo-Friendship Help**\n\n"
        "**Admin Commands:**\n"
        "• `/robofriend <base_url> <name>` - Add robo-friend\n"
        "• `/unrobofriend <id>` - Remove robo-friend\n"
        "• `/block_robofriend <id> <reason>` - Block robo-friend\n"
        "• `/unblock_robofriend <id>` - Unblock robo-friend\n\n"
        "**Friend & Admin Commands:**\n"
        "• `/robo_friends [status]` - List robo-friends\n"
        "• `/rumors [id] [platform] [limit]` - View latest rumors\n\n"
        "**Account Linking:**\n"
        "• `/link <platform>` - Link account with PIN\n"
        "• `/verify_pin <pin>` - Verify PIN code\n"
        "• `/unlink` - View linked accounts\n\n"
        "**Platforms:** `telegram`, `discord`, `web`\n\n"
        "Use `/help` for general bot help."
    )


def create_error_response(error_message: str) -> dict:
    """Create a standardized error response."""
    return {"success": False, "error": error_message, "data": None}


def create_success_response(
    data: Optional[JSONValue] = None, message: str = "Success"
) -> dict:
    """Create a standardized success response."""
    return {"success": True, "message": message, "data": data}
