"""The ``hook.create`` change card: an agent proposes a PreToolUse hook, the person creates it.

Raised only by ``propose_hook`` (``dashboard.handlers.request_hook``), never by
``propose_change``: the gateway, not the agent, fills which bot and which folder the
card offers as the hook's scope. The card shows the hook's matcher, one plain sentence
the agent wrote about what the hook does (``does``, for a person who will not read the
command), and the whole command; the person ticks where it runs (the bot, the folder, both, or every
chat when neither is ticked) and presses Create. Each tick re-previews the card, so
the plan the press runs is the scope the boxes show.

The apply is the Hooks tab's own create route, ``POST /api/hooks``, with
which stores the hook in ``hooks.json`` like any other; on this card's admitted apply
step (``request_hook.REQ_CARD_HOOK_CREATE``) it also refuses a folder that now resolves
elsewhere than the card showed. The command is stored byte for byte
as shown: a text the create route would change on save (Unicode normalization,
trimmed ends, stripped hidden characters) is refused when the card is raised, as is
any control or invisible format character.

The card offers no Undo (``offers_no_undo``): the Hooks tab edits, switches off and
deletes the hook it made.

This module is pure: it validates parameters and builds the preview from the
snapshot the dashboard reader takes (``change_cards_readers``).
"""

from __future__ import annotations

import unicodedata
from typing import Any

KIND_HOOK_CREATE = "hook.create"

#: The only event the card offers: the one whose exit code can stop a call.
EVENT = "PreToolUse"

#: The person's ticks (``KindDef.editable``). Offered values only, or empty.
PARAM_SCOPE_BOT = "scope_bot"
PARAM_SCOPE_FOLDER = "scope_folder"
EDITABLE = (PARAM_SCOPE_BOT, PARAM_SCOPE_FOLDER)
#: What the gateway offered, from the asking chat. Not editable.
PARAM_OFFER_BOT = "offer_bot"
PARAM_OFFER_FOLDER = "offer_folder"

#: The change row that carries the offered scope to the card's tick boxes; the
#: frontend draws it as the boxes, never as a change line.
SCOPE_OFFER_FIELD = "hook_scope_offer"
#: The change row whose value is the command, drawn as a code block.
COMMAND_FIELD = "hook_command"
#: The change row whose value is the matcher; empty reads as every tool call.
MATCHER_FIELD = "hook_matcher"
#: The change row whose value is the agent's one plain sentence of what the hook does.
DOES_FIELD = "hook_does"

_NAME_MAX = 200
_MATCHER_MAX = 500
_COMMAND_MAX = 2000
_DOES_MAX = 200
#: Words that say nothing about THIS hook: a ``does`` line made only of them (and
#: the hook's own name) is generic ("Runs a check before each tool call").
_GENERIC_WORDS = frozenset(
    "a an the this that it its hook hooks command commands script check checks checking "
    "run runs running tool tools call calls before each every any on of for to and or "
    "guard guards stop stops block blocks something things action actions".split()
)
_TAB_AND_NEWLINE = frozenset("\t\n")


def params_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "name": {"type": "string", "maxLength": _NAME_MAX},
            "matcher": {"type": "string", "maxLength": _MATCHER_MAX},
            "command": {"type": "string", "maxLength": _COMMAND_MAX},
            "does": {"type": "string", "maxLength": _DOES_MAX},
            PARAM_SCOPE_BOT: {"type": "string"},
            PARAM_SCOPE_FOLDER: {"type": "string"},
            PARAM_OFFER_BOT: {"type": "string"},
            PARAM_OFFER_FOLDER: {"type": "string"},
        },
        "required": ["name", "does", "command"],
        "additionalProperties": False,
    }


def _unspaced_letters(text: str) -> int:
    """How many letters of *text* belong to a script written without spaces between
    words (Han, kana, Thai and the like), where a word count says nothing about length."""
    return sum(
        1
        for ch in text
        if ch.isalpha()
        and unicodedata.name(ch, "").startswith(
            ("CJK", "HIRAGANA", "KATAKANA", "THAI", "LAO", "KHMER", "MYANMAR")
        )
    )


def _words(text: str) -> list[str]:
    return "".join(ch if ch.isalnum() else " " for ch in text.casefold()).split()


def _does_line(p: dict[str, Any]) -> str:
    """The card's Does row: one plain sentence of what the hook stops or does."""
    from kiro_crew.change_card_catalog_kinds import _fail

    does = _text(p, "does", max_len=_DOES_MAX, required=True).strip()
    if "\n" in does or "\t" in does:
        raise _fail("invalid_param", "'does' is one sentence on one line")
    body = does.rstrip(".!?")
    if any(mark in body for mark in (". ", "! ", "? ")):
        raise _fail("invalid_param", "'does' is one sentence")
    words = _words(does)
    name_words = set(_words(str(p.get("name", ""))))
    if not words or set(words) <= _GENERIC_WORDS | name_words:
        raise _fail(
            "invalid_param",
            "'does' must say in plain words what this hook stops or does, for a person "
            "who will not read the command, not repeat its name or say it runs a check; "
            "e.g. 'Stops git checkout, reset and pull in /home/alex/app'",
        )
    return does


