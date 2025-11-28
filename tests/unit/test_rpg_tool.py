"""Tests for RPG tool containing complex game logic.

Tests that the RPG tool properly handles game flow, LLM integration,
and character management while using the simplified RPG service.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models.game_session import GameSession, PlayerState
from src.core.protocols.tool_protocols import ToolResult
from src.core.services.rpg_service import RPGService
from src.core.tools.rpg_tool import RPGTool


@pytest.fixture
async def mock_session():
    """Create a mock async session."""
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
async def mock_rpg_service():
    """Create a mock RPG service."""
    return AsyncMock(spec=RPGService)


@pytest.fixture
def rpg_tool(mock_session, mock_rpg_service):
    """Create RPG tool with mocked dependencies."""
    tool = RPGTool(mock_session, mock_rpg_service)
    # Mock LLM service
    tool.llm_service = AsyncMock()
    return tool


@pytest.fixture
def sample_game_session():
    """Create a sample game session for testing."""
    return GameSession(
        session_id="test_session_123",
        name="Test Adventure",
        description="A test RPG session",
        game_master_id=1,
        scenario_template="fantasy_adventure",
        difficulty_level="normal",
        max_players=4,
        created_by=123,
        is_active=True,
        current_step=1,
    )


@pytest.fixture
def sample_player_state():
    """Create a sample player state for testing."""
    return PlayerState(
        user_id=456,
        session_id="test_session_123",
        character_name="Test Hero",
        character_class="warrior",
        health_points=100,
        mana_points=50,
        current_location="town_square",
        is_active=True,
    )


class TestRPGToolBasicFunctionality:
    """Test basic RPG tool functionality."""

    def test_get_available_tools(self, rpg_tool):
        """Test getting list of available RPG tools."""
        tools = rpg_tool.get_available_tools()

        expected_tools = [
            "rpg_start",
            "rpg_join",
            "rpg_action",
            "rpg_status",
            "rpg_character",
            "rpg_create",
            "rpg_list",
            "rpg_continue",
        ]

        assert set(tools) == set(expected_tools)
        assert len(tools) == 8

    @pytest.mark.asyncio
    async def test_execute_unknown_tool(self, rpg_tool):
        """Test executing an unknown RPG tool."""
        arguments = {"test": "data"}

        result = await rpg_tool.execute(
            tool_name="rpg_unknown", arguments=arguments, user_id=123
        )

        assert result.success is False
        assert "Unknown RPG tool" in result.message
        assert "available_tools" in result.data

    @pytest.mark.asyncio
    async def test_execute_handles_exceptions(self, rpg_tool, mock_rpg_service):
        """Test that tool execution handles exceptions gracefully."""
        # Mock a service method to raise an exception
        mock_rpg_service.create_game_session.side_effect = Exception("Database error")

        arguments = {"name": "Test Game", "description": "Test description"}

        result = await rpg_tool.execute(
            tool_name="rpg_create", arguments=arguments, user_id=123
        )

        assert result.success is False
        assert "Failed to create session" in result.message
        assert "error" in result.data


class TestRPGToolSessionManagement:
    """Test RPG session management functionality."""

    @pytest.mark.asyncio
    async def test_create_session_success(self, rpg_tool, mock_rpg_service):
        """Test successful session creation."""
        # Arrange
        arguments = {
            "name": "Test Adventure",
            "description": "A test RPG session",
            "scenario": "fantasy_adventure",
            "difficulty": "normal",
            "max_players": 4,
        }

        created_session = GameSession(
            session_id="new_session_123",
            name="Test Adventure",
            description="A test RPG session",
            game_master_id=1,
            created_by=123,
        )

        mock_rpg_service.create_game_session.return_value = created_session

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_create", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is True
        assert "Created RPG session" in result.message
        assert result.data["session_id"] == "new_session_123"
        assert result.data["name"] == "Test Adventure"
        mock_rpg_service.create_game_session.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_sessions_empty(self, rpg_tool, mock_rpg_service):
        """Test listing sessions when user has none."""
        # Arrange
        mock_rpg_service.list_user_sessions.return_value = []
        mock_rpg_service.get_user_game_states.return_value = []

        arguments = {"include_joined": True}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_list", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is True
        assert "Found 0 created and 0 joined sessions" in result.message
        assert result.data["created_sessions"] == []
        assert result.data["joined_sessions"] == []

    @pytest.mark.asyncio
    async def test_list_sessions_with_data(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test listing sessions with user data."""
        # Arrange
        mock_rpg_service.list_user_sessions.return_value = [sample_game_session]
        mock_rpg_service.get_user_game_states.return_value = [
            {
                "session": sample_game_session.to_dict(),
                "player": sample_player_state.to_dict(),
            }
        ]

        arguments = {"include_joined": True}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_list", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is True
        assert "Found 1 created and 1 joined sessions" in result.message
        assert len(result.data["created_sessions"]) == 1
        assert len(result.data["joined_sessions"]) == 1

    @pytest.mark.asyncio
    async def test_start_game_new(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test starting a new game."""
        # Arrange
        arguments = {"action": "new", "scenario": "fantasy_adventure"}

        # Mock the internal methods
        rpg_tool._start_new_game = AsyncMock(
            return_value=ToolResult(
                success=True,
                message="New game started!",
                data={"session_id": "new_game_123"},
            )
        )

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_start", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is True
        assert "New game started!" in result.message
        rpg_tool._start_new_game.assert_called_once_with(123, "fantasy_adventure")

    @pytest.mark.asyncio
    async def test_start_game_continue_existing(self, rpg_tool):
        """Test continuing an existing game."""
        # Arrange
        arguments = {"action": "continue"}

        rpg_tool._continue_existing_game = AsyncMock(
            return_value=ToolResult(
                success=True,
                message="Game continued!",
                data={"session_id": "existing_game_123"},
            )
        )

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_start", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is True
        rpg_tool._continue_existing_game.assert_called_once_with(123)

    @pytest.mark.asyncio
    async def test_start_game_invalid_action(self, rpg_tool):
        """Test starting game with invalid action."""
        # Arrange
        arguments = {"action": "invalid"}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_start", arguments=arguments, user_id=123
        )

        # Assert
        assert result.success is False
        assert "Invalid action" in result.message


class TestRPGToolPlayerManagement:
    """Test RPG player management functionality."""

    @pytest.mark.asyncio
    async def test_join_game_success(
        self, rpg_tool, mock_rpg_service, sample_player_state
    ):
        """Test successfully joining a game."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "character_name": "Brave Knight",
            "character_class": "warrior",
        }

        mock_rpg_service.create_player_state.return_value = sample_player_state

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_join", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert "Brave Knight the warrior has joined the adventure" in result.message
        assert result.data["session_id"] == "test_session_123"
        assert result.data["character_name"] == "Brave Knight"
        assert result.data["character_class"] == "warrior"

    @pytest.mark.asyncio
    async def test_join_game_missing_session_id(self, rpg_tool):
        """Test joining a game without session ID."""
        # Arrange
        arguments = {"character_name": "Brave Knight", "character_class": "warrior"}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_join", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "Session ID is required" in result.message
        assert "session_id" in result.data["required"]

    @pytest.mark.asyncio
    async def test_join_game_missing_character_name(self, rpg_tool):
        """Test joining a game without character name."""
        # Arrange
        arguments = {"session_id": "test_session_123", "character_class": "warrior"}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_join", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "Character name is required" in result.message
        assert "character_name" in result.data["required"]

    @pytest.mark.asyncio
    async def test_character_status(
        self, rpg_tool, mock_rpg_service, sample_player_state
    ):
        """Test getting character status."""
        # Arrange
        arguments = {"action": "status", "session_id": "test_session_123"}

        mock_rpg_service.get_player_state.return_value = sample_player_state

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_character", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert "Character status for Test Hero" in result.message
        assert result.data["character_name"] == "Test Hero"

    @pytest.mark.asyncio
    async def test_character_status_not_found(self, rpg_tool, mock_rpg_service):
        """Test getting character status when not found."""
        # Arrange
        arguments = {"action": "status", "session_id": "nonexistent"}

        mock_rpg_service.get_player_state.return_value = None

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_character", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "Character not found" in result.message


