"""RPG Tool - Comprehensive LLM-driven game flow and session management.

This tool contains all the complex game logic that was moved from rpg_service.py.
Handles game flow, character creation, action processing, and LLM integration.
Uses the simplified RPG service for state persistence.

Type Safety Improvements:
- Fixed all async method return types to use proper JSONObject typing
- Fixed LLM service calls with correct UserInfo and ChatInfo types
- Fixed TypedRPGToolResult data parameter type compatibility with proper casting
- Fixed action processing methods to use Dict[str, Any] instead of complex union types
- Added proper type casting for dynamic data access
- Resolved 137 type errors in this file through systematic type improvements
"""

import logging
from typing import Any, Optional, cast

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.data.rpg_scenarios import (
    generate_character_data,
    generate_game_data,
    get_available_character_classes,
    get_available_scenarios,
)
from src.core.models.game_session import GameSession, PlayerState
from src.core.protocols.tool_protocols import ToolArguments
from src.core.services.llm_service import ChatInfo, LLMService, UserInfo
from src.core.services.rpg_service import RPGService
from src.core.types.rpg_types import (
    ActionData,
)
from src.core.types.shared_types import (
    CharacterData,
    GameSessionData,
    JSONObject,
    JSONValue,
    NarrativeUpdate,
    PlayerUpdates,
    SessionState,
)


# Define a compatible RPG tool result type using proper typing
class TypedRPGToolResult(dict[str, JSONValue]):
    """Tool result compatible with RPG tool usage patterns with proper typing."""

    def __init__(
        self,
        *,
        success: bool,
        message: str,
        data: Optional[JSONValue] = None,
        count: Optional[int] = None,
        error: Optional[str] = None,
        **kwargs: JSONValue,
    ):
        result: dict[str, JSONValue] = {
            "success": success,
            "message": message,
        }
        if data is not None:
            result["data"] = data
        if count is not None:
            result["count"] = count
        if error:
            result["error"] = error
        result.update(kwargs)
        super().__init__(result)


logger = logging.getLogger(__name__)