#: First-person words in the languages the dashboard ships. A ``reason`` written in
#: words with spaces carries one, so the card's Why row reads as the agent's own
#: account ("I ran git fetch in the live checkout twice today.").
_FIRST_PERSON = frozenset(
    "i i'm i've i'd me my mine we we're we've us our "
    "ich mich mir mein meine wir uns unser je j' me moi mon ma mes nous notre "
    "yo me mi mis nosotros nuestro eu me meu minha nós nosso io mi mio mia noi nostro "
    "я меня мне мой мы нас наш मैं मेरा मेरी मुझे हम हमारा আমি আমার আমাকে আমরা".split()
)
_SENTENCE_END = (".", "!", "?", "।", "。", "！", "？")
_REASON_MAX = 500


def reason_line(reason: Any) -> str:
    """The card's Why row: the agent's own reason, one full first-person sentence.

    A fragment ("Ran git fetch twice.") leaves the person unable to tell who made the
    mistake, so it goes back to the agent. Raises ``CardCatalogError``.
    """
    from kiro_crew.change_card_catalog_kinds import _fail

    text = reason.strip() if isinstance(reason, str) else ""
    example = "e.g. 'I ran git fetch in the live checkout twice today.'"
    if not text:
        raise _fail("invalid_param", f"'reason' is required: say what you did wrong, {example}")
    if len(text) > _REASON_MAX or "\n" in text:
        raise _fail("invalid_param", f"'reason' is one sentence on one line, {example}")
    body = text.rstrip("".join(_SENTENCE_END))
    if any(mark in body for mark in (". ", "! ", "? ")):
        raise _fail("invalid_param", f"'reason' is one sentence, {example}")
    words = text.casefold().replace("’", "'").split()
    spaced = _unspaced_letters(text) < 4
    if not text.endswith(_SENTENCE_END) or (
        spaced
        and not any(w.strip('.,!?;:"()') in _FIRST_PERSON or w.startswith("j'") for w in words)
    ):
        raise _fail(
            "invalid_param",
            "'reason' is your own account of the mistake, one full sentence in the first "
            f"person that ends with a full stop, {example}",
        )
    return text


def _hidden_character(text: str) -> str | None:
    """The first character the card could not show as itself, or ``None``.

    Control characters other than tab and newline, and invisible format
    characters (zero-width, bidirectional controls), read one way on the card and
    run another way in the shell.
    """
    for ch in text:
        if ch in _TAB_AND_NEWLINE:
            continue
        if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            return f"U+{ord(ch):04X}"
    return None


def _text(p: dict[str, Any], key: str, *, max_len: int, required: bool) -> str:
    from kiro_crew.change_card_catalog_kinds import _fail

    value = p.get(key, "")
    if not isinstance(value, str):
        raise _fail("invalid_param", f"'{key}' must be text")
    if required and not value.strip():
        raise _fail("invalid_param", f"'{key}' is required")
    if len(value) > max_len:
        raise _fail("invalid_param", f"'{key}' is longer than {max_len} characters")
    hidden = _hidden_character(value)
    if hidden:
        raise _fail(
            "invalid_param",
            f"'{key}' holds {hidden}, which the card cannot show as itself; remove it",
        )
    return value


def _stored_as_shown(body: dict[str, Any]) -> None:
    """Refuse a body the create route would store differently from the card's text."""
    from kiro_crew.change_card_catalog_kinds import _fail
    from kiro_crew.validation import HOOK_CREATE_SCHEMA, ValidationError, validate_tool_args

    try:
        stored = validate_tool_args(dict(body), HOOK_CREATE_SCHEMA)
    except ValidationError as exc:
        raise _fail("invalid_param", str(exc)) from None
    for key in ("name", "matcher", "command", "scope_bot", "scope_folder"):
        if stored.get(key, "") != body.get(key, ""):
            raise _fail(
                "invalid_param",
                f"'{key}' would be saved differently from how the card shows it "
                "(for example a space at the end, or a character written two ways); "
                "write it plainly",
            )


def create_body(p: dict[str, Any]) -> dict[str, Any]:
    """The Hooks tab's create body this card's apply sends."""
    return {
        "name": p["name"],
        "event": EVENT,
        "matcher": p["matcher"],
        "matcher_mode": "glob",
        "command": p["command"],
        "timeout": 30,
        "enabled": True,
        "scope_bot": p[PARAM_SCOPE_BOT],
        "scope_folder": p[PARAM_SCOPE_FOLDER],
    }


