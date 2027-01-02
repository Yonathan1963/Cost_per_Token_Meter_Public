"""Bounded Compose source events. No construction, expansion or authorization.

Treat the returned values as sensitive. Positions are one-based. A successful
scan alone says nothing about alias validity or effective service identities.
"""

from dataclasses import dataclass, field

MAX_BYTES = 1 << 20
MAX_EVENTS = 50_000
MAX_DEPTH = 64
MAX_ALIASES = 1_000


class SourceError(ValueError):
    """Fixed diagnostic with optional (first, repeated) source locations."""

    def __init__(self, code: str, *positions: tuple[int, int]):
        self.code = code
        self.positions = positions
        super().__init__(code)


@dataclass(frozen=True, slots=True)
class Event:
    kind: str
    line: int
    column: int
    value: str | None = field(repr=False)
    anchor: str | None = field(repr=False)
    style: str | None
    key: bool
    merge: bool


@dataclass
class _Mapping:
    keys: dict[tuple[bool, str], tuple[int, int]] = field(default_factory=dict, repr=False)
    expecting_key: bool = True


def _scan(text, yaml):
    result = []
    stack = []
    documents = aliases = 0
    events = yaml.events
    for index, event in enumerate(yaml.parse(text, Loader=yaml.SafeLoader), 1):
        if index > MAX_EVENTS:
            raise SourceError("EVENT_LIMIT")
        pos = event.start_mark.line + 1, event.start_mark.column + 1
        key = merge = False
        if isinstance(event, events.DocumentStartEvent):
            documents += 1
            if documents > 1:
                raise SourceError("MULTIPLE_DOCUMENTS")
            if event.tags or event.version:
                raise SourceError("DIRECTIVE")
        elif isinstance(event, events.CollectionEndEvent):
            stack.pop()
        elif isinstance(event, events.NodeEvent):
            if getattr(event, "tag", None) is not None:
                raise SourceError("TAG", pos)
            if not stack and not isinstance(event, events.MappingStartEvent):
                raise SourceError("ROOT_MAPPING", pos)
            parent = stack[-1] if stack else None
            if parent is not None:
                key = parent.expecting_key
                parent.expecting_key = not key
                if key:
                    if not isinstance(event, events.ScalarEvent):
                        raise SourceError("COMPLEX_KEY", pos)
                    merge = event.style is None and event.value == "<<"
                    identity = merge, event.value
                    if identity in parent.keys:
                        raise SourceError("DUPLICATE_KEY", parent.keys[identity], pos)
                    parent.keys[identity] = pos
            if isinstance(event, events.CollectionStartEvent):
                if len(stack) >= MAX_DEPTH:
                    raise SourceError("DEPTH_LIMIT", pos)
                stack.append(_Mapping() if isinstance(event, events.MappingStartEvent) else None)
            elif isinstance(event, events.AliasEvent):
                aliases += 1
                if aliases > MAX_ALIASES:
                    raise SourceError("ALIAS_LIMIT", pos)
        result.append(Event(type(event).__name__, *pos, getattr(event, "value", None),
                            getattr(event, "anchor", None), getattr(event, "style", None), key, merge))
    if not documents:
        raise SourceError("ROOT_MAPPING")
    return tuple(result)


def scan_source(raw: bytes) -> tuple[Event, ...]:
    """Scan one mapping document. Never propagate raw parser diagnostics."""
    if type(raw) is not bytes:
        raise SourceError("INPUT_TYPE")
    if len(raw) > MAX_BYTES:
        raise SourceError("BYTE_LIMIT")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        text = None
    if text is None:
        raise SourceError("ENCODING")
    try:
        import yaml
        from yaml import SafeLoader, YAMLError, events, parse

        if not (SafeLoader and YAMLError and events and callable(parse)):
            raise ImportError
    except ModuleNotFoundError as exc:
        code = "YAML_UNAVAILABLE" if exc.name == "yaml" else "YAML_BROKEN"
    except Exception:
        code = "YAML_BROKEN"
    else:
        try:
            return _scan(text, yaml)
        except SourceError:
            raise
        except YAMLError:
            code = "SYNTAX"
        except Exception:
            code = "YAML_BROKEN"
    raise SourceError(code)
