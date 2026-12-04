"""Give a command whose control operator is glued to a following assignment the verdict
of its spaced spelling.

``shlex`` splits on whitespace only, so ``true;T=token`` arrives as the one token
``true;t=token`` and ``T=`` is never bound, while the spaced ``true; T=token`` exposes
the assignment the credential-mint resolver reads. ``deny_gate.is_denied`` therefore
also reads :func:`_spaced` (and, when the quoting or a carried payload cannot place the
separators, :func:`_naively_spaced`) through the whole gate, unless every computed
value is strictly benign; past :data:`_NAIVE_TWIN_MAX_CHARS` it reads none and decides
with :func:`_cap_could_mint`.
"""

from __future__ import annotations

import re

from .shell_normalizer_walk import (
    _SHELL_ASSIGN_RE,
    _fold_line_continuations,
    _iter_shell_chars,
    _matching_close_backtick,
    _matching_close_paren,
)


def _resolver():
    """The package's lazy submodule seam, imported after the package is initialized."""
    from . import _submodule

    return _submodule


#: One literal word of a benign substitution body: no ``$``, backtick, backslash, quote,
#: A value's substitution body is benign only when it is EXACTLY one of these whole
#: commands. Each prints a fixed system value that the command text cannot steer to the
#: mint verb ``token``: ``date``/``pwd``/``whoami``/``hostname``/``uname``/``nproc``/``id -u``
#: report the clock, directory, user, host and CPU count; ``git rev-parse`` prints a commit
#: id or ref. None takes an operand that becomes its output (unlike ``echo``/``date +FMT``/
#: ``basename``), and a verb alone is not enough: the WHOLE command must match. Any wrapper
#: (``command``/``timeout``/``env``/``sudo``/``nice``) or any other value is UNKNOWN, and the
#: caller then reads the twin rather than skipping it.
_BENIGN_VALUE_COMMANDS = frozenset(
    {
        "date",
        "pwd",
        "whoami",
        "hostname",
        "uname",
        "nproc",
        "id -u",
        "git rev-parse HEAD",
        "git rev-parse --show-toplevel",
        "git rev-parse --abbrev-ref HEAD",
    }
)


def _value_is_benign(value: str) -> bool:
    """True only for a value that is EXACTLY one ``$(...)`` or backtick substitution whose
    body, with runs of whitespace collapsed, is a whole command in
    :data:`_BENIGN_VALUE_COMMANDS`.

    Strict on purpose: anything else is UNKNOWN to the caller, which then reads the twin."""
    if value.startswith("$(") and value.endswith(")"):
        body = value[2:-1]
    elif len(value) > 1 and value.startswith("`") and value.endswith("`"):
        body = value[1:-1]
    else:
        return False
    return " ".join(body.split()) in _BENIGN_VALUE_COMMANDS


def _dequoted_value_end(text: str, first: int) -> "int | None":
    """Where the value at the start of *text* ends: the first whitespace outside a
    substitution, each ``$(``/``<(``/``>(`` and backtick skipped whole with the shared
    grammar-aware matchers. None when a substitution's close is not proven in *text*.

    Whitespace in the first *first* characters (the assignment token's own value) was
    quoted -- ``shlex`` split the unquoted kind away -- so it is data, never the end."""
    pos, n = 0, len(text)
    while pos < n:
        if text.startswith(("$(", "<(", ">("), pos):
            close, proven = _matching_close_paren(text, pos + 2, (0, False))
        elif text[pos] == "`":
            close, proven = _matching_close_backtick(text, pos + 1)
        elif text[pos].isspace() and pos >= first:
            return pos
        else:
            pos += 1
            continue
        if not proven:
            return None
        pos = close
    return n


def _spaced(text: str) -> str:
    """*text* with each ACTIVE ``;``, ``&`` or ``|`` followed by a space: the spaced twin
    of a glued line (``a;T=x`` -> ``a; T=x``)."""
    out: "list[str]" = []
    for step in _iter_shell_chars(text):
        out.append(step.text)
        if step.active and step.char in ";&|":
            out.append(" ")
    return "".join(out).replace(";  ", "; ").replace("&  ", "& ").replace("|  ", "| ")


#: Longest command whose spaced twins are read again by the whole gate. The second read
#: runs the whole gate, and the worst shape (a glued computed-assignment chain with a
#: trailing here-document) measured 4.9 s CPU at this length; a longer one is judged by
#: the quick ``_cap_could_mint`` check instead so the synchronous gate stays under the
#: 25 s loop-stall watchdog.
_NAIVE_TWIN_MAX_CHARS = 1000


def _quote_walk_closes(text: str) -> bool:
    """True when the quote-aware walk over *text* ends outside every quote."""
    state = 0
    for step in _iter_shell_chars(text):
        state = step.state
    return state == 0


_REDIRECT_OUT_RE = re.compile(r"1?(>>?)(.*)", re.S)


def _literal_tmp_file(path: str) -> bool:
    """A literal file path under ``/tmp/``: no ``..`` segment, no expansion, glob, quote
    or backslash, and not ``/tmp`` itself or a directory."""
    if not path.startswith("/tmp/") or path.endswith("/") or len(path) <= len("/tmp/"):
        return False
    if any(ch in path for ch in "$`*?[]{}~\\'\""):
        return False
    return ".." not in path.split("/")


