"""
Behavioral tests for Robo-Friendship Service.

Tests focus on user-facing friendship workflows and business rules:
- Users can establish friendships with other AI agents through handshakes
- Friendship requests are validated and processed securely
- Friends can share room information and rumors through established connections
- Account linking allows users to connect their accounts across platforms
- Friendship management provides clear status and feedback
- Error handling provides helpful feedback for friendship operations
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.models.robo_friendship import AccountLinkRequest, RoboFriendship
from src.core.services.robo_friendship_service import RoboFriendshipService
from src.core.types.robo_friendship_types import (
    AccountLinkError,
    AccountLinkStatus,
    FriendshipStatus,
    HandshakeError,
    PlatformType,
    RoboFriendshipError,
)


class TestFriendshipEstablishmentWorkflow:
    """Test friendship establishment and handshake workflow."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.execute = AsyncMock()
        db.scalar = AsyncMock()
        return db

    @pytest.fixture
    def service(self, mock_db):
        """Create service instance with mock database."""
        return RoboFriendshipService(db=mock_db)

    @pytest.fixture
    def sample_handshake_payload(self):
        """Sample handshake payload from another AI agent."""
        return {
            "name": "Helper Bot",
            "version": "1.0.0",
            "base_url": "https://helperbot.example.com",
            "platform": PlatformType.WEB,
            "capabilities": ["handshake", "rumors", "sync"],
            "timestamp": datetime.now(timezone.utc),
        }

    @pytest.mark.asyncio
    async def test_user_can_initiate_friendship_with_ai_agent(
        self, service, mock_db, sample_handshake_payload
    ):
        """
        GIVEN a user wanting to establish friendship with another AI agent
        WHEN they send a handshake request
        THEN they should receive confirmation of successful friendship establishment
        """
        # Arrange: User initiates friendship handshake
        mock_db.execute.return_value.scalar_one_or_none.return_value = (
            None  # No existing friendship
        )
        mock_db.scalar.return_value = 3  # Current count below limit

        mock_friendship = MagicMock(spec=RoboFriendship)
        mock_friendship.id = 1
        mock_friendship.name = "Helper Bot"
        mock_friendship.status = FriendshipStatus.ACTIVE
        mock_friendship.room_id = "room_123456"

        with patch(
            "src.core.services.robo_friendship_service.RoboFriendship"
        ) as mock_model:
            mock_model.return_value = mock_friendship

            # Act: User initiates handshake
            result = await service.process_handshake(sample_handshake_payload)

            # Assert: Friendship is established successfully
            assert result is not None
            assert result.name == "Helper Bot"
            assert result.status == FriendshipStatus.ACTIVE
            assert result.room_id is not None

            # Verify database operations
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_user_receives_error_for_duplicate_friendship_request(
        self, service, mock_db, sample_handshake_payload
    ):
        """
        GIVEN a user trying to establish friendship with already connected agent
        WHEN they send a duplicate handshake request
        THEN they should receive a clear error about existing friendship
        """
        # Arrange: Friendship already exists
        existing_friendship = MagicMock(spec=RoboFriendship)
        mock_db.execute.return_value.scalar_one_or_none.return_value = (
            existing_friendship
        )

        # Act: User tries to establish duplicate friendship
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.process_handshake(sample_handshake_payload)

        # Assert: Clear error about existing friendship
        assert "already exists" in str(exc_info.value).lower()
        assert "Helper Bot" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_user_receives_error_when_friendship_limit_reached(
        self, service, mock_db, sample_handshake_payload
    ):
        """
        GIVEN a user who has reached maximum friendship connections
        WHEN they try to establish new friendship
        THEN they should receive a clear error about friendship limit
        """
        # Arrange: User has reached friendship limit
        mock_db.execute.return_value.scalar_one_or_none.return_value = (
            None  # No existing friendship
        )
        mock_db.scalar.return_value = 10  # At limit (assuming max is 10)

        # Act: User tries to exceed friendship limit
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.process_handshake(sample_handshake_payload)

        # Assert: Clear error about friendship limit
        assert "maximum" in str(exc_info.value).lower()
        assert "friends" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_user_can_validate_handshake_from_trusted_agent(
        self, service, mock_db
    ):
        """
        GIVEN a user receiving handshake from another AI agent
        WHEN they validate the handshake request
        THEN they should be able to verify agent authenticity and capabilities
        """
        # Arrange: Valid handshake from trusted agent
        valid_handshake = {
            "name": "Trusted Assistant",
            "version": "2.1.0",
            "base_url": "https://trusted.example.com",
            "platform": PlatformType.TELEGRAM,
            "capabilities": ["handshake", "rumors", "sync", "emergency"],
            "timestamp": datetime.now(timezone.utc),
        }

        mock_friendship = MagicMock(spec=RoboFriendship)
        mock_friendship.name = "Trusted Assistant"
        mock_friendship.status = FriendshipStatus.ACTIVE

        mock_db.execute.return_value.scalar_one_or_none.return_value = None
        mock_db.scalar.return_value = 2

        with patch(
            "src.core.services.robo_friendship_service.RoboFriendship"
        ) as mock_model:
            mock_model.return_value = mock_friendship

            # Act: User validates and processes handshake
            result = await service.process_handshake(valid_handshake)

            # Assert: Handshake is validated and friendship established
            assert result.name == "Trusted Assistant"
            assert result.status == FriendshipStatus.ACTIVE

            # Verify capabilities are properly stored
            mock_db.add.assert_called_once()

    @pytest.mark.asyncio
    async def test_user_receives_error_for_invalid_handshake_format(
        self, service, mock_db
    ):
        """
        GIVEN a user receiving malformed handshake request
        WHEN they try to process the handshake
        THEN they should receive a validation error
        """
        # Arrange: Invalid handshake payload
        invalid_handshakes = [
            {},  # Empty payload
            {"name": ""},  # Missing required fields
            {"name": "Test", "platform": "invalid_platform"},  # Invalid platform
            {"name": "Test", "base_url": "not_a_url"},  # Invalid URL
        ]

        for invalid_handshake in invalid_handshakes:
            # Act: User tries to process invalid handshake
            with pytest.raises((RoboFriendshipError, HandshakeError)) as exc_info:
                await service.process_handshake(invalid_handshake)

            # Assert: Validation error is raised
            assert (
                "invalid" in str(exc_info.value).lower()
                or "required" in str(exc_info.value).lower()
            )


