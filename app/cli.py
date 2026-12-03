"""Local command-line interface."""

from __future__ import annotations

import argparse
import asyncio
import sys
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

import psycopg

from app import local
from app.collection import validate_collection_name
from app.config import get_settings
from app.storage import collections, documents, jobs
from app.storage.database import Database
from app.storage.records import Collection

if TYPE_CHECKING:
    from app.retrieval import SearchResult

# ---------------------------------------------------------------------------
# Synchronous command entry point
# ---------------------------------------------------------------------------
# The installed console script starts the asynchronous command workflow here.


def main(arguments: list[str] | None = None) -> int:
    """Run the CLI and map operational failures to exit codes.

    Args:
        arguments: Optional command-line arguments; defaults to process arguments.

    Returns:
        Process exit code.
    """

    try:
        return asyncio.run(_run(arguments))
    except KeyboardInterrupt:
        print(
            "Stopped waiting; the submitted job remains available to the worker.",
            file=sys.stderr,
        )

        return 130


# ---------------------------------------------------------------------------
# Command execution
# ---------------------------------------------------------------------------
# Each command calls application modules directly rather than the HTTP API.


async def _run(arguments: list[str] | None = None) -> int:
    """Parse and dispatch a CLI command to the backend.

    Args:
        arguments: Optional command-line arguments; defaults to process arguments.

    Returns:
        Process exit code.
    """

    parser = _build_parser()
    namespace = parser.parse_args(arguments)
    if namespace.data_dir is not None and namespace.command in {
        "start",
        "status",
        "stop",
        "reset",
    }:
        parser.error(
            "--data-dir is not supported by local lifecycle commands. "
            "Set RAG_DATA_DIR in .env before starting the worker so all commands "
            "share the same staging directory."
        )

    try:
        local.load_environment()

        if namespace.command == "start":
            return local.start()

        if namespace.command == "status":
            return local.status()

        if namespace.command == "stop":
            return local.stop()

        if namespace.command == "reset":
            return local.reset(yes=namespace.yes)

    except (OSError, LookupError, ValueError, psycopg.Error, local.LocalError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    provider_errors: tuple[type[Exception], ...] = ()
    if namespace.command in {"add", "search", "ask"}:
        from app.embeddings import EmbeddingError
        from app.generation import GenerationError, answer
        from app.ingestion import enqueue_file
        from app.retrieval import search

        provider_errors = (EmbeddingError, GenerationError)

    try:
        settings = get_settings()

        if namespace.data_dir is not None:
            settings = replace(settings, data_dir=namespace.data_dir)

        storage = Database(settings.database_url)

        if namespace.command == "collection":
            if namespace.collection_command == "create":
                created = await collections.create_collection(
                    storage,
                    name=validate_collection_name(namespace.name),
                    embedding_provider=settings.embedding_provider,
                    embedding_model=settings.embedding_model_name,
                )

                print(f"Created collection {created.name} ({created.id}).")
                return 0

            for item in await collections.list_collections(storage, limit=100):
                print(
                    f"{item.id}  {item.name}  "
                    f"({item.embedding_provider}/{item.embedding_model})"
                )

            return 0

        if namespace.command == "sources":
            for source in await documents.list_sources(
                storage, pending_deletion=namespace.pending_deletion, limit=100
            ):
                pending = (
                    f", deleted after {source.delete_after:%Y-%m-%d}"
                    if source.delete_after is not None
                    else ""
                )

                print(
                    f"{source.id}  {source.title} "
                    f"({source.chunk_count} chunks{pending})"
                )

            return 0

        if namespace.command == "add":
            collection = await _find_collection(storage, namespace.collection)
            result = await enqueue_file(
                namespace.source,
                collection_id=collection.id,
                settings=settings,
                storage=storage,
                reindex=namespace.reindex,
                extraction_method=namespace.extraction_method,
            )

            if result.job is None:
                print(f"{result.source.title} is already indexed.")
                return 0

            print(f"Queued {result.source.title} (job {result.job.id}).")

            if namespace.no_wait:
                return 0

            previous = None

            while True:
                job = await jobs.get_ingestion_job(storage, result.job.id)

                if job is None:
                    raise ValueError("The ingestion job was not found")

                progress = (job.status, job.stage, job.processed, job.total)
                if progress != previous:
                    counts = (
                        f" {job.processed}/{job.total}"
                        if job.processed is not None and job.total is not None
                        else ""
                    )

                    print(
                        f"{job.status}: {job.stage or 'waiting for worker'}{counts}",
                        file=sys.stderr,
                    )

                    previous = progress

                if job.status == "completed":
                    action = "Reindexed" if namespace.reindex else "Added"
                    print(f"{action} {result.source.title} ({job.total} chunks).")
                    return 0

                if job.status == "failed":
                    raise ValueError(job.error or "Ingestion failed")

                await asyncio.sleep(0.25)

        if namespace.command == "job":
            job = await jobs.get_ingestion_job(storage, namespace.job_id)

            if job is None:
                raise ValueError("The ingestion job was not found")

            print(f"{job.id}: {job.status} ({job.stage or 'waiting for worker'})")

            if job.error:
                print(job.error, file=sys.stderr)

            return int(job.status == "failed")

        if namespace.command == "search":
            collection = await _find_collection(storage, namespace.collection)
            _print_matches(
                await search(
                    namespace.query,
                    collection_id=collection.id,
                    limit=namespace.limit,
                    method=namespace.method,
                    window=namespace.window,
                    assembly=namespace.assembly,
                    settings=settings,
                    storage=storage,
                )
            )

            return 0

        if namespace.command == "ask":
            collection = await _find_collection(storage, namespace.collection)
            result = await answer(
                namespace.question,
                collection_id=collection.id,
                limit=namespace.limit,
                method=namespace.method,
                window=namespace.window,
                assembly=namespace.assembly,
                settings=settings,
                storage=storage,
            )

            print(result.text)

            if result.citations:
                print("\nReferences:")

                for citation in result.citations:
                    print(
                        f"[{citation.id}] {citation.source_title} "
                        f"(chunk {citation.chunk_index}, source {citation.source_id})"
                    )

            return 0

    except (
        OSError,
        LookupError,
        ValueError,
        psycopg.Error,
        *provider_errors,
        local.LocalError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    parser.error("A command is required")

    return 2


async def _find_collection(storage: Database, reference: str) -> Collection:
    """Resolve a collection given on the command line.

    Args:
        storage: Database handle used for the lookup.
        reference: Collection name, UUID, or UUID prefix of at least 4 characters.

    Returns:
        The single matching collection.

    Raises:
        LookupError: Nothing matches, or a shared name matches several collections.
    """

    matches = await collections.find_collections(storage, reference)
    if not matches:
        raise LookupError(
            f"Collection {reference!r} not found; create it with: "
            f"rag collection create {reference!r}"
        )

    if len(matches) > 1:
        choices = "\n".join(
            f"  {match.id.hex[:8]}  {match.name}  created {match.created_at:%Y-%m-%d %H:%M}"
            for match in matches
        )

        raise LookupError(
            f"{reference!r} matches several collections; "
            f"pass an ID prefix to --collection instead:\n{choices}"
        )

    return matches[0]


# ---------------------------------------------------------------------------
# Command-line parsing
# ---------------------------------------------------------------------------
# Argument parsing is kept separate from execution to make commands easy to test.


def _build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser and supported subcommands.

    Returns:
        Parser with the supported CLI subcommands.
    """

    parser = argparse.ArgumentParser(prog="rag")
    parser.add_argument(
        "--data-dir",
        type=Path,
        help="Temporary staging directory; not supported by start/status/stop/reset.",
    )

    commands = parser.add_subparsers(dest="command")
    commands.add_parser(
        "start", help="Start local PostgreSQL and the background ingestion worker."
    )

    commands.add_parser("status", help="Check local PostgreSQL and worker readiness.")
    commands.add_parser(
        "stop", help="Stop local services while preserving indexed data."
    )

    reset_parser = commands.add_parser(
        "reset", help="Delete local indexed data (requires confirmation)."
    )

    reset_parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm destructive local reset without prompting.",
    )

    collection_parser = commands.add_parser("collection", help="Manage collections.")
    collection_commands = collection_parser.add_subparsers(
        dest="collection_command", required=True
    )

    create_parser = collection_commands.add_parser(
        "create", help="Create a collection in the configured embedding space."
    )

    create_parser.add_argument("name")
    collection_commands.add_parser("list", help="List collections.")

    sources_parser = commands.add_parser("sources", help="Inspect indexed sources.")
    sources_commands = sources_parser.add_subparsers(
        dest="sources_command", required=True
    )

    sources_list_parser = sources_commands.add_parser(
        "list", help="List sources in any collection or none."
    )

    sources_list_parser.add_argument(
        "--pending-deletion",
        action="store_true",
        help="Only list sources that no collection contains anymore.",
    )

    add_parser = commands.add_parser("add", help="Index a supported document file.")
    add_parser.add_argument("source", type=Path)
    add_parser.add_argument(
        "--reindex", action="store_true", help="Replace existing chunks and embeddings."
    )

    add_parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Return after durable submission without waiting for the worker.",
    )

    add_parser.add_argument(
        "--extraction-method",
        choices=["parser", "visual"],
        default="parser",
        help="Document extraction method (default: parser).",
    )

    job_parser = commands.add_parser("job", help="Inspect an ingestion job.")
    job_parser.add_argument("job_id", type=UUID)

    search_parser = commands.add_parser("search", help="Search indexed source chunks.")
    search_parser.add_argument("query")

    ask_parser = commands.add_parser(
        "ask", help="Generate an answer grounded in retrieved sources."
    )

    ask_parser.add_argument("question")

    for command_parser in (add_parser, search_parser, ask_parser):
        command_parser.add_argument(
            "--collection",
            required=True,
            help="Collection name, UUID, or UUID prefix to read or write.",
        )

    for command_parser in (search_parser, ask_parser):
        command_parser.add_argument(
            "--limit", type=int, help="Number of matches (window: seed chunks)."
        )

        command_parser.add_argument(
            "--method", choices=["window", "cosine", "lexical", "hybrid"]
        )

        command_parser.add_argument(
            "--window", type=int, help="Neighbors on each side of a seed (default: 2)."
        )

        command_parser.add_argument(
            "--assembly",
            choices=["document", "score"],
            default="document",
            help="Window assembly: merged document order (default) or ranked seeds first.",
        )

    return parser


# ---------------------------------------------------------------------------
# Terminal output
# ---------------------------------------------------------------------------
# Search results are rendered in one place for consistent CLI output.


def _print_matches(matches: list[SearchResult]) -> None:
    """Print retrieved source passages to standard output.

    Args:
        matches: Retrieved source passages to display.
    """

    if not matches:
        print("No matching source chunks found.")
        return

    for match in matches:
        label = "context" if match.score is None else f"score {match.score:.2f}"
        print(f"{match.source_title} (chunk {match.chunk_index}, {label})")
        print(match.content)
        print()


# Direct module execution also supports python -m app.cli.

if __name__ == "__main__":
    raise SystemExit(main())
