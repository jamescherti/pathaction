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
"""Test the class Util()."""

import importlib.util
import io
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput

from pathaction.exceptions import PathActionError
from pathaction.util import Util

HAS_COLORAMA: bool = importlib.util.find_spec("colorama") is not None

ASK_QUESTION_SNIPPET = (
    "from pathaction.util import Util; "
    "print(repr(Util.ask_question(question='q? ', answers=['y', 'n'])))"
)


def test_util_which(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test Util.which()."""
    executable = sys.executable
    exec_name = Path(executable).name
    exec_dir = str(Path(executable).parent)

    with pytest.raises(PathActionError):
        Util.which("does_not_exist_ever_123")

    assert Util.which(executable) == executable
    assert Util.which(exec_name, env_path=exec_dir) == executable

    monkeypatch.delenv("PATH", raising=False)
    with pytest.raises(PathActionError):
        Util.which("does_not_exist_ever_123")

    assert Util.which(f".{os.sep}{exec_name}", cwd=exec_dir, env_path="") == executable

    with pytest.raises(PathActionError):
        Path(Util.which(f".{os.sep}{exec_name}", cwd="/", env_path=""))

    with pytest.raises(PathActionError):
        Path(Util.which(exec_name, cwd="/", env_path="/"))

    with pytest.raises(PathActionError):
        Util.which(exec_name, cwd="/", env_path="")

    monkeypatch.chdir(exec_dir)
    assert Util.which(f".{os.sep}{exec_name}", env_path="") == executable


def test_util_color(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test Util.color()."""
    monkeypatch.setattr(Util, "IS_A_TTY", True)
    expected_color_string: str = "\x1b[32mTest\x1b[0m" if HAS_COLORAMA else "Test"
    assert Util.color(color=Util.COLOR_SUCCESS, string="Test") == expected_color_string

    monkeypatch.setattr(Util, "IS_A_TTY", False)
    assert Util.color(color=Util.COLOR_SUCCESS, string="Test") == "Test"


def test_util_pcolor(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test Util.pcolor()."""
    monkeypatch.setattr(Util, "IS_A_TTY", False)
    with Path(os.devnull).open("w", encoding="utf-8") as devnull:
        assert (
            Util.pcolor(
                color=Util.COLOR_SUCCESS, string="Test", prefix="PREFIX ", file=devnull
            )
            == "PREFIX Test"
        )


def test_util_file_ends_with(tmp_path: Path) -> None:
    """Test Util.file_ends_with()."""
    yaml_file = tmp_path / "prefix.yaml"
    yaml_file.write_text("test", encoding="utf-8")
    assert Util.file_ends_with(str(tmp_path / "prefix"), [".yaml", ".yml"]) == [
        str(yaml_file)
    ]


def test_util_read_shebang(tmp_path: Path) -> None:
    """Test Util.read_shebang()."""
    sh_file = tmp_path / "test.sh"

    # There is NO shebang
    sh_file.write_text("echo 'Hello'", encoding="utf-8")
    with pytest.raises(PathActionError):
        Util.read_shebang(str(sh_file))

    # There is a shebang
    sh_file.write_text("#!/usr/bin/env /bin/test\necho 'Hello'", encoding="utf-8")
    assert Util.read_shebang(str(sh_file)) == "/usr/bin/env /bin/test"


def test_util_ask_question() -> None:
    """Test Util.ask_question()."""
    with (
        create_pipe_input() as pipe_input,
        create_app_session(input=pipe_input, output=DummyOutput()),
    ):
        pipe_input.send_text("y\n")
        assert (
            Util.ask_question(
                question="Question? ", answers=["y", "n"], timeout=1, empty_stdin=False
            )
            == "y"
        )

    with (
        create_pipe_input() as pipe_input,
        create_app_session(input=pipe_input, output=DummyOutput()),
    ):
        pipe_input.send_text("n\n")
        assert (
            Util.ask_question(
                question="Question? ", answers=["a", "n"], empty_stdin=True
            )
            == "n"
        )


def test_util_home_to_tilde() -> None:
    """Test Util.home_to_tilde()."""
    assert Util.home_to_tilde(str(Path("~/test").expanduser())) == f"~{os.sep}test"


def test_util_which_invalid_cwd(tmp_path: Path) -> None:
    """Test Util.which() when cwd does not exist or is not a directory."""
    with pytest.raises(PathActionError):
        Util.which("sh", cwd=str(tmp_path / "non_existent_dir"))

    file_path = tmp_path / "some_file"
    file_path.write_text("", encoding="utf-8")
    with pytest.raises(PathActionError):
        Util.which("sh", cwd=str(file_path))


def test_util_read_shebang_missing_file(tmp_path: Path) -> None:
    """Test Util.read_shebang() when the file does not exist."""
    with pytest.raises(PathActionError):
        Util.read_shebang(str(tmp_path / "does_not_exist.sh"))


def test_util_ask_question_invalid_entry_hook() -> None:
    """Test Util.ask_question() invoking hook_invalid_entry on invalid input."""
    hook_calls: list[str] = []
    with (
        create_pipe_input() as pipe_input,
        create_app_session(input=pipe_input, output=DummyOutput()),
    ):
        pipe_input.send_text("invalid\ny\n")
        answer = Util.ask_question(
            question="Question? ",
            answers=["y", "n"],
            hook_invalid_entry=hook_calls.append,
            empty_stdin=False,
        )
    assert answer == "y"
    assert len(hook_calls) == 1


def test_util_home_to_tilde_edge_cases() -> None:
    """Test Util.home_to_tilde() with exact home path and non-home path."""
    assert Util.home_to_tilde(str(Path("~").expanduser())) == "~"
    assert Util.home_to_tilde("/opt/other_path") == "/opt/other_path"


def test_util_ask_question_non_tty_eof_raises() -> None:
    """Test ask_question() raising PathActionError on EOF with no tty."""
    with (
        create_pipe_input() as pipe_input,
        create_app_session(input=pipe_input, output=DummyOutput()),
    ):
        # CTRL-D on an empty buffer makes prompt_toolkit raise EOFError.
        pipe_input.send_text("\x04")
        with pytest.raises(PathActionError):
            Util.ask_question(
                question="Question? ", answers=["y", "n"], empty_stdin=False
            )


def test_util_ask_question_empty_pipe_stdin_exits() -> None:
    """Test that an empty piped stdin aborts instead of hanging forever."""
    result = subprocess.run(
        [sys.executable, "-c", ASK_QUESTION_SNIPPET],
        check=False,
        input="",
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode != 0
    assert "PathActionError" in result.stderr


def test_util_ask_question_piped_answer_is_read() -> None:
    """Test that a piped answer is not drained by the stdin emptying."""
    result = subprocess.run(
        [sys.executable, "-c", ASK_QUESTION_SNIPPET],
        check=False,
        input="y\n",
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0
    assert "'y'" in result.stdout


def test_util_ask_question_windows_pipe_fallback_answer() -> None:
    """Test that ask_question reads a pipe when the input is console-only."""

    def _console_only(_session_input: object) -> bool:
        """Pretend the prompt input is the Windows console reader."""
        return True

    with (
        patch("sys.stdin", io.StringIO("y\n")),
        patch.object(Util, "_reads_console_only", _console_only),
    ):
        answer = Util.ask_question(question="q? ", answers=["y", "n"])
    assert answer == "y"


def test_util_ask_question_windows_pipe_fallback_empty_raises() -> None:
    """Test that an empty console-only pipe aborts instead of hanging."""

    def _console_only(_session_input: object) -> bool:
        """Pretend the prompt input is the Windows console reader."""
        return True

    with (
        patch("sys.stdin", io.StringIO("")),
        patch.object(Util, "_reads_console_only", _console_only),
        pytest.raises(PathActionError),
    ):
        Util.ask_question(question="q? ", answers=["y", "n"])


def test_util_ask_question_pipe_fallback_invalid_then_valid() -> None:
    """Test that the pipe fallback retries and calls the hook on a bad answer."""
    invalid: list[str] = []
    with patch("sys.stdin", io.StringIO("maybe\ny\n")):
        answer = Util._ask_question_from_pipe(  # noqa: SLF001
            question="q? ",
            answers=["y", "n"],
            timeout=0,
            hook_invalid_entry=invalid.append,
        )
    assert answer == "y"
    assert invalid == [""]
