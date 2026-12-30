#!/usr/bin/env python3
#
# Copyright (C) 2021-2026 James Cherti
# URL: https://github.com/jamescherti/pathaction
#
# This program is free software: you can redistribute it and/or modify it under
# the terms of the GNU General Public License as published by the Free Software
# Foundation, either version 3 of the License, or (at your option) any later
# version.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program. If not, see <https://www.gnu.org/licenses/>.
#
"""Provide useful methods that PathAction uses."""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

from prompt_toolkit import PromptSession
from prompt_toolkit.formatted_text import ANSI
from prompt_toolkit.input.base import PipeInput
from prompt_toolkit.input.typeahead import clear_typeahead
from prompt_toolkit.output.plain_text import PlainTextOutput

try:
    from colorama import Fore, Style
except ImportError:

    class Fore:  # type: ignore[no-redef]
        """Provide fallback text colors."""

        WHITE: str = ""
        GREEN: str = ""
        RED: str = ""
        YELLOW: str = ""

    class Style:  # type: ignore[no-redef]
        """Provide fallback text styles."""

        RESET_ALL: str = ""


from .exceptions import PathActionError

if TYPE_CHECKING:
    from collections.abc import Callable

    from prompt_toolkit.input.base import Input
    from prompt_toolkit.output.base import Output


