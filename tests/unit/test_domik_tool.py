"""Unit tests for DomikTool."""

import json
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.tools.domik_tool import (
    DirectoryExistsError,
    DomikError,
    DomikTool,
    EmptyQueryError,
    FileExistsError,
    FileNotFoundError,
    InvalidContentError,
    SecurityError,
)


@pytest.fixture
def temp_domik_dir():
    """Create a temporary directory for domik tests."""
    with tempfile.TemporaryDirectory() as temp_dir:
        yield Path(temp_dir)


@pytest.fixture
def mock_event_service():
    """Create a mock event service."""
    service = AsyncMock()
    service.emit = AsyncMock()
    return service


@pytest.fixture
def mock_user():
    """Create a mock user."""
    user = MagicMock()
    user.id = 12345
    return user


@pytest.fixture
def domik_tool(temp_domik_dir, mock_event_service):
    """Create DomikTool instance for testing."""
    return DomikTool(
        admin_id=12345,
        domik_path=str(temp_domik_dir),
        event_service=mock_event_service,
    )


class TestDomikTool:
    """Test cases for DomikTool."""

    @pytest.mark.asyncio
    async def test_read_text_success(self, domik_tool, temp_domik_dir):
        """Test successful file reading."""
        # Create test file
        test_file = temp_domik_dir / "test.txt"
        test_file.write_text("Hello, World!")

        # Read file
        result = await domik_tool.read_text("test.txt")

        assert result["success"] is True
        assert result["data"]["content"] == "Hello, World!"
        assert result["data"]["filename"] == "test.txt"
        assert result["data"]["size"] == 13
        assert result["data"]["lines"] == 1

        # Check event was emitted
        domik_tool.event_service.emit.assert_called_once()
        call_args = domik_tool.event_service.emit.call_args[0][0]
        assert call_args.event_type == "file_read"
        assert call_args.data["filename"] == "test.txt"

    @pytest.mark.asyncio
    async def test_read_text_not_found(self, domik_tool):
        """Test reading non-existent file."""
        result = await domik_tool.read_text("nonexistent.txt")

        assert result["success"] is False
        assert "not found" in result["error"]
        assert "does not exist" in result["message"]

    @pytest.mark.asyncio
    async def test_read_text_outside_directory(self, domik_tool):
        """Test reading file outside domik directory (security check)."""
        result = await domik_tool.read_text("../etc/passwd")

        assert result["success"] is False
        assert "Access denied" in result["error"]
        assert "outside domik directory" in result["message"]

    @pytest.mark.asyncio
    async def test_write_text_success(self, domik_tool, temp_domik_dir):
        """Test successful file writing."""
        content = "Test content\nLine 2"
        result = await domik_tool.write_text("test.txt", content)

        assert result["success"] is True
        assert result["data"]["filename"] == "test.txt"
        assert result["data"]["size"] == len(content)
        assert result["data"]["lines"] == 2

        # Check file was actually written
        test_file = temp_domik_dir / "test.txt"
        assert test_file.exists()
        assert test_file.read_text() == content

        # Check event was emitted
        domik_tool.event_service.emit.assert_called_once()
        call_args = domik_tool.event_service.emit.call_args[0][0]
        assert call_args.event_type == "file_written"
        assert call_args.data["filename"] == "test.txt"

    @pytest.mark.asyncio
    async def test_write_text_overwrite_disabled(self, domik_tool, temp_domik_dir):
        """Test writing to existing file with overwrite disabled."""
        # Create existing file
        test_file = temp_domik_dir / "test.txt"
        test_file.write_text("Original content")

        # Try to write without overwrite
        result = await domik_tool.write_text("test.txt", "New content", overwrite=False)

        assert result["success"] is False
        assert "already exists" in result["error"]
        assert "Use overwrite=True" in result["message"]

        # Check original content is unchanged
        assert test_file.read_text() == "Original content"

    @pytest.mark.asyncio
    async def test_write_text_invalid_content_type(self, domik_tool):
        """Test writing non-string content."""
        result = await domik_tool.write_text("test.txt", 12345)

        assert result["success"] is False
        assert "Invalid content type" in result["error"]
        assert "must be a string" in result["message"]

    @pytest.mark.asyncio
    async def test_list_files_success(self, domik_tool, temp_domik_dir):
        """Test listing files in directory."""
        # Create test files
        (temp_domik_dir / "test1.txt").write_text("File 1")
        (temp_domik_dir / "test2.md").write_text("# Markdown")
        (temp_domik_dir / "test.json").write_text('{"key": "value"}')
        (temp_domik_dir / "test.py").write_text("print('hello')")

        result = await domik_tool.list_files()

        assert result["success"] is True
        assert result["data"]["count"] == 4
        assert result["data"]["total_size"] > 0

        # Check files are sorted
        files = result["data"]["files"]
        filenames = [f["filename"] for f in files]
        assert filenames == sorted(filenames)

        # Check file details
        for file_info in files:
            assert "filename" in file_info
            assert "size" in file_info
            assert "modified" in file_info
            assert "is_text" in file_info

    @pytest.mark.asyncio
    async def test_list_files_with_pattern(self, domik_tool, temp_domik_dir):
        """Test listing files with pattern filter."""
        # Create test files
        (temp_domik_dir / "test1.txt").write_text("File 1")
        (temp_domik_dir / "test2.md").write_text("# Markdown")
        (temp_domik_dir / "other.json").write_text('{"key": "value"}')

        result = await domik_tool.list_files("*.txt")

        assert result["success"] is True
        assert result["data"]["count"] == 1
        assert result["data"]["files"][0]["filename"] == "test1.txt"

    @pytest.mark.asyncio
    async def test_search_text_success(self, domik_tool, temp_domik_dir):
        """Test searching for text in files."""
        # Create test files
        (temp_domik_dir / "file1.txt").write_text("Hello World\nPython is great")
        (temp_domik_dir / "file2.md").write_text("# Python Guide\nPython tutorial")
        (temp_domik_dir / "file3.txt").write_text("JavaScript code")

        result = await domik_tool.search_text("python")

        assert result["success"] is True
        assert result["data"]["query"] == "python"
        assert result["data"]["total_files_searched"] == 2
        assert result["data"]["total_matches"] == 3

        # Check results are sorted by match count (descending)
        results = result["data"]["results"]
        assert results[0]["match_count"] == 2  # file2.md
        assert results[1]["match_count"] == 1  # file1.txt

    @pytest.mark.asyncio
    async def test_search_text_empty_query(self, domik_tool):
        """Test searching with empty query."""
        result = await domik_tool.search_text("")

        assert result["success"] is False
        assert "Empty search query" in result["error"]

    @pytest.mark.asyncio
    async def test_delete_file_success(self, domik_tool, temp_domik_dir):
        """Test successful file deletion."""
        # Create test file
        test_file = temp_domik_dir / "test.txt"
        test_file.write_text("Test content")

        result = await domik_tool.delete_file("test.txt")

        assert result["success"] is True
        assert result["data"]["filename"] == "test.txt"
        assert result["data"]["size"] == 12

        # Check file was actually deleted
        assert not test_file.exists()

        # Check event was emitted
        domik_tool.event_service.emit.assert_called_once()
        call_args = domik_tool.event_service.emit.call_args[0][0]
        assert call_args.event_type == "file_deleted"
        assert call_args.data["filename"] == "test.txt"

    @pytest.mark.asyncio
    async def test_delete_file_not_found(self, domik_tool):
        """Test deleting non-existent file."""
        result = await domik_tool.delete_file("nonexistent.txt")

        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_get_domik_info(self, domik_tool, temp_domik_dir, mock_user):
        """Test getting domik directory information."""
        # Create test structure
        (temp_domik_dir / "file1.txt").write_text("Content 1")
        (temp_domik_dir / "file2.json").write_text('{"data": 2}')
        (temp_domik_dir / "subdir").mkdir()

        result = await domik_tool.get_domik_info(user=mock_user)

        assert result["success"] is True
        assert result["data"]["file_count"] == 2
        assert result["data"]["directory_count"] == 1
        assert result["data"]["total_size"] > 0
        assert result["data"]["admin_id"] == 12345

    @pytest.mark.asyncio
    async def test_create_directory_success(self, domik_tool, temp_domik_dir):
        """Test successful directory creation."""
        result = await domik_tool.create_directory("test_dir")

        assert result["success"] is True
        assert result["data"]["dirname"] == "test_dir"
        assert "static/domik/test_dir" in result["data"]["path"]

        # Check directory was actually created
        test_dir = temp_domik_dir / "test_dir"
        assert test_dir.exists()
        assert test_dir.is_dir()

        # Check event was emitted
        domik_tool.event_service.emit.assert_called_once()
        call_args = domik_tool.event_service.emit.call_args[0][0]
        assert call_args.event_type == "directory_created"
        assert call_args.data["dirname"] == "test_dir"

    @pytest.mark.asyncio
    async def test_create_directory_already_exists(self, domik_tool, temp_domik_dir):
        """Test creating directory that already exists."""
        # Create existing directory
        (temp_domik_dir / "existing").mkdir()

        result = await domik_tool.create_directory("existing")

        assert result["success"] is False
        assert "already exists" in result["error"]

    @pytest.mark.asyncio
    async def test_update_webapp_data(self, domik_tool, temp_domik_dir):
        """Test updating webapp data file."""
        data = {"message": "Hello", "count": 42, "items": ["a", "b", "c"]}

        result = await domik_tool.update_webapp_data(data)

        assert result["success"] is True
        assert result["data"]["filename"] == "app_data.json"

        # Check file was created with correct JSON
        data_file = temp_domik_dir / "app_data.json"
        assert data_file.exists()

        file_content = json.loads(data_file.read_text())
        assert file_content == data

    @pytest.mark.asyncio
    async def test_create_nested_directory(self, domik_tool, temp_domik_dir):
        """Test creating nested directory structure."""
        result = await domik_tool.create_directory("level1/level2/level3")

        assert result["success"] is True

        # Check nested directories were created
        nested_dir = temp_domik_dir / "level1" / "level2" / "level3"
        assert nested_dir.exists()
        assert nested_dir.is_dir()

    @pytest.mark.asyncio
    async def test_write_to_nested_directory(self, domik_tool, temp_domik_dir):
        """Test writing file to nested directory."""
        # Create nested directory first
        await domik_tool.create_directory("subdir")

        # Write file to nested directory
        result = await domik_tool.write_text("subdir/test.txt", "Nested content")

        assert result["success"] is True

        # Check file was created in nested directory
        nested_file = temp_domik_dir / "subdir" / "test.txt"
        assert nested_file.exists()
        assert nested_file.read_text() == "Nested content"

    @pytest.mark.asyncio
    async def test_security_checks(self, domik_tool):
        """Test security checks prevent directory traversal."""
        # Various directory traversal attempts
        malicious_paths = [
            "../../../etc/passwd",
            "/etc/passwd",
            "..\\..\\windows\\system32\\config\\sam",
            "folder/../../../etc/passwd",
        ]

        for path in malicious_paths:
            # Test read
            result = await domik_tool.read_text(path)
            assert result["success"] is False
            assert "Access denied" in result["error"]

            # Test write
            result = await domik_tool.write_text(path, "malicious")
            assert result["success"] is False
            assert "Access denied" in result["error"]

            # Test delete
            result = await domik_tool.delete_file(path)
            assert result["success"] is False
            assert "Access denied" in result["error"]

    @pytest.mark.asyncio
    async def test_error_hierarchy(self):
        """Test that custom exceptions have proper inheritance."""
        assert issubclass(SecurityError, DomikError)
        assert issubclass(FileNotFoundError, DomikError)
        assert issubclass(FileExistsError, DomikError)
        assert issubclass(InvalidContentError, DomikError)
        assert issubclass(EmptyQueryError, DomikError)
        assert issubclass(DirectoryExistsError, DomikError)

    @pytest.mark.asyncio
    async def test_security_error_messages(self, domik_tool):
        """Test SecurityError messages are properly handled."""
        result = await domik_tool.read_text("../../../etc/passwd")
        assert result["success"] is False
        assert "Access denied - path outside domik directory" in result["error"]
        assert "Cannot access files outside the domik directory" in result["message"]

    @pytest.mark.asyncio
    async def test_empty_query_error(self, domik_tool):
        """Test EmptyQueryError for search operations."""
        result = await domik_tool.search_text("")
        assert result["success"] is False
        assert "Empty search query" in result["error"]
        assert "Search query cannot be empty" in result["message"]

    @pytest.mark.asyncio
    async def test_invalid_content_error(self, domik_tool):
        """Test InvalidContentError for non-string content."""
        result = await domik_tool.write_text("test.txt", 12345)
        assert result["success"] is False
        assert "Invalid content type" in result["error"]
        assert "Content must be a string" in result["message"]

    @pytest.mark.asyncio
    async def test_directory_exists_error(self, domik_tool, temp_domik_dir):
        """Test DirectoryExistsError for existing directories."""
        # Create existing directory
        (temp_domik_dir / "existing").mkdir()

        result = await domik_tool.create_directory("existing")
        assert result["success"] is False
        assert "already exists" in result["error"]
        assert "Directory 'existing' already exists" in result["message"]

    @pytest.mark.asyncio
    async def test_type_specific_return_types(self, domik_tool, temp_domik_dir):
        """Test that return types are properly typed."""
        # Create test file
        test_file = temp_domik_dir / "test.txt"
        test_file.write_text("Test content")

        # Test read_text return type
        result = await domik_tool.read_text("test.txt")
        assert isinstance(result, dict)
        assert "success" in result
        assert "data" in result or "error" in result
        assert "message" in result

        # Test list_files return type
        result = await domik_tool.list_files()
        assert isinstance(result, dict)
        if result["success"]:
            assert "files" in result["data"]
            assert isinstance(result["data"]["files"], list)

    @pytest.mark.asyncio
    async def test_json_serialization_validation(self, domik_tool):
        """Test JSON serialization validation in update_webapp_data."""
        # Test valid data
        valid_data = {"key": "value", "number": 42, "list": [1, 2, 3]}
        result = await domik_tool.update_webapp_data(valid_data)
        assert result["success"] is True

        # Test invalid data (non-serializable)
        class NotSerializable:
            pass

        invalid_data = {"key": NotSerializable()}
        result = await domik_tool.update_webapp_data(invalid_data)
        assert result["success"] is False
        assert "JSON-serializable" in result["error"]
