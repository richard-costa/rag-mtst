"""CLI argument validation without local service side effects."""

import subprocess
import sys
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app import cli, generation, ingestion, retrieval
from app.config import Settings
from app.embeddings import EmbeddingError

_COLLECTION_ID = UUID("00000000-0000-0000-0000-00000000000a")


@pytest.mark.parametrize(
    "arguments",
    [
        ["--help"],
        ["status"],
        ["stop"],
        ["reset"],
        ["collection", "list"],
        ["sources", "list"],
        ["job", "00000000-0000-0000-0000-000000000001"],
    ],
)
def test_lightweight_commands_do_not_import_provider_sdks(arguments):
    script = """
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock
from app import cli
from app.config import Settings

cli.local.load_environment = lambda: None
cli.local.status = lambda: 0
cli.local.stop = lambda: 0
cli.local.reset = lambda **kwargs: 0
cli.get_settings = lambda: Settings()
cli.collections.list_collections = AsyncMock(return_value=[])
cli.documents.list_sources = AsyncMock(return_value=[])
cli.jobs.get_ingestion_job = AsyncMock(
    return_value=SimpleNamespace(id="job-id", status="completed", stage=None, error=None)
)
try:
    cli.main(sys.argv[1:])
except SystemExit as error:
    if error.code:
        raise

loaded = [name for name in ("openai", "anthropic") if name in sys.modules]
if loaded:
    raise AssertionError(f"Unexpected provider imports: {loaded}")
"""
    result = subprocess.run(
        [sys.executable, "-c", script, *arguments],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


@pytest.fixture(autouse=True)
def existing_collection(monkeypatch):
    """Resolve every collection except `missing` and `shared` without a database."""

    async def find_collections(storage, reference):
        if reference == "missing":
            return []

        if reference == "shared":
            return [
                SimpleNamespace(
                    id=UUID(f"{index:08x}-0000-0000-0000-000000000000"),
                    name="shared",
                    created_at=datetime(2026, 11, 30, 12, index, tzinfo=UTC),
                )
                for index in (1, 2)
            ]

        return [SimpleNamespace(id=_COLLECTION_ID)]

    monkeypatch.setattr(cli.collections, "find_collections", find_collections)


@pytest.mark.parametrize("command", ["start", "status", "stop", "reset"])
async def test_lifecycle_rejects_data_dir_before_loading_environment(
    command, monkeypatch, tmp_path, capsys
):
    monkeypatch.setattr(
        cli.local,
        "load_environment",
        lambda: pytest.fail("Invalid arguments must not load configuration"),
    )

    with pytest.raises(SystemExit) as error:
        await cli._run(["--data-dir", str(tmp_path), command])

    assert error.value.code == 2
    assert "RAG_DATA_DIR" in capsys.readouterr().err


async def test_add_preserves_explicit_staging_override(monkeypatch, tmp_path):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    submit = AsyncMock(
        return_value=SimpleNamespace(
            source=SimpleNamespace(title="sample.md"), job=None
        )
    )

    monkeypatch.setattr(ingestion, "enqueue_file", submit)

    assert (
        await cli._run(
            ["--data-dir", str(tmp_path), "add", "sample.md", "--collection", "a"]
        )
        == 0
    )
    assert submit.call_args.kwargs["settings"].data_dir == tmp_path
    assert submit.call_args.kwargs["collection_id"] == _COLLECTION_ID


@pytest.mark.parametrize("command", ["add", "search", "ask"])
async def test_data_commands_require_an_existing_collection(
    monkeypatch, capsys, command
):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(
        ingestion, "enqueue_file", AsyncMock(side_effect=AssertionError)
    )
    monkeypatch.setattr(retrieval, "search", AsyncMock(side_effect=AssertionError))
    monkeypatch.setattr(generation, "answer", AsyncMock(side_effect=AssertionError))

    with pytest.raises(SystemExit) as error:
        await cli._run([command, "sample.md"])

    assert error.value.code == 2
    assert await cli._run([command, "sample.md", "--collection", "missing"]) == 1
    assert "rag collection create 'missing'" in capsys.readouterr().err


async def test_shared_names_require_an_id_prefix(monkeypatch, capsys):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(retrieval, "search", AsyncMock(side_effect=AssertionError))

    assert await cli._run(["search", "text", "--collection", "shared"]) == 1

    error = capsys.readouterr().err
    assert "matches several collections" in error
    assert "00000001  shared  created 2026-11-30 12:01" in error
    assert "00000002  shared  created 2026-11-30 12:02" in error


@pytest.mark.parametrize(
    "arguments,command,keywords",
    [
        (["start"], "start", {}),
        (["status"], "status", {}),
        (["stop"], "stop", {}),
        (["reset"], "reset", {"yes": False}),
        (["reset", "--yes"], "reset", {"yes": True}),
    ],
)
async def test_lifecycle_commands_delegate_to_local_management(
    monkeypatch, arguments, command, keywords
):
    calls = []
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli.local, command, lambda **kwargs: calls.append(kwargs) or 7)

    assert await cli._run(arguments) == 7
    assert calls == [keywords]