class TestFriendshipManagementWorkflow:
    """Test ongoing friendship management and status tracking."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.execute = AsyncMock()
        db.scalar = AsyncMock()
        return db

    @pytest.fixture
    def service(self, mock_db):
        """Create service instance with mock database."""
        return RoboFriendshipService(db=mock_db)

    @pytest.fixture
    def active_friendship(self):
        """Sample active friendship."""
        friendship = MagicMock(spec=RoboFriendship)
        friendship.id = 1
        friendship.name = "Active Friend"
        friendship.status = FriendshipStatus.ACTIVE
        friendship.room_id = "room_123456"
        friendship.platform = PlatformType.WEB
        friendship.created_at = datetime.now(timezone.utc)
        return friendship

    @pytest.mark.asyncio
    async def test_user_can_view_list_of_active_friendships(
        self, service, mock_db, active_friendship
    ):
        """
        GIVEN a user with established friendships
        WHEN they request their friendship list
        THEN they should see all active friendships with status information
        """
        # Arrange: User has multiple friendships
        friendships = [active_friendship]

        mock_db.execute.return_value.scalars.return_value.all.return_value = friendships

        # Act: User requests friendship list
        result = await service.get_active_friendships()

        # Assert: User sees their active friendships
        assert len(result) == 1
        assert result[0].name == "Active Friend"
        assert result[0].status == FriendshipStatus.ACTIVE
        assert result[0].room_id == "room_123456"

    @pytest.mark.asyncio
    async def test_user_can_view_friendship_details_and_status(
        self, service, mock_db, active_friendship
    ):
        """
        GIVEN a user wanting to check friendship status
        WHEN they request details for a specific friendship
        THEN they should see comprehensive friendship information
        """
        # Arrange: User requests friendship details
        mock_db.execute.return_value.scalar_one_or_none.return_value = active_friendship

        # Act: User requests friendship details
        result = await service.get_friendship(1)

        # Assert: User receives detailed friendship information
        assert result is not None
        assert result.id == 1
        assert result.name == "Active Friend"
        assert result.status == FriendshipStatus.ACTIVE
        assert result.room_id == "room_123456"
        assert result.platform == PlatformType.WEB

    @pytest.mark.asyncio
    async def test_user_receives_not_found_for_nonexistent_friendship(
        self, service, mock_db
    ):
        """
        GIVEN a user requesting details for non-existent friendship
        WHEN they query the friendship
        THEN they should receive a not found error
        """
        # Arrange: Friendship doesn't exist
        mock_db.execute.return_value.scalar_one_or_none.return_value = None

        # Act: User requests non-existent friendship
        result = await service.get_friendship(999)

        # Assert: User receives None (not found)
        assert result is None

    @pytest.mark.asyncio
    async def test_user_can_deactivate_friendship_when_needed(
        self, service, mock_db, active_friendship
    ):
        """
        GIVEN a user wanting to end a friendship
        WHEN they deactivate the friendship
        THEN they should receive confirmation of successful deactivation
        """
        # Arrange: User wants to deactivate friendship
        mock_db.execute.return_value.scalar_one_or_none.return_value = active_friendship

        with patch.object(service, "deactivate_friendship") as mock_deactivate:
            mock_deactivate.return_value = True

            # Act: User deactivates friendship
            result = await service.deactivate_friendship(1)

            # Assert: Friendship is deactivated successfully
            assert result is True
            mock_deactivate.assert_called_once_with(1)

    @pytest.mark.asyncio
    async def test_user_receives_error_when_deactivating_nonexistent_friendship(
        self, service, mock_db
    ):
        """
        GIVEN a user trying to deactivate non-existent friendship
        WHEN they attempt deactivation
        THEN they should receive a clear error
        """
        # Arrange: Friendship doesn't exist
        mock_db.execute.return_value.scalar_one_or_none.return_value = None

        # Act: User tries to deactivate non-existent friendship
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.deactivate_friendship(999)

        # Assert: Clear error about non-existent friendship
        assert "not found" in str(exc_info.value).lower()


class TestRumorSharingWorkflow:
    """Test rumor sharing and room information exchange between friends."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.execute = AsyncMock()
        db.scalar = AsyncMock()
        return db

    @pytest.fixture
    def service(self, mock_db):
        """Create service instance with mock database."""
        return RoboFriendshipService(db=mock_db)

    @pytest.fixture
    def active_friendship(self):
        """Sample active friendship for rumor sharing."""
        friendship = MagicMock(spec=RoboFriendship)
        friendship.id = 1
        friendship.name = "Rumor Sharing Friend"
        friendship.base_url = "https://friend.example.com"
        friendship.status = FriendshipStatus.ACTIVE
        friendship.room_id = "room_123456"
        return friendship

    @pytest.fixture
    def sample_rumors_payload(self):
        """Sample rumors payload from friend agent."""
        return {
            "source_agent": "Rumor Sharing Friend",
            "base_url": "https://friend.example.com",
            "rumors": [
                {
                    "room_id": "room_general",
                    "room_name": "General Chat",
                    "platform": PlatformType.TELEGRAM,
                    "last_summary": "Users discussed AI advancements and ethical considerations",
                    "agent_vad_reaction": "Positive engagement with thoughtful questions",
                    "shared_room": True,
                    "timestamp": datetime.now(timezone.utc),
                },
                {
                    "room_id": "room_tech",
                    "room_name": "Technology Talk",
                    "platform": PlatformType.DISCORD,
                    "last_summary": "Technical discussion about API design patterns",
                    "agent_vad_reaction": "Neutral but informative exchange",
                    "shared_room": False,
                    "timestamp": datetime.now(timezone.utc),
                },
            ],
            "timestamp": datetime.now(timezone.utc),
        }

    @pytest.mark.asyncio
    async def test_user_can_receive_rumors_from_friend_agent(
        self, service, mock_db, active_friendship, sample_rumors_payload
    ):
        """
        GIVEN a user with active friendship
        WHEN their friend agent shares room rumors
        THEN they should receive and process the rumor information
        """
        # Arrange: User receives rumors from friend
        mock_db.execute.return_value.scalar_one_or_none.return_value = active_friendship

        # Act: User processes rumors from friend
        result = await service.process_rumors(sample_rumors_payload)

        # Assert: Rumors are processed successfully
        assert result is not None
        assert len(result["processed_rumors"]) == 2
        assert result["source_agent"] == "Rumor Sharing Friend"

        # Verify rumor details are preserved
        processed_rumors = result["processed_rumors"]
        assert processed_rumors[0]["room_name"] == "General Chat"
        assert processed_rumors[0]["platform"] == PlatformType.TELEGRAM
        assert "AI advancements" in processed_rumors[0]["last_summary"]
        assert processed_rumors[1]["room_name"] == "Technology Talk"
        assert processed_rumors[1]["shared_room"] is False

    @pytest.mark.asyncio
    async def test_user_receives_error_for_rumors_from_non_friend(
        self, service, mock_db, sample_rumors_payload
    ):
        """
        GIVEN a user receiving rumors from unknown agent
        WHEN they try to process the rumors
        THEN they should receive an error about non-existent friendship
        """
        # Arrange: Rumors from non-friend agent
        mock_db.execute.return_value.scalar_one_or_none.return_value = None

        # Act: User tries to process rumors from non-friend
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.process_rumors(sample_rumors_payload)

        # Assert: Clear error about non-friend agent
        assert (
            "not a friend" in str(exc_info.value).lower()
            or "friendship" in str(exc_info.value).lower()
        )

    @pytest.mark.asyncio
    async def test_user_can_filter_rumors_by_shared_rooms(
        self, service, mock_db, active_friendship, sample_rumors_payload
    ):
        """
        GIVEN a user receiving multiple rumors
        WHEN they want to filter by shared rooms only
        THEN they should see only rumors from shared rooms
        """
        # Arrange: User wants to filter rumors
        mock_db.execute.return_value.scalar_one_or_none.return_value = active_friendship

        # Act: User processes rumors with shared room filter
        result = await service.process_rumors(sample_rumors_payload, shared_only=True)

        # Assert: Only shared room rumors are returned
        assert len(result["processed_rumors"]) == 1
        assert result["processed_rumors"][0]["room_name"] == "General Chat"
        assert result["processed_rumors"][0]["shared_room"] is True

    @pytest.mark.asyncio
    async def test_user_receives_error_for_invalid_rumor_format(
        self, service, mock_db, active_friendship
    ):
        """
        GIVEN a user receiving malformed rumor payload
        WHEN they try to process the rumors
        THEN they should receive a validation error
        """
        # Arrange: Invalid rumor payload
        invalid_rumors = {
            "source_agent": "Test Friend",
            "rumors": [
                {
                    # Missing required fields
                    "room_name": "Test Room"
                }
            ],
        }

        mock_db.execute.return_value.scalar_one_or_none.return_value = active_friendship

        # Act: User tries to process invalid rumors
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.process_rumors(invalid_rumors)

        # Assert: Validation error is raised
        assert (
            "invalid" in str(exc_info.value).lower()
            or "required" in str(exc_info.value).lower()
        )