def _heredoc_stays_data(cmd: "object", text: str) -> bool:
    """Whether the here-document bodies of *cmd* provably stay data: its owner is ``cat``,
    ``tee``, ``gh ... --body-file -`` or ``git commit -F -``, and any file it writes is
    a path not under ``.git``, ``~`` or ``/`` that the rest of *text* never names."""
    argv = [w.raw for w in cmd.argv]  # type: ignore[attr-defined]
    pairs = list(zip(argv, argv[1:]))
    if not (
        argv[:1] in (["cat"], ["tee"])
        or (argv[:1] == ["gh"] and ("--body-file", "-") in pairs)
        or (argv[:2] == ["git", "commit"] and ("-F", "-") in pairs)
    ):
        return False
    paths = argv[1:] if argv[:1] == ["tee"] else []
    for op, target in cmd.redirects:  # type: ignore[attr-defined]
        match = None if op.raw.startswith("<") else _REDIRECT_OUT_RE.fullmatch(op.raw)
        if match is not None:
            paths.append(match.group(2) or (target.raw if target is not None else ""))
    ends = [d.end for d in cmd.heredocs]  # type: ignore[attr-defined]
    later = text[max([cmd.steps[-1].end, *ends]) :]  # type: ignore[attr-defined]
    for path in paths:
        if not path or (path.startswith((".git", "~", "/", "$")) and not _literal_tmp_file(path)):
            return False
        for name in {path, path.rsplit("/", 1)[-1]}:
            if re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w.-])", later):
                return False
    return True


def _cap_could_mint(text: str) -> bool:
    """Whether a command past the twin-read cap must be refused: true when spacing its
    separators could let it mint. That is when the text outside its here-document
    bodies and comments leaves a quote open, the de-quoted text names the product (a
    body that may run is read too), or a command, a substitution's included, puts an
    expansion in its command word or runs its arguments (a nested shell,
    ``eval``/``source``/``.``, or a program runner). A computed value alone does not:
    to mint it needs one of those."""
    from .argv_floor_self import (
        _SELF_FLOOR_NAME_HINT_RE,
        _SELF_FLOOR_QUOTE_JUNK_RE,
        _shell_join_continuations,
    )
    from .argv_rules import _WRAPPERS
    from .readonly_bash import _PROGRAM_RUNNERS
    from .shell_commands import read_commands
    from .shell_normalizer_programs import _NESTED_SHELL_PROGRAMS, _NESTED_SHELL_VERBS

    reader = _resolver()("shell_normalizer")
    outside = reader._heredoc_body_quotes_literal(text)
    if not _quote_walk_closes(outside):
        return True

    def names_product(view: str) -> bool:
        joined = _shell_join_continuations(view.lower())
        return (
            _SELF_FLOOR_NAME_HINT_RE.search(_SELF_FLOOR_QUOTE_JUNK_RE.sub("", joined)) is not None
        )

    # Cheapest first: (b) is one regex, (c) one read.
    if names_product(outside):
        return True
    commands = read_commands(text, heredocs=True)
    from .argv_floor_self import _SELF_FLOOR_MACHINERY_RE

    for cmd in commands:
        words = [w.raw for w in cmd.argv]
        head_idx = 0
        while head_idx < len(words) and _SHELL_ASSIGN_RE.match(words[head_idx]):
            head_idx += 1
        if head_idx < len(words) and _SELF_FLOOR_MACHINERY_RE.search(words[head_idx].lower()):
            # A glob, brace or expansion in the command word can spell the product name the
            # literal name check (b) misses (``kir?crew``, ``{kiro,}crew``); refuse past the
            # cap, where no twin is read. An argument glob (``ls *.py``) is untouched.
            return True
    for cmd in commands:
        if cmd.heredocs and not _heredoc_stays_data(cmd, text):
            if any(names_product(text[d.start : d.end]) for d in cmd.heredocs):
                return True
    runners = _NESTED_SHELL_PROGRAMS | _NESTED_SHELL_VERBS | _PROGRAM_RUNNERS | set(_WRAPPERS)
    for cmd in commands:
        words = [w.raw for w in cmd.argv]
        while words and _SHELL_ASSIGN_RE.match(words[0]):
            words = words[1:]
        if not words:
            continue
        head = words[0]
        if "$" in head or "`" in head:
            return True
        if head.replace("\\", "/").rsplit("/", 1)[-1].lower() in runners and any(
            "$" in word or "`" in word for word in words[1:]
        ):
            return True
        if _reads_script_from_stdin(words, own_body=bool(cmd.heredocs)):
            return True
        # A runner whose operands are all literal runs a named program or file: a name it
        # could mint with is read by the name check, on the line or in the body that
        # wrote the file.
    return False