@pytest.mark.parametrize("command", ["start", "status", "stop", "reset"])
async def test_lifecycle_errors_are_reported(command, monkeypatch, capsys):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)

    def fail(**kwargs):
        raise cli.local.LocalError("lifecycle failed")

    monkeypatch.setattr(cli.local, command, fail)

    assert await cli._run([command]) == 1
    assert "error: lifecycle failed" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("command", "module", "function", "error_type"),
    [
        ("add", ingestion, "enqueue_file", EmbeddingError),
        ("search", retrieval, "search", EmbeddingError),
        ("ask", generation, "answer", generation.GenerationError),
    ],
)
async def test_data_command_provider_errors_are_reported(
    command, module, function, error_type, monkeypatch, capsys
):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(module, function, AsyncMock(side_effect=error_type("failed")))

    assert await cli._run([command, "sample", "--collection", "a"]) == 1
    assert "error: failed" in capsys.readouterr().err


async def test_missing_command_is_a_usage_error(monkeypatch):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)

    with pytest.raises(SystemExit) as error:
        await cli._run([])

    assert error.value.code == 2


def _job(status, error=None):
    return SimpleNamespace(
        id="job-id",
        status=status,
        stage=None,
        processed=None,
        total=None,
        error=error,
    )


@pytest.mark.parametrize(
    "job,code,stderr",
    [
        (None, 1, "error: The ingestion job was not found"),
        (_job("failed", "Ingestion failed; resubmit."), 1, "Ingestion failed"),
        (_job("completed"), 0, ""),
    ],
)
async def test_job_command_reports_status_and_failures(
    monkeypatch, capsys, job, code, stderr
):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(cli.jobs, "get_ingestion_job", AsyncMock(return_value=job))

    assert await cli._run(["job", "00000000-0000-0000-0000-000000000001"]) == code
    assert stderr in capsys.readouterr().err


async def test_add_reports_a_job_that_disappears_while_waiting(monkeypatch, capsys):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(
        ingestion,
        "enqueue_file",
        AsyncMock(
            return_value=SimpleNamespace(
                source=SimpleNamespace(title="sample.md"),
                job=SimpleNamespace(id="job-id"),
            )
        ),
    )

    monkeypatch.setattr(cli.jobs, "get_ingestion_job", AsyncMock(return_value=None))

    assert await cli._run(["add", "sample.md", "--collection", "a"]) == 1
    assert "The ingestion job was not found" in capsys.readouterr().err


async def test_search_without_matches_says_so(monkeypatch, capsys):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    monkeypatch.setattr(retrieval, "search", AsyncMock(return_value=[]))

    assert await cli._run(["search", "anything", "--collection", "a"]) == 0
    assert capsys.readouterr().out == "No matching source chunks found.\n"


def test_interrupted_wait_leaves_the_job_queued(monkeypatch, capsys):
    def interrupted(coroutine):
        coroutine.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.asyncio, "run", interrupted)

    assert cli.main(["add", "sample.md"]) == 130
    assert "remains available to the worker" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["search", "ask"])
async def test_cli_forwards_window_assembly(monkeypatch, command):
    monkeypatch.setattr(cli.local, "load_environment", lambda: None)
    monkeypatch.setattr(cli, "get_settings", lambda: Settings())
    backend = AsyncMock(
        return_value=[]
        if command == "search"
        else SimpleNamespace(text="ok", citations=[])
    )

    monkeypatch.setattr(
        retrieval if command == "search" else generation,
        "search" if command == "search" else "answer",
        backend,
    )

    assert (
        await cli._run(
            [
                command,
                "question",
                "--method",
                "window",
                "--assembly",
                "score",
                "--collection",
                "team-a",
            ]
        )
        == 0
    )
    assert backend.call_args.kwargs["assembly"] == "score"
    assert backend.call_args.kwargs["collection_id"] == _COLLECTION_ID