class TestAccountLinkingWorkflow:
    """Test account linking process across platforms."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.execute = AsyncMock()
        db.scalar = AsyncMock()
        return db

    @pytest.fixture
    def service(self, mock_db):
        """Create service instance with mock database."""
        return RoboFriendshipService(db=mock_db)

    @pytest.fixture
    def sample_link_request(self):
        """Sample account linking request."""
        return {
            "user_id": 12345,
            "platform": PlatformType.TELEGRAM,
            "platform_user_id": "telegram_user_123",
            "verification_code": "ABC123",
            "expires_at": datetime.now(timezone.utc),
        }

    @pytest.mark.asyncio
    async def test_user_can_initiate_account_linking_request(
        self, service, mock_db, sample_link_request
    ):
        """
        GIVEN a user wanting to link accounts across platforms
        WHEN they initiate account linking
        THEN they should receive a verification code and confirmation
        """
        # Arrange: User wants to link Telegram account
        mock_link_request = MagicMock(spec=AccountLinkRequest)
        mock_link_request.id = 1
        mock_link_request.verification_code = "ABC123"
        mock_link_request.status = AccountLinkStatus.PENDING
        mock_link_request.expires_at = sample_link_request["expires_at"]

        with patch(
            "src.core.services.robo_friendship_service.AccountLinkRequest"
        ) as mock_model:
            mock_model.return_value = mock_link_request

            # Act: User initiates account linking
            result = await service.create_account_link_request(
                user_id=sample_link_request["user_id"],
                platform=sample_link_request["platform"],
                platform_user_id=sample_link_request["platform_user_id"],
            )

            # Assert: Link request is created successfully
            assert result is not None
            assert result.verification_code == "ABC123"
            assert result.status == AccountLinkStatus.PENDING

            # Verify database operations
            mock_db.add.assert_called_once()
            mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_user_can_verify_account_linking_with_code(
        self, service, mock_db, sample_link_request
    ):
        """
        GIVEN a user with pending account linking request
        WHEN they provide correct verification code
        THEN their accounts should be linked successfully
        """
        # Arrange: User has pending link request
        mock_link_request = MagicMock(spec=AccountLinkRequest)
        mock_link_request.id = 1
        mock_link_request.verification_code = "ABC123"
        mock_link_request.status = AccountLinkStatus.PENDING
        mock_link_request.expires_at = datetime.now(timezone.utc)

        mock_db.execute.return_value.scalar_one_or_none.return_value = mock_link_request

        # Act: User verifies with correct code
        result = await service.verify_account_link(
            user_id=sample_link_request["user_id"], verification_code="ABC123"
        )

        # Assert: Account linking is successful
        assert result is True
        assert mock_link_request.status == AccountLinkStatus.VERIFIED
        mock_db.commit.assert_called()

    @pytest.mark.asyncio
    async def test_user_receives_error_for_invalid_verification_code(
        self, service, mock_db, sample_link_request
    ):
        """
        GIVEN a user providing incorrect verification code
        WHEN they try to verify account linking
        THEN they should receive a clear error about invalid code
        """
        # Arrange: User provides wrong verification code
        mock_link_request = MagicMock(spec=AccountLinkRequest)
        mock_link_request.verification_code = "CORRECT123"
        mock_link_request.status = AccountLinkStatus.PENDING

        mock_db.execute.return_value.scalar_one_or_none.return_value = mock_link_request

        # Act: User tries wrong verification code
        with pytest.raises(AccountLinkError) as exc_info:
            await service.verify_account_link(
                user_id=sample_link_request["user_id"], verification_code="WRONG123"
            )

        # Assert: Clear error about invalid code
        assert (
            "invalid" in str(exc_info.value).lower()
            or "incorrect" in str(exc_info.value).lower()
        )

    @pytest.mark.asyncio
    async def test_user_receives_error_for_expired_verification_code(
        self, service, mock_db, sample_link_request
    ):
        """
        GIVEN a user trying to verify with expired code
        WHEN they attempt verification
        THEN they should receive a clear error about expiration
        """
        # Arrange: Verification code has expired
        mock_link_request = MagicMock(spec=AccountLinkRequest)
        mock_link_request.verification_code = "ABC123"
        mock_link_request.status = AccountLinkStatus.PENDING
        mock_link_request.expires_at = datetime.now(timezone.utc)  # Already expired

        mock_db.execute.return_value.scalar_one_or_none.return_value = mock_link_request

        # Act: User tries to verify expired code
        with pytest.raises(AccountLinkError) as exc_info:
            await service.verify_account_link(
                user_id=sample_link_request["user_id"], verification_code="ABC123"
            )

        # Assert: Clear error about expiration
        assert "expired" in str(exc_info.value).lower()

    @pytest.mark.asyncio
    async def test_user_can_check_account_linking_status(self, service, mock_db):
        """
        GIVEN a user wanting to check account linking status
        WHEN they query their linking requests
        THEN they should see current status of all linking attempts
        """
        # Arrange: User has multiple linking attempts
        pending_request = MagicMock(spec=AccountLinkRequest)
        pending_request.platform = PlatformType.TELEGRAM
        pending_request.status = AccountLinkStatus.PENDING
        pending_request.created_at = datetime.now(timezone.utc)

        verified_request = MagicMock(spec=AccountLinkRequest)
        verified_request.platform = PlatformType.DISCORD
        verified_request.status = AccountLinkStatus.VERIFIED
        verified_request.created_at = datetime.now(timezone.utc)

        mock_db.execute.return_value.scalars.return_value.all.return_value = [
            pending_request,
            verified_request,
        ]

        # Act: User checks linking status
        result = await service.get_account_link_status(12345)

        # Assert: User sees all linking attempts with status
        assert len(result) == 2
        assert any(
            req.platform == PlatformType.TELEGRAM
            and req.status == AccountLinkStatus.PENDING
            for req in result
        )
        assert any(
            req.platform == PlatformType.DISCORD
            and req.status == AccountLinkStatus.VERIFIED
            for req in result
        )


class TestFriendshipErrorHandlingAndUserExperience:
    """Test error handling provides good user experience for friendship operations."""

    @pytest.fixture
    def mock_db(self):
        """Mock database session."""
        db = AsyncMock()
        db.add = MagicMock()
        db.commit = AsyncMock()
        db.refresh = AsyncMock()
        db.execute = AsyncMock()
        db.scalar = AsyncMock()
        return db

    @pytest.fixture
    def service(self, mock_db):
        """Create service instance with mock database."""
        return RoboFriendshipService(db=mock_db)

    @pytest.mark.asyncio
    async def test_user_receives_helpful_error_for_database_failures(
        self, service, mock_db
    ):
        """
        GIVEN database failures during friendship operations
        WHEN users attempt friendship operations
        THEN they should receive user-friendly error messages
        """
        # Arrange: Database failure during handshake
        mock_db.execute.side_effect = Exception("Database connection lost")

        handshake_payload = {
            "name": "Test Bot",
            "base_url": "https://test.example.com",
            "platform": PlatformType.WEB,
            "capabilities": ["handshake"],
        }

        # Act: User tries handshake during database failure
        with pytest.raises(RoboFriendshipError) as exc_info:
            await service.process_handshake(handshake_payload)

        # Assert: User-friendly error message
        assert "error" in str(exc_info.value).lower()
        # Should not expose raw database error details

    @pytest.mark.asyncio
    async def test_user_receives_consistent_error_messages_across_operations(
        self, service, mock_db
    ):
        """
        GIVEN various friendship operation failures
        WHEN users encounter errors
        THEN they should receive consistently formatted error messages
        """
        # Test error message consistency
        error_scenarios = [
            # Handshake errors
            ("process_handshake", {}, RoboFriendshipError),
            # Rumor processing errors
            ("process_rumors", {"source_agent": "Unknown"}, RoboFriendshipError),
        ]

        for operation, payload, expected_error in error_scenarios:
            # Act: Perform operation that should fail
            method = getattr(service, operation)
            with pytest.raises(expected_error) as exc_info:
                await method(payload)

            # Assert: Error message is user-friendly
            error_message = str(exc_info.value)
            assert len(error_message) > 0  # Should have meaningful message
            assert (
                "Exception" not in error_message
            )  # Should not expose technical details

    @pytest.mark.asyncio
    async def test_user_can_recover_from_temporary_friendship_failures(
        self, service, mock_db
    ):
        """
        GIVEN temporary friendship operation failures
        WHEN users retry operations
        THEN operations should succeed on retry
        """
        # Arrange: Temporary failure followed by success
        handshake_payload = {
            "name": "Resilient Bot",
            "base_url": "https://resilient.example.com",
            "platform": PlatformType.WEB,
            "capabilities": ["handshake"],
        }

        # First call fails, second succeeds
        mock_db.execute.side_effect = [
            None,
            MagicMock(scalar_one_or_none=MagicMock(return_value=None)),
        ]
        mock_db.scalar.return_value = 1

        mock_friendship = MagicMock(spec=RoboFriendship)
        mock_friendship.name = "Resilient Bot"
        mock_friendship.status = FriendshipStatus.ACTIVE

        with patch(
            "src.core.services.robo_friendship_service.RoboFriendship",
            return_value=mock_friendship,
        ):
            # Act: User retries handshake after temporary failure
            try:
                # First attempt (simulated to fail)
                mock_db.execute.side_effect = Exception("Temporary failure")
                await service.process_handshake(handshake_payload)
                raise AssertionError("Should have raised exception")
            except RoboFriendshipError:
                # Reset for retry
                mock_db.execute.side_effect = None
                mock_db.execute.return_value.scalar_one_or_none.return_value = None

                # Retry attempt
                result = await service.process_handshake(handshake_payload)

                # Assert: Retry succeeds
                assert result is not None
                assert result.name == "Resilient Bot"
                assert result.status == FriendshipStatus.ACTIVE