def _reads_script_from_stdin(words: "list[str]", *, own_body: bool = False) -> bool:
    """Whether the command *words* run a shell or Python that reads its script from stdin:
    past the wrappers ``argv_rules._program_args`` steps over, no script operand is left,
    the operand is ``-``, or a shell is given ``-s``. A Python script that is the
    command's own here-document (*own_body*) is read by the name check instead."""
    from .argv_rules import _program_args
    from .shell_normalizer_programs import _NESTED_SHELL_PROGRAMS, _PYTHON_PROGRAM_RE

    found = _program_args(words)
    if found is None:
        return False
    program, args = found
    shell = program in _NESTED_SHELL_PROGRAMS
    if not shell and (own_body or not _PYTHON_PROGRAM_RE.match(program)):
        return False
    options = [a for a in args if a.startswith("-") and a != "-"]
    operands = [a for a in args if not a.startswith("-") or a == "-"]
    if shell and any(o == "-s" or (o[1:2] != "-" and "s" in o[1:]) for o in options):
        return True
    return not operands or operands[0] == "-"


def _payload_is_glued(text: str) -> bool:
    """Whether a literal shell payload carried in *text* (``sh -c``, ``bash -lc``,
    ``eval``, nested ones included) has a separator glued before an assignment. The spaced
    twin spaces only active separators, so such a payload needs the naive twin."""
    reader = _resolver()("shell_normalizer")
    pending, seen = [text], set()
    while pending:
        current = pending.pop()
        for payload in reader._nested_shell_payloads(reader._shell_tokens(current)):
            if payload in seen:
                continue
            seen.add(payload)
            if _has_glued_assignment(payload):
                return True
            pending.append(payload)
    return False


def _naively_spaced(text: str) -> str:
    """*text* with a space after every ``;``, ``&`` or ``|`` glued to the next character,
    quoted or not: the spaced twin read when the quote walk cannot place the separators."""
    return re.sub(r"([;&|])(?=[^\s;&|])", r"\1 ", text)


_RAW_ASSIGN_HEAD_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=")


# Cheap, quote-blind prefilter: a run of ``;``/``&``/``|`` IMMEDIATELY followed by a
# ``NAME=`` or ``NAME+=`` prefix. When it does not match there is no glued-assignment
# shape and the parse below is skipped, so an ordinary command pays only one regex
# search. It may match a QUOTED, commented or nested separator (it cannot see those);
# the parse then runs and the scope checks leave such a separator alone, so a false
# positive costs a parse, never a wrong pad.
#
# The ``(?<![;&|])`` anchor binds the run to its FIRST separator: without it the greedy
# ``[;&|]+`` restarts at every offset of a long separator run and backtracks through the
# rest at each, which is quadratic (a 20 KB ``;`` run cost ~1.5 s inside the synchronous
# deny gate, and the per-frame pass multiplied it per nesting level). The anchor matches
# the SAME strings -- a run is still a run, only read once from its start -- asserted
# byte-for-byte against the pre-anchor pattern in ``test_security_shell_grammar.py``.
_GLUED_ASSIGN_PREFILTER = re.compile(r"(?<![;&|])[;&|]+[A-Za-z_][A-Za-z0-9_]*\+?=")


def _glued_values_all_benign(command: str) -> bool:
    """True when *command* has at least one assignment glued to a separator (no space) and
    every such assignment's value is strictly benign (:func:`_value_is_benign`).

    Only these assignments are judged, because only they are the ones the twin read newly
    exposes: an assignment after a SPACED separator is already main's own spelling, and
    main's as-written reading (the first pass) covers it. So a benign glued value lets the
    twin read be skipped without re-judging the spaced parts."""
    folded = _fold_line_continuations(command)
    seen = False
    for match in _GLUED_ASSIGN_PREFILTER.finditer(folded):
        seen = True
        rest = folded[match.end() :]
        end = _dequoted_value_end(rest, 0)
        if end is None:
            return False  # the value's end is unproven: read the twin
        bounded = rest[:end].rstrip(";&|")
        if not _value_is_benign(bounded):
            return False
    return seen


# The separators bash runs in the SAME shell, so a later ``$VAR`` sees the assignment:
# a ``;``-run, ``&&``, ``||`` and a bare ``&`` (background, but the next command runs in
# this shell). A pipe (``|`` / ``|&``) puts the assignment in a SUBSHELL whose binding the
# parent never sees, so it is excluded. (With ``shopt -s lastpipe`` set and job control
# off bash runs the last pipe stage in this shell -- a measured residual, left as on main.)
_SAME_SHELL_SEPARATORS = frozenset({"&&", "||", "&"})


def _is_same_shell_separator(sep: str) -> bool:
    return set(sep) == {";"} or sep in _SAME_SHELL_SEPARATORS


def _has_glued_assignment(command: str) -> bool:
    """True if *command* carries a glued separator-then-assignment shape (quote-blind), so
    a command with no such shape costs only the as-written reading."""
    return bool(_GLUED_ASSIGN_PREFILTER.search(command))


def _wants_glue_frame(text: str) -> bool:
    """True if *text* should also be judged as its spaced twin. Reads the folded view
    (:func:`_fold_line_continuations`), so a glued separator a shell exposes only after it
    removes a ``\\`` + newline (``true;`` + continuation + ``T=token``) is seen too."""
    return _has_glued_assignment(_fold_line_continuations(text))