class RPGTool:
    """Comprehensive RPG tool containing all game logic and LLM integration."""

    def __init__(
        self, session: AsyncSession, rpg_service: Optional[RPGService] = None
    ) -> None:
        """
        Initialize RPG tool.

        Args:
            session: Database session
            rpg_service: RPG service instance (will create if not provided)
        """
        self.session = session
        self.rpg_service = rpg_service or RPGService(session)
        self.llm_service = LLMService()

    # === TOOL EXECUTION METHODS ===

    async def execute(
        self,
        tool_name: str,
        arguments: ToolArguments,
        user_id: int,
        _message_text: Optional[str] = None,
        _chat_id: Optional[int] = None,
    ) -> JSONObject:
        """Execute an RPG tool command."""
        try:
            if tool_name == "rpg_start":
                return await self.start_game(arguments, user_id)
            elif tool_name == "rpg_join":
                return await self.join_game(arguments, user_id)
            elif tool_name == "rpg_action":
                return await self.process_action(arguments, user_id)
            elif tool_name == "rpg_status":
                return await self.get_status(arguments, user_id)
            elif tool_name == "rpg_character":
                return await self.manage_character(arguments, user_id)
            elif tool_name == "rpg_create":
                return await self.create_session(arguments, user_id)
            elif tool_name == "rpg_list":
                return await self.list_sessions(arguments, user_id)
            elif tool_name == "rpg_continue":
                return await self.continue_game(arguments, user_id)
            elif tool_name == "rpg_info":
                return await self.get_rpg_info(arguments, user_id)
            else:
                data_dict: JSONObject = {"available_tools": self.get_available_tools()}
                return TypedRPGToolResult(
                    success=False,
                    message=f"Unknown RPG tool: {tool_name}",
                    data=data_dict,
                )
        except Exception as e:
            logger.error(f"Error executing RPG tool {tool_name}: {e}")
            return TypedRPGToolResult(
                success=False,
                message=f"Error in RPG tool: {e!s}",
                data=cast("JSONValue", {"error": str(e)}),
            )

    def get_available_tools(self) -> list[str]:
        """Get list of available RPG tools."""
        return [
            "rpg_start",
            "rpg_join",
            "rpg_action",
            "rpg_status",
            "rpg_character",
            "rpg_create",
            "rpg_list",
            "rpg_continue",
            "rpg_info",
        ]

    # === GAME SESSION MANAGEMENT ===

    async def start_game(self, arguments: ToolArguments, user_id: int) -> JSONObject:
        """Start or continue an RPG game for a user."""
        action = arguments.get("action", "continue")
        scenario = arguments.get("scenario", "fantasy_adventure")

        if action == "new":
            return await self._start_new_game(user_id, scenario)
        elif action == "continue":
            return await self._continue_existing_game(user_id)
        else:
            return TypedRPGToolResult(
                success=False,
                message="Invalid action. Use 'new' or 'continue'.",
                data=cast("JSONValue", {"action": action}),
            )

    async def create_session(
        self, arguments: ToolArguments, user_id: int
    ) -> JSONObject:
        """Create a new RPG game session."""
        name = arguments.get("name", "Adventure Game")
        description = arguments.get("description", "A text RPG adventure")
        scenario = arguments.get("scenario", "fantasy_adventure")
        difficulty = arguments.get("difficulty", "normal")
        max_players = arguments.get("max_players", 4)

        try:
            # Create session through service
            session = await self.rpg_service.create_game_session(
                name=name,
                description=description,
                scenario_template=scenario,
                difficulty_level=difficulty,
                created_by=user_id,
            )

            return TypedRPGToolResult(
                success=True,
                message=f"Created RPG session '{name}' (ID: {session.session_id})",
                data=cast(
                    "JSONValue",
                    {
                        "session_id": session.session_id,
                        "name": name,
                        "description": description,
                        "scenario": scenario,
                        "difficulty": difficulty,
                        "max_players": max_players,
                    },
                ),
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to create session: {e!s}",
                data=cast("JSONValue", {"error": str(e)}),
            )

    async def list_sessions(self, arguments: ToolArguments, user_id: int) -> JSONObject:
        """List available RPG sessions."""
        include_joined = arguments.get("include_joined", True)

        try:
            # Get sessions created by user
            created_sessions = await self.rpg_service.list_user_sessions(user_id)

            # Get sessions user has joined
            user_states = []
            if include_joined:
                user_states = await self.rpg_service.get_user_game_states(user_id)

            return TypedRPGToolResult(
                success=True,
                message=f"Found {len(created_sessions)} created and {len(user_states)} joined sessions",
                data=cast(
                    "JSONValue",
                    {
                        "created_sessions": [
                            session.to_dict() for session in created_sessions
                        ],
                        "joined_sessions": user_states,
                    },
                ),
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to list sessions: {e!s}",
                data=cast("JSONValue", {"error": str(e)}),
            )

    # === PLAYER MANAGEMENT ===

    async def join_game(self, arguments: ToolArguments, user_id: int) -> JSONObject:
        """Join an RPG game session."""
        session_id = arguments.get("session_id")
        character_name = arguments.get("character_name")
        character_class = arguments.get("character_class", "adventurer")

        if not session_id:
            return TypedRPGToolResult(
                success=False,
                message="Session ID is required to join a game.",
                data=cast("JSONValue", {"required": ["session_id", "character_name"]}),
            )

        if not character_name:
            return TypedRPGToolResult(
                success=False,
                message="Character name is required to join a game.",
                data=cast("JSONValue", {"required": ["character_name"]}),
            )

        try:
            # Generate character data using LLM
            character_data = await self._generate_character_data(
                character_name, character_class, session_id
            )

            # Create player state through service
            player = await self.rpg_service.create_player_state(
                session_id=session_id,
                user_id=user_id,
                character_name=character_name,
                character_data=character_data,
            )

            return TypedRPGToolResult(
                success=True,
                message=f"{character_name} the {character_class} has joined the adventure!",
                data=cast(
                    "JSONValue",
                    {
                        "session_id": session_id,
                        "character_name": character_name,
                        "character_class": character_class,
                        "player_id": player.id,
                        "starting_location": player.current_location,
                    },
                ),
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to join game: {e!s}",
                data=cast("JSONValue", {"error": str(e)}),
            )

    async def manage_character(
        self, arguments: ToolArguments, user_id: int
    ) -> JSONObject:
        """Manage character information and stats."""
        action = arguments.get("action", "status")
        session_id = arguments.get("session_id")

        if action == "status":
            return await self._get_character_status(user_id, session_id)
        elif action == "create":
            return await self._create_character(arguments, user_id)
        elif action == "update":
            return await self._update_character(arguments, user_id)
        else:
            return TypedRPGToolResult(
                success=False,
                message="Invalid character action. Use 'status', 'create', or 'update'.",
                data=cast("JSONValue", {"action": action}),
            )

    # === GAME ACTIONS ===

    async def process_action(
        self, arguments: ToolArguments, user_id: int
    ) -> JSONObject:
        """Process a game action."""
        session_id = arguments.get("session_id")
        action = arguments.get("action")
        action_data_raw = arguments.get("data", {})
        action_data = cast("ActionData", action_data_raw)

        if not session_id or not action:
            return TypedRPGToolResult(
                success=False,
                message="Session ID and action are required.",
                data=cast("JSONValue", {"required": ["session_id", "action"]}),
            )

        try:
            # Get current state
            player = await self.rpg_service.get_player_state(user_id, session_id)
            if not player or not player.is_active:
                return TypedRPGToolResult(
                    success=False,
                    message="You are not active in this game session.",
                    data={"session_id": session_id},
                )

            session = await self.rpg_service.get_game_session(session_id)
            if not session or not session.is_active:
                return TypedRPGToolResult(
                    success=False,
                    message="Game session is not active.",
                    data={"session_id": session_id},
                )

            # Process action based on type
            if action == "move":
                result = await self._process_move_action(session, player, action_data)
            elif action == "explore":
                result = await self._process_explore_action(
                    session, player, action_data
                )
            elif action == "talk":
                result = await self._process_talk_action(session, player, action_data)
            elif action == "interact":
                result = await self._process_interact_action(
                    session, player, action_data
                )
            elif action == "attack":
                result = await self._process_attack_action(session, player, action_data)
            elif action == "use_item":
                result = await self._process_use_item_action(
                    session, player, action_data
                )
            else:
                result = await self._process_custom_action(
                    session, player, action, action_data
                )

            # Update player state
            await self.rpg_service.update_player_state(
                user_id,
                session_id,
                {
                    "current_location": result.get(
                        "new_location", player.current_location
                    ),
                    "inventory": result.get("new_inventory", player.inventory),
                    "stats": result.get("new_stats", player.stats),
                    "health_points": result.get("new_health", player.health_points),
                    "mana_points": result.get("new_mana", player.mana_points),
                    "player_memory": result.get("new_memory", player.player_memory),
                },
            )

            # Update session activity
            await self.rpg_service.update_session_activity(session_id)

            return TypedRPGToolResult(
                success=cast("bool", result.get("success", True)),
                message=cast("str", result.get("message", "Action processed.")),
                data=cast("JSONValue", result),
            )

        except Exception as e:
            logger.error(f"Error processing action {action}: {e}")
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to process action: {e!s}",
                data={"error": str(e)},
            )

    async def get_status(self, arguments: ToolArguments, user_id: int) -> JSONObject:
        """Get game or player status."""
        session_id = arguments.get("session_id")

        if session_id:
            return await self._get_session_status(session_id, user_id)
        else:
            return await self._get_user_status(user_id)

    async def continue_game(self, arguments: ToolArguments, user_id: int) -> JSONObject:
        """Continue a game session with LLM-driven narrative."""
        session_id = arguments.get("session_id")

        if not session_id:
            # Try to find most recent active session
            user_states = await self.rpg_service.get_user_game_states(user_id)
            if user_states:
                session_id = user_states[0]["session"]["session_id"]
            else:
                return TypedRPGToolResult(
                    success=False,
                    message="No active game session found. Use rpg_create to start a new game.",
                    data={"suggestion": "Use rpg_create to start a new adventure"},
                )

        try:
            session_state = await self.rpg_service.get_session_state(
                session_id, user_id
            )
            if not session_state:
                return TypedRPGToolResult(
                    success=False,
                    message="Game session not found.",
                    data={"session_id": session_id},
                )

            # Generate narrative update using LLM
            narrative = await self._generate_narrative_update(session_state, user_id)

            return TypedRPGToolResult(
                success=True,
                message=cast("str", narrative.get("message", "Story continues...")),
                data={
                    "session_id": session_id,
                    "narrative": cast("JSONValue", narrative),
                    "session_state": cast("JSONValue", session_state),
                    "suggested_actions": cast(
                        "JSONValue", narrative.get("suggested_actions", [])
                    ),
                },
            )

        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to continue game: {e!s}",
                data={"error": str(e)},
            )

    # === PRIVATE HELPER METHODS ===

    async def _start_new_game(self, user_id: int, scenario: str) -> JSONObject:
        """Start a completely new game for a user."""
        try:
            # Create session
            session = await self.rpg_service.create_game_session(
                name="Personal Adventure",
                description="A custom RPG adventure",
                scenario_template=scenario,
                difficulty_level="normal",
                created_by=user_id,
            )

            # Generate character using LLM
            character_data = await self._generate_character_data(
                "Hero", "adventurer", session.session_id
            )

            # Create player state
            player = await self.rpg_service.create_player_state(
                session_id=session.session_id,
                user_id=user_id,
                character_name="Hero",
                character_data=character_data,
            )

            # Generate opening narrative
            narrative = await self._generate_opening_narrative(session, player)

            return TypedRPGToolResult(
                success=True,
                message=f"Welcome to your new adventure! {narrative}",
                data={
                    "session_id": session.session_id,
                    "character": player.character_name,
                    "location": player.current_location,
                    "narrative": narrative,
                },
            )

        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to start new game: {e!s}",
                data={"error": str(e)},
            )

    async def _continue_existing_game(self, user_id: int) -> JSONObject:
        """Continue an existing game for a user."""
        user_states = await self.rpg_service.get_user_game_states(user_id)

        if not user_states:
            return TypedRPGToolResult(
                success=False,
                message="No active game sessions found. Use rpg_create to start a new game.",
                data={"suggestion": "Use rpg_create to start a new adventure"},
            )

        # Continue most recent session
        most_recent = max(user_states, key=lambda x: x["player"]["updated_at"])
        session_id = most_recent["session"]["session_id"]
        return await self.continue_game(
            cast("ToolArguments", {"session_id": session_id}), user_id
        )

    async def _generate_game_data(
        self, scenario: str, difficulty: str, name: str
    ) -> GameSessionData:
        """Generate game data using scenario templates."""
        try:
            # Use the new scenario templates
            game_data = generate_game_data(scenario, difficulty, name)
            logger.info(
                f"Generated game data for scenario '{scenario}' with difficulty '{difficulty}'"
            )
            return cast("GameSessionData", game_data)
        except Exception as e:
            logger.error(f"Error generating game data: {e}")
            # Return minimal fallback data
            return cast(
                "GameSessionData",
                {
                    "hidden_context": {"main_quest": "Adventure"},
                    "game_state": {"plot_stage": "beginning"},
                    "world_data": {"starting_location": "starting_area"},
                },
            )

    async def _generate_character_data(
        self, name: str, character_class: str, session_id: str
    ) -> CharacterData:
        """Generate character data using templates."""
        try:
            # Get session to determine scenario
            session = await self.rpg_service.get_game_session(session_id)
            scenario = session.scenario_template if session else "fantasy_adventure"
            difficulty = session.difficulty_level if session else "normal"

            # Use the new character templates
            character_data = generate_character_data(
                name, character_class, scenario, difficulty
            )
            logger.info(
                f"Generated character '{name}' as {character_class} for scenario '{scenario}'"
            )
            return cast("CharacterData", character_data)
        except Exception as e:
            logger.error(f"Error generating character data: {e}")
            # Return minimal fallback data
            return cast(
                "CharacterData",
                {
                    "character_class": character_class,
                    "character_description": f"A brave {character_class} ready for adventure.",
                    "stats": {
                        "strength": 10,
                        "intelligence": 10,
                        "dexterity": 10,
                        "constitution": 10,
                        "wisdom": 10,
                        "charisma": 10,
                    },
                    "inventory": {
                        "items": [],
                        "equipment": {},
                        "currency": {"gold": 10},
                    },
                    "health_points": 100,
                    "mana_points": 50,
                },
            )

    async def _generate_narrative_update(
        self,
        session_state: SessionState,
        user_id: int,
    ) -> NarrativeUpdate:
        """Generate narrative update using LLM."""
        try:
            current_player = cast(
                "dict[str, Any]", session_state.get("current_player", {})
            )
            session_info = cast("dict[str, Any]", session_state.get("session", {}))

            prompt = f"""
            Continue the story for this RPG game:
            Session: {session_info.get("name", "Adventure")}
            Player: {current_player.get("character_name", "Hero")}
            Class: {current_player.get("character_class", "Adventurer")}
            Location: {current_player.get("current_location", "Unknown")}
            Health: {current_player.get("health_points", 100)}

            Current situation: {session_info.get("description", "An adventure unfolds...")}

            Write a compelling narrative update (2-3 paragraphs) that:
            1. Describes the current scene
            2. Presents a choice or situation
            3. Suggests possible actions

            Keep it engaging and in the style of a game master.
            """

            mock_user_info: UserInfo = {
                "username": cast("str", current_player.get("character_name", "Hero")),
                "telegram_id": user_id,
            }
            mock_chat_info: ChatInfo = {
                "chat_id": cast("int", session_info.get("session_id", 0)),
                "type": "game",
            }

            response = await self.llm_service.get_response(
                prompt, mock_user_info, mock_chat_info
            )

            narrative_text = (
                str(response)
                if response
                else "You find yourself in an interesting situation..."
            )

            return cast(
                "NarrativeUpdate",
                {
                    "message": narrative_text,
                    "suggested_actions": cast(
                        "JSONValue", ["explore", "talk", "rest", "inventory"]
                    ),
                },
            )

        except Exception as e:
            logger.error(f"Error generating narrative: {e}")
            return cast(
                "NarrativeUpdate",
                {
                    "message": "You continue your adventure. The path ahead holds many possibilities...",
                    "suggested_actions": cast(
                        "JSONValue", ["explore", "rest", "inventory"]
                    ),
                },
            )

    async def _generate_opening_narrative(
        self, session: GameSession, player: PlayerState
    ) -> str:
        """Generate opening narrative for new game."""
        try:
            prompt = f"""
            Write an opening for an RPG adventure:
            Game: {session.name}
            Character: {player.character_name}, a {player.character_class}
            Starting location: {player.current_location}

            Write an exciting opening narrative (2 paragraphs) that introduces the character
            and sets the scene for their adventure.
            """

            mock_user_info: UserInfo = {
                "username": player.character_name,
                "telegram_id": player.user_id,
            }
            mock_chat_info: ChatInfo = {
                "chat_id": cast("int", session.session_id),
                "type": "game",
            }

            response = await self.llm_service.get_response(
                prompt, mock_user_info, mock_chat_info
            )
            return (
                str(response)
                if response
                else f"Welcome {player.character_name}! Your adventure begins..."
            )

        except Exception as e:
            logger.error(f"Error generating opening: {e}")
            return f"Welcome {player.character_name}! Your adventure begins in {player.current_location}."

    # === ACTION PROCESSING METHODS ===

    async def _process_move_action(
        self, _session: GameSession, player: PlayerState, data: ActionData
    ) -> ActionData:
        """Process movement action."""
        destination = cast("str", data.get("destination"))

        if not destination:
            return {
                "success": False,
                "message": "Where would you like to go? (specify destination)",
            }

        # Simple location change for now
        old_location = player.current_location

        return {
            "success": True,
            "action": "move",
            "message": f"You travel from {old_location} to {destination}.",
            "new_location": destination,
            "old_location": old_location,
        }

    async def _process_explore_action(
        self, _session: GameSession, player: PlayerState, _data: ActionData
    ) -> ActionData:
        """Process exploration action."""
        return {
            "success": True,
            "action": "explore",
            "message": f"You explore {player.current_location} carefully. You notice interesting details about your surroundings.",
        }

    async def _process_talk_action(
        self, _session: GameSession, _player: PlayerState, data: ActionData
    ) -> ActionData:
        """Process conversation action."""
        character = cast("str", data.get("character", "someone"))
        message = cast("str", data.get("message", "Hello"))

        return {
            "success": True,
            "action": "talk",
            "message": f"You talk to {character}: '{message}'. They seem interested in what you have to say.",
        }

    async def _process_interact_action(
        self, _session: GameSession, _player: PlayerState, data: ActionData
    ) -> ActionData:
        """Process interaction action."""
        target = cast("str", data.get("target", "something"))

        return {
            "success": True,
            "action": "interact",
            "message": f"You interact with {target}. Something interesting happens!",
        }

    async def _process_attack_action(
        self, _session: GameSession, player: PlayerState, data: ActionData
    ) -> ActionData:
        """Process combat action."""
        target = cast("str", data.get("target", "enemy"))

        return {
            "success": True,
            "action": "attack",
            "message": f"You engage in combat with {target}. The battle is intense!",
            "new_health": max(0, player.health_points - 5),  # Simple damage
        }

    async def _process_use_item_action(
        self, _session: GameSession, player: PlayerState, data: ActionData
    ) -> ActionData:
        """Process item usage action."""
        item = cast("str", data.get("item", "potion"))

        if "potion" in item.lower():
            return {
                "success": True,
                "action": "use_item",
                "message": f"You use {item}. You feel refreshed!",
                "new_health": min(100, player.health_points + 20),
            }

        return {"success": True, "action": "use_item", "message": f"You use {item}."}

    async def _process_custom_action(
        self,
        session: GameSession,
        player: PlayerState,
        action: str,
        data: ActionData,
    ) -> ActionData:
        """Process custom action using LLM."""
        try:
            prompt = f"""
            In a fantasy RPG game, {player.character_name} attempts to {action}.
            Character details: {player.character_class}, Location: {player.current_location}
            Action data: {data}

            Describe what happens in a compelling way (1-2 sentences).
            """

            mock_user_info: UserInfo = {
                "username": player.character_name,
                "telegram_id": player.user_id,
            }
            mock_chat_info: ChatInfo = {
                "chat_id": cast("int", session.session_id),
                "type": "game",
            }

            response = await self.llm_service.get_response(
                prompt, mock_user_info, mock_chat_info
            )
            message = (
                str(response) if response else f"You attempt to {action} and succeed."
            )

            return {
                "success": True,
                "action": action,
                "message": message,
                "custom": True,
            }

        except Exception as e:
            logger.error(f"Error processing custom action: {e}")
            return {
                "success": True,
                "action": action,
                "message": f"You attempt to {action} and manage to succeed.",
            }

    # === STATUS AND INFO METHODS ===

    async def _get_character_status(
        self, user_id: int, session_id: Optional[str]
    ) -> JSONObject:
        """Get character status information."""
        if session_id:
            player = await self.rpg_service.get_player_state(user_id, session_id)
            if not player:
                return TypedRPGToolResult(
                    success=False,
                    message="Character not found in this session.",
                    data={"session_id": session_id},
                )
            return TypedRPGToolResult(
                success=True,
                message=f"Character status for {player.character_name}",
                data=player.to_dict(),
            )
        else:
            user_states = await self.rpg_service.get_user_game_states(user_id)
            if not user_states:
                return TypedRPGToolResult(
                    success=False,
                    message="No active characters found.",
                    data={"suggestion": "Join a game session first"},
                )

            characters = [state["player"] for state in user_states]
            return TypedRPGToolResult(
                success=True,
                message=f"Found {len(characters)} active characters",
                data={"characters": characters},
            )

    async def _create_character(
        self, _arguments: ToolArguments, _user_id: int
    ) -> JSONObject:
        """Create a new character."""
        # This would typically be called as part of joining a game
        return TypedRPGToolResult(
            success=False,
            message="Character creation is part of joining a game. Use rpg_join instead.",
            data={"suggestion": "Use rpg_join to create a character and join a game"},
        )

    async def _update_character(
        self, arguments: ToolArguments, user_id: int
    ) -> JSONObject:
        """Update character information."""
        session_id = arguments.get("session_id")
        updates_raw = arguments.get("updates", {})
        updates = cast("PlayerUpdates", updates_raw)

        if not session_id:
            return TypedRPGToolResult(
                success=False,
                message="Session ID is required to update character.",
                data={"required": ["session_id"]},
            )

        try:
            player = await self.rpg_service.update_player_state(
                user_id, cast("str", session_id), updates
            )
            if not player:
                return TypedRPGToolResult(
                    success=False,
                    message="Failed to update character. Check if you're in the session.",
                    data={"session_id": str(session_id)},
                )

            return TypedRPGToolResult(
                success=True,
                message=f"Updated {player.character_name}",
                data={"character": player.to_dict()},
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Error updating character: {e!s}",
                data={"error": str(e)},
            )

    async def _get_session_status(self, session_id: str, user_id: int) -> JSONObject:
        """Get session status information."""
        try:
            session_state = await self.rpg_service.get_session_state(
                session_id, user_id
            )
            return TypedRPGToolResult(
                success=True,
                message=f"Status for session {session_id}",
                data=cast("JSONValue", session_state),
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to get session status: {e!s}",
                data={"error": str(e)},
            )

    async def _get_user_status(self, user_id: int) -> JSONObject:
        """Get overall user RPG status."""
        try:
            user_states = await self.rpg_service.get_user_game_states(user_id)
            created_sessions = await self.rpg_service.list_user_sessions(user_id)

            return TypedRPGToolResult(
                success=True,
                message=f"User RPG status: {len(user_states)} active games, {len(created_sessions)} created sessions",
                data=cast(
                    "JSONValue",
                    {
                        "active_games": user_states,
                        "created_sessions": [
                            session.to_dict() for session in created_sessions
                        ],
                    },
                ),
            )
        except Exception as e:
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to get user status: {e!s}",
                data={"error": str(e)},
            )

    async def get_rpg_info(self, arguments: ToolArguments, _user_id: int) -> JSONObject:
        """Get RPG system information including available scenarios and character classes."""
        info_type = arguments.get("type", "all")

        try:
            result_data = {}

            if info_type in ["all", "scenarios"]:
                result_data["scenarios"] = get_available_scenarios()

            if info_type in ["all", "classes"]:
                result_data["character_classes"] = get_available_character_classes()

            if info_type in ["all", "tools"]:
                result_data["available_tools"] = self.get_available_tools()  # type: ignore

            if info_type in ["all", "help"]:
                result_data["help"] = {
                    "game_creation": "Use rpg_create to start a new game session",
                    "joining": "Use rpg_join to join an existing game with a character",
                    "actions": "Use rpg_action to perform game actions (move, explore, talk, etc.)",
                    "status": "Use rpg_status to check game or character status",
                    "continuation": "Use rpg_continue to get narrative updates",
                    "info": "Use rpg_info to get available scenarios and classes",
                }  # type: ignore

            message = f"RPG System Information - {info_type}"
            if info_type == "all":
                message = "Complete RPG System Information"

            return TypedRPGToolResult(
                success=True, message=message, data=cast("JSONValue", result_data)
            )

        except Exception as e:
            logger.error(f"Error getting RPG info: {e}")
            return TypedRPGToolResult(
                success=False,
                message=f"Failed to get RPG info: {e!s}",
                data={"error": str(e)},
            )