def clean_params(p: dict[str, Any]) -> dict[str, Any]:
    """Normalize the card's parameters. Raises ``CardCatalogError``."""
    from kiro_crew.change_card_catalog_kinds import _fail, _only
    from kiro_crew.hook_scope import validate_scope

    _only(p, set(params_schema()["properties"]))
    matcher = p.get("matcher", "")
    if isinstance(matcher, str) and any(ch.isspace() for ch in matcher):
        # A tool matcher names tools, which hold no spaces; one with a space could
        # read as the card's own "every tool call" label.
        raise _fail("invalid_param", "'matcher' names tools, so it holds no spaces")
    command = p.get("command", "")
    if isinstance(command, str) and any(line != line.rstrip(" \t") for line in command.split("\n")):
        # A space or tab at a line's end is invisible on the card.
        raise _fail("invalid_param", "'command' has a space or tab at the end of a line")
    name = p.get("name", "")
    if isinstance(name, str) and len(name.split()) < 3 and _unspaced_letters(name) < 4:
        # The card's title is the name: it is the plain-words line that says what the
        # hook does, so a bare label ("guard", "my hook") leaves the person reading code.
        raise _fail(
            "invalid_param",
            "'name' must say what the hook does in a few plain words, "
            "e.g. 'No git writes in the live checkout'",
        )
    out = {
        "name": _text(p, "name", max_len=_NAME_MAX, required=True),
        "matcher": _text(p, "matcher", max_len=_MATCHER_MAX, required=False),
        "command": _text(p, "command", max_len=_COMMAND_MAX, required=True),
        "does": _does_line(p),
    }
    for key in (PARAM_OFFER_BOT, PARAM_OFFER_FOLDER, PARAM_SCOPE_BOT, PARAM_SCOPE_FOLDER):
        value = p.get(key, "")
        if not isinstance(value, str):
            raise _fail("invalid_param", f"'{key}' must be text")
        out[key] = value
    try:
        validate_scope(out[PARAM_OFFER_BOT], out[PARAM_OFFER_FOLDER])
    except ValueError as exc:
        raise _fail("invalid_param", str(exc)) from None
    import os

    folder = out[PARAM_OFFER_FOLDER]
    if folder and os.path.normpath(os.path.expanduser(folder)) != folder:
        # The gateway offers the folder already resolved (``_offered_scope``, off the
        # event loop). This check reads no file system: a link inside the path is
        # caught at the press, where the create route resolves it again.
        raise _fail("invalid_param", "the offered folder is not a resolved path")
    # A tick is either the offered value or nothing: the person narrows or widens
    # the scope the gateway offered, and never names another bot or folder.
    if out[PARAM_SCOPE_BOT] not in ("", out[PARAM_OFFER_BOT]):
        raise _fail("invalid_param", "the bot tick can only name the bot the card offers")
    if out[PARAM_SCOPE_FOLDER] not in ("", out[PARAM_OFFER_FOLDER]):
        raise _fail("invalid_param", "the folder tick can only name the folder the card offers")
    _stored_as_shown(create_body(out))
    return out


def scope_words(p: dict[str, Any], bot_name: str) -> str:
    """Where the hook runs, in the words the card's title and its outcome line use."""
    parts = []
    if p.get(PARAM_SCOPE_BOT):
        parts.append(f"{bot_name} and its tasks")
    if p.get(PARAM_SCOPE_FOLDER):
        parts.append(f"chats working in {p[PARAM_SCOPE_FOLDER]}")
    return " and ".join(parts) if parts else "all chats"


def build_preview(p: dict[str, Any], snapshot: dict[str, Any], out: dict[str, Any]) -> None:
    """Fill *out* (title, changes, risk, apply) for one ``hook.create`` card.

    *snapshot* is ``change_cards_readers``' read: ``bot_name``, the offered bot's
    label (``None`` when that bot does not exist).
    """
    from kiro_crew.change_card_catalog_kinds import RISK_CODE_EXEC, _fail
    from kiro_crew.change_card_catalog_plans import step

    bot_name = snapshot.get("bot_name")
    if p[PARAM_OFFER_BOT] and not bot_name:
        raise _fail("bot_deleted", "the bot on the card was deleted")
    label = str(bot_name or "")
    out["title"] = f"Add hook “{p['name']}” · runs in {scope_words(p, label)}"
    out["changes"] = [
        {"field": MATCHER_FIELD, "label": "Runs before", "after": p["matcher"]},
        {"field": DOES_FIELD, "label": "Does", "after": p["does"]},
        {"field": COMMAND_FIELD, "label": "Command", "after": p["command"]},
        {
            "field": SCOPE_OFFER_FIELD,
            "label": "Runs in",
            "bot": p[PARAM_OFFER_BOT],
            "bot_name": label,
            "folder": p[PARAM_OFFER_FOLDER],
            "after": {"bot": p[PARAM_SCOPE_BOT], "folder": p[PARAM_SCOPE_FOLDER]},
        },
    ]
    out["risk"] = RISK_CODE_EXEC
    out["apply"] = [step("POST", "/api/hooks", create_body(p))]