class Util:
    """Provide helper methods for CLI formatting and execution."""

    IS_A_TTY = (hasattr(sys.stdout, "isatty") and sys.stdout.isatty()) and (
        ("TERM" not in os.environ)
        or ("TERM" in os.environ and os.environ["TERM"] != "dumb")
    )
    COLOR_TEXT = Fore.WHITE
    COLOR_HIGHLIGHT = Fore.GREEN
    COLOR_ERROR = Fore.RED
    COLOR_SUCCESS = Fore.GREEN
    COLOR_QUESTION = Fore.YELLOW

    @staticmethod
    def error(message: str) -> None:
        """Print an error message directly to sys.stderr."""
        print(Path(sys.argv[0]).name + ": Error: " + message, file=sys.stderr)

    @staticmethod
    def which(cmd: str, cwd: str | None = None, env_path: str | None = None) -> str:
        """Return the path which conforms to the given mode on the PATH."""
        cwd_path = Path(cwd).absolute() if cwd else Path.cwd()

        if not cwd_path.exists():
            raise PathActionError(f"'{cwd_path}' does not exist")

        if not cwd_path.is_dir():
            raise PathActionError(f"'{cwd_path}' is not a directory")

        cmd_path = Path(cmd)
        relative = cmd != cmd_path.name

        resolved: str | None = None

        if relative or cmd_path.is_absolute():
            target = cmd_path if cmd_path.is_absolute() else cwd_path / cmd
            resolved = shutil.which(str(target))
        else:
            paths = os.environ.get("PATH", "") if env_path is None else env_path
            resolved = shutil.which(cmd, path=paths)

        if resolved:
            return resolved

        paths_str = os.environ.get("PATH", "") if env_path is None else env_path
        raise PathActionError(
            f"the command '{cmd}' wasn't found in $PATH \"{paths_str}\" "
            f"or in '{cwd_path}'."
        )

    @staticmethod
    def color(color: str, string: str = "") -> str:
        """Return text formatted with colorama styles."""
        color_reset: int | str = Style.RESET_ALL
        if not Util.IS_A_TTY:
            color = ""
            color_reset = ""
        return f"{color}{string}{color_reset}"

    @staticmethod
    def pcolor(
        color: str,
        string: str = "",
        prefix: str = "",
        file: TextIO = sys.stderr,
    ) -> str:
        """Print a colored string with an optional prefix."""
        colored_text = Util.color(color, string)
        prefix_str = Util.color(Util.COLOR_HIGHLIGHT, prefix)
        result = f"{prefix_str}{colored_text}"
        print(result, file=file)
        return result

    @staticmethod
    def _prompt_output() -> Output | None:
        """Return a plain-text prompt output when stdout is not a terminal."""
        if hasattr(sys.stdout, "isatty") and not sys.stdout.isatty():
            # The default Windows output requires a console screen buffer and
            # fails when stdout is a pipe; render as plain text the way
            # prompt_toolkit does on POSIX when stdout is not a terminal.
            return PlainTextOutput(sys.stdout)
        return None

    @staticmethod
    def _clear_stdin(session: PromptSession[str], *, stdin_is_tty: bool) -> None:
        """Drop buffered keys so stale input cannot answer the question."""
        if stdin_is_tty and not isinstance(
            session.app.input, PipeInput
        ):  # pragma: no cover
            while session.app.input.read_keys():  # pragma: no cover
                pass  # pragma: no cover
            session.app.input.flush_keys()  # pragma: no cover
        clear_typeahead(session.app.input)

    @staticmethod
    def _reads_console_only(session_input: Input) -> bool:
        """Return True when the prompt input only reads console records."""
        console_only = False
        if sys.platform == "win32":
            # Keep the comparison literal so that mypy skips this
            # Windows-only import when running on other platforms.
            from prompt_toolkit.input.win32 import Win32Input  # noqa: PLC0415

            console_only = isinstance(session_input, Win32Input)
        return console_only

    @staticmethod
    def _ask_question_from_pipe(
        question: str,
        answers: list[str],
        timeout: int,
        hook_invalid_entry: Callable[[str], None],
    ) -> str:
        """Read an answer line by line from a pipe, without prompt_toolkit."""
        deadline = time.monotonic() + timeout if timeout > 0 else 0.0
        while True:
            if timeout > 0 and time.monotonic() >= deadline:
                raise TimeoutError  # pragma: no cover
            print("\n" + question, end="", file=sys.stdout, flush=True)
            line = sys.stdin.readline()
            if not line:
                raise PathActionError(
                    "stdin reached end of file while an answer was "
                    "expected; interactive prompts require a terminal"
                ) from None
            answer = line.strip()
            if answer in answers:
                return answer
            hook_invalid_entry("")

    @staticmethod
    def ask_question(
        question: str,
        answers: list[str],
        timeout: int = 0,
        hook_invalid_entry: Callable[[str], None] = lambda _: None,
        *,
        empty_stdin: bool = True,
    ) -> str:
        """Prompt a question and wait for specific answers.

        Raises PathActionError if a non-interactive stdin reaches EOF
        before a valid answer is provided.
        """
        session: PromptSession[str] = PromptSession(output=Util._prompt_output())
        should_empty_stdin = empty_stdin
        deadline = time.monotonic() + timeout if timeout > 0 else 0.0
        timer_handle: asyncio.TimerHandle | None = None
        stdin_is_tty = hasattr(sys.stdin, "isatty") and sys.stdin.isatty()

        if not stdin_is_tty and Util._reads_console_only(session.app.input):
            # prompt_toolkit only reads console records on Windows, so a
            # piped stdin would hang forever: read answers line-wise.
            return Util._ask_question_from_pipe(
                question, answers, timeout, hook_invalid_entry
            )

        def alarm_handler() -> None:
            """Handle the timeout signal."""
            if session.app.is_running:  # pragma: no cover
                session.app.exit(exception=TimeoutError())  # pragma: no cover

        def pre_run() -> None:
            nonlocal should_empty_stdin, timer_handle
            # Empty stdin only when it is an interactive terminal; with
            # piped stdin the drain would swallow the only available answer.
            if should_empty_stdin:
                should_empty_stdin = False
                Util._clear_stdin(session, stdin_is_tty=stdin_is_tty)

            if timeout > 0:
                remaining = max(0.0, deadline - time.monotonic())
                loop = asyncio.get_running_loop()
                timer_handle = loop.call_later(remaining, alarm_handler)

        while True:
            try:
                if timeout > 0 and time.monotonic() >= deadline:
                    raise TimeoutError  # pragma: no cover

                prompt_message = ANSI(Util.color(Util.COLOR_QUESTION, "\n" + question))
                answer = session.prompt(prompt_message, pre_run=pre_run)
            except KeyboardInterrupt:  # pragma: no cover
                # Ignore SIGINT (CTRL-C)
                answer = ""  # pragma: no cover
            except EOFError:  # pragma: no cover
                # Ignore EOF (CTRL-D) on a terminal. With a non-interactive
                # stdin, EOF means no further answer can ever arrive, so
                # abort instead of re-prompting forever.
                if not stdin_is_tty:
                    raise PathActionError(
                        "stdin reached end of file while an answer was "
                        "expected; interactive prompts require a terminal"
                    ) from None
                answer = ""  # pragma: no cover
            finally:
                if timer_handle is not None:
                    timer_handle.cancel()  # cancel the alarm
                    timer_handle = None

            answer = answer.strip()

            if answer in answers:
                return answer

            answer = ""  # pragma: no cover
            hook_invalid_entry(answer)

    @staticmethod
    def file_ends_with(path_prefix: str, path_suffixes: list[str]) -> list[str]:
        """Return valid system paths that end with given suffixes.

        Args:
            path_prefix: Base path prefix.
            path_suffixes: List of file suffixes to attempt appending.
        """
        result: list[str] = []
        for cur_path_suffix in path_suffixes:
            cur_file = f"{path_prefix}{cur_path_suffix}"
            if Path(cur_file).is_file() and cur_file not in result:
                result.append(cur_file)
        return result

    @staticmethod
    def read_shebang(path: str) -> str:
        """Return the shebang string of the parsed source code.

        Raises PathActionError if the shebang cannot be found.
        """
        file_path = Path(path)
        if file_path.is_file():
            with file_path.open("rb") as fhandler:
                line = fhandler.readline().lstrip()
                if line[0:2] == b"#!":
                    return line[2:].rstrip().decode(errors="ignore")

        raise PathActionError(f"there is no shebang in the file '{path}'")

    @staticmethod
    def home_to_tilde(path: str) -> str:
        """Convert paths starting with user home directory into '~/path'."""
        target_path = Path(path)
        home_path = Path.home()
        if target_path == home_path:
            return "~"
        if target_path.is_relative_to(home_path):
            return f"~{os.sep}{target_path.relative_to(home_path)}"
        return path