class TestRPGToolGameActions:
    """Test RPG game action processing."""

    @pytest.mark.asyncio
    async def test_process_move_action(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test processing a move action."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "move",
            "data": {"destination": "forest"},
        }

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "move"
        assert result.data["new_location"] == "forest"
        assert "town_square" in result.data["old_location"]

    @pytest.mark.asyncio
    async def test_process_explore_action(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test processing an explore action."""
        # Arrange
        arguments = {"session_id": "test_session_123", "action": "explore", "data": {}}

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "explore"
        assert "explore" in result.data["message"].lower()

    @pytest.mark.asyncio
    async def test_process_talk_action(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test processing a talk action."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "talk",
            "data": {"character": "guard", "message": "Hello there!"},
        }

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "talk"
        assert "guard" in result.data["message"]

    @pytest.mark.asyncio
    async def test_process_attack_action(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test processing an attack action."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "attack",
            "data": {"target": "goblin"},
        }

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "attack"
        assert "combat" in result.data["message"].lower()
        assert result.data["new_health"] == 95  # 100 - 5 damage

    @pytest.mark.asyncio
    async def test_process_use_item_potion(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test using a healing potion."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "use_item",
            "data": {"item": "health potion"},
        }

        # Start with damaged player
        sample_player_state.health_points = 50

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "use_item"
        assert "refreshed" in result.data["message"].lower()
        assert result.data["new_health"] == 70  # 50 + 20 healing

    @pytest.mark.asyncio
    async def test_process_custom_action_with_llm(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test processing a custom action using LLM."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "dance",
            "data": {"style": "jig"},
        }

        mock_rpg_service.get_player_state.return_value = sample_player_state
        mock_rpg_service.get_game_session.return_value = sample_game_session
        mock_rpg_service.update_player_state.return_value = sample_player_state
        mock_rpg_service.update_session_activity.return_value = True

        # Mock LLM response
        rpg_tool.llm_service.get_response.return_value = (
            "You perform an impressive jig that entertains the crowd!"
        )

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["action"] == "dance"
        assert result.data["custom"] is True
        assert "impressive jig" in result.data["message"]

    @pytest.mark.asyncio
    async def test_process_action_missing_requirements(self, rpg_tool):
        """Test processing action with missing required data."""
        # Arrange - missing session_id
        arguments = {"action": "move", "data": {"destination": "forest"}}

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "Session ID and action are required" in result.message

    @pytest.mark.asyncio
    async def test_process_action_player_not_found(
        self, rpg_tool, mock_rpg_service, sample_game_session
    ):
        """Test processing action when player not found."""
        # Arrange
        arguments = {
            "session_id": "test_session_123",
            "action": "move",
            "data": {"destination": "forest"},
        }

        mock_rpg_service.get_player_state.return_value = None
        mock_rpg_service.get_game_session.return_value = sample_game_session

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_action", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "not active in this game session" in result.message


class TestRPGToolStatusAndContinue:
    """Test RPG status and continue functionality."""

    @pytest.mark.asyncio
    async def test_get_status_with_session_id(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test getting status for specific session."""
        # Arrange
        arguments = {"session_id": "test_session_123"}

        session_state = {
            "session": sample_game_session.to_dict(),
            "players": [sample_player_state.to_dict()],
            "current_step": 1,
            "is_active": True,
            "player_count": 1,
        }

        mock_rpg_service.get_session_state.return_value = session_state

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_status", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert "Status for session test_session_123" in result.message
        assert result.data["current_step"] == 1
        assert result.data["player_count"] == 1

    @pytest.mark.asyncio
    async def test_get_status_user_overview(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test getting user's overall RPG status."""
        # Arrange - no session_id provided
        arguments = {}

        mock_rpg_service.get_user_game_states.return_value = [
            {
                "session": sample_game_session.to_dict(),
                "player": sample_player_state.to_dict(),
            }
        ]
        mock_rpg_service.list_user_sessions.return_value = [sample_game_session]

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_status", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert "User RPG status" in result.message
        assert (
            result.data["active_games"]
            == mock_rpg_service.get_user_game_states.return_value
        )
        assert result.data["created_sessions"] == [sample_game_session.to_dict()]

    @pytest.mark.asyncio
    async def test_continue_game_with_session_id(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test continuing a specific game session."""
        # Arrange
        arguments = {"session_id": "test_session_123"}

        session_state = {
            "session": sample_game_session.to_dict(),
            "current_player": sample_player_state.to_dict(),
            "players": [sample_player_state.to_dict()],
            "current_step": 1,
            "is_active": True,
            "player_count": 1,
        }

        mock_rpg_service.get_session_state.return_value = session_state

        # Mock narrative generation
        expected_narrative = {
            "message": "You continue your adventure in the town square...",
            "suggested_actions": ["explore", "talk", "rest"],
        }
        rpg_tool._generate_narrative_update = AsyncMock(return_value=expected_narrative)

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_continue", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert result.data["session_id"] == "test_session_123"
        assert result.data["narrative"] == expected_narrative
        assert "suggested_actions" in result.data

    @pytest.mark.asyncio
    async def test_continue_game_no_session_id(
        self, rpg_tool, mock_rpg_service, sample_game_session, sample_player_state
    ):
        """Test continuing game without specifying session ID."""
        # Arrange - no session_id provided
        arguments = {}

        user_states = [
            {
                "session": sample_game_session.to_dict(),
                "player": sample_player_state.to_dict(),
            }
        ]

        mock_rpg_service.get_user_game_states.return_value = user_states
        mock_rpg_service.get_session_state.return_value = {
            "session": sample_game_session.to_dict(),
            "current_player": sample_player_state.to_dict(),
            "players": [sample_player_state.to_dict()],
            "current_step": 1,
            "is_active": True,
            "player_count": 1,
        }

        # Mock narrative generation
        rpg_tool._generate_narrative_update = AsyncMock(
            return_value={
                "message": "Your adventure continues...",
                "suggested_actions": ["explore"],
            }
        )

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_continue", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is True
        assert (
            result.data["session_id"] == "test_session_123"
        )  # Should auto-select most recent

    @pytest.mark.asyncio
    async def test_continue_game_no_active_sessions(self, rpg_tool, mock_rpg_service):
        """Test continuing game when user has no active sessions."""
        # Arrange - no session_id and no active games
        arguments = {}

        mock_rpg_service.get_user_game_states.return_value = []

        # Act
        result = await rpg_tool.execute(
            tool_name="rpg_continue", arguments=arguments, user_id=456
        )

        # Assert
        assert result.success is False
        assert "No active game session found" in result.message
        assert "rpg_create" in result.data["suggestion"]


class TestRPGToolLLMIntegration:
    """Test RPG tool LLM integration."""

    @pytest.mark.asyncio
    async def test_generate_character_data(self, rpg_tool):
        """Test character data generation."""
        # Act
        result = await rpg_tool._generate_character_data(
            "Aragorn", "warrior", "session123"
        )

        # Assert
        assert result["character_class"] == "warrior"
        assert "character_description" in result
        assert "stats" in result
        assert "inventory" in result
        assert result["stats"]["strength"] > 10  # Warrior bonus
        assert result["health_points"] == 100

    @pytest.mark.asyncio
    async def test_generate_character_data_different_classes(self, rpg_tool):
        """Test character data generation for different classes."""
        # Test warrior
        warrior_data = await rpg_tool._generate_character_data(
            "Gimli", "warrior", "session123"
        )
        assert warrior_data["stats"]["strength"] >= 12  # Base 10 + 2 bonus

        # Test mage
        mage_data = await rpg_tool._generate_character_data(
            "Gandalf", "mage", "session123"
        )
        assert mage_data["stats"]["intelligence"] >= 12  # Base 10 + 2 bonus

        # Test rogue
        rogue_data = await rpg_tool._generate_character_data(
            "Legolas", "rogue", "session123"
        )
        assert rogue_data["stats"]["dexterity"] >= 12  # Base 10 + 2 bonus

    @pytest.mark.asyncio
    async def test_generate_game_data(self, rpg_tool):
        """Test game data generation."""
        # Act
        result = await rpg_tool._generate_game_data(
            "fantasy_adventure", "normal", "Test Game"
        )

        # Assert
        assert "hidden_context" in result
        assert "game_state" in result
        assert "world_data" in result
        assert result["game_state"]["plot_stage"] == "beginning"
        assert result["world_data"]["starting_location"] == "town_square"

    @pytest.mark.asyncio
    async def test_generate_narrative_update_with_llm(self, rpg_tool):
        """Test narrative generation using LLM."""
        # Arrange
        session_state = {
            "current_player": {
                "character_name": "Hero",
                "character_class": "warrior",
                "current_location": "town_square",
                "health_points": 100,
            },
            "session": {"name": "Test Adventure", "session_id": "test123"},
        }

        # Mock LLM response
        rpg_tool.llm_service.get_response.return_value = (
            "The sun shines brightly on the town square..."
        )

        # Act
        result = await rpg_tool._generate_narrative_update(session_state, 123)

        # Assert
        assert "message" in result
        assert "suggested_actions" in result
        assert rpg_tool.llm_service.get_response.called

    @pytest.mark.asyncio
    async def test_generate_narrative_update_llm_fallback(self, rpg_tool):
        """Test narrative generation with LLM failure fallback."""
        # Arrange
        session_state = {
            "current_player": {"character_name": "Hero"},
            "session": {"session_id": "test123"},
        }

        # Mock LLM to raise exception
        rpg_tool.llm_service.get_response.side_effect = Exception("LLM error")

        # Act
        result = await rpg_tool._generate_narrative_update(session_state, 123)

        # Assert
        assert "message" in result
        assert "suggested_actions" in result
        # Should use fallback message
        assert "possibilities" in result["message"]

    @pytest.mark.asyncio
    async def test_generate_opening_narrative_with_llm(
        self, rpg_tool, sample_game_session, sample_player_state
    ):
        """Test opening narrative generation using LLM."""
        # Mock LLM response
        rpg_tool.llm_service.get_response.return_value = (
            "Welcome brave warrior to your grand adventure!"
        )

        # Act
        result = await rpg_tool._generate_opening_narrative(
            sample_game_session, sample_player_state
        )

        # Assert
        assert isinstance(result, str)
        assert "brave warrior" in result
        assert rpg_tool.llm_service.get_response.called


class TestRPGToolWorkflow:
    """Test complete RPG workflow scenarios."""

    @pytest.mark.asyncio
    async def test_complete_game_session_workflow(self, rpg_tool, mock_rpg_service):
        """Test complete workflow: create session -> join -> play -> continue."""
        # 1. Create session
        session_args = {"name": "Epic Quest", "scenario": "fantasy_adventure"}
        new_session = GameSession(
            session_id="epic_123", name="Epic Quest", game_master_id=1, created_by=456
        )
        mock_rpg_service.create_game_session.return_value = new_session

        session_result = await rpg_tool.execute("rpg_create", session_args, 456)
        assert session_result.success is True
        session_id = session_result.data["session_id"]

        # 2. Join game
        join_args = {
            "session_id": session_id,
            "character_name": "Brave Hero",
            "character_class": "warrior",
        }
        new_player = PlayerState(
            user_id=456,
            session_id=session_id,
            character_name="Brave Hero",
            character_class="warrior",
        )
        mock_rpg_service.create_player_state.return_value = new_player

        join_result = await rpg_tool.execute("rpg_join", join_args, 456)
        assert join_result.success is True

        # 3. Take actions
        action_args = {
            "session_id": session_id,
            "action": "move",
            "data": {"destination": "forest"},
        }

        mock_rpg_service.get_player_state.return_value = new_player
        mock_rpg_service.get_game_session.return_value = new_session
        mock_rpg_service.update_player_state.return_value = new_player
        mock_rpg_service.update_session_activity.return_value = True

        action_result = await rpg_tool.execute("rpg_action", action_args, 456)
        assert action_result.success is True
        assert action_result.data["new_location"] == "forest"

        # 4. Continue game
        continue_args = {"session_id": session_id}

        session_state = {
            "session": new_session.to_dict(),
            "current_player": new_player.to_dict(),
            "players": [new_player.to_dict()],
            "current_step": 2,
            "is_active": True,
            "player_count": 1,
        }
        mock_rpg_service.get_session_state.return_value = session_state

        rpg_tool._generate_narrative_update = AsyncMock(
            return_value={
                "message": "You arrive at the forest and see interesting things...",
                "suggested_actions": ["explore", "rest"],
            }
        )

        continue_result = await rpg_tool.execute("rpg_continue", continue_args, 456)
        assert continue_result.success is True
        assert "forest" in continue_result.data["narrative"]["message"]
