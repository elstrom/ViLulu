"""Parser tag ekspresi dan push parameter di teks LLM.

Format tag:
  [EXP:nama]              ganti ekspresi mulai dari klausa berikutnya
  [PARAM:Nama=nilai,...]  push input VTS (hanya jika diizinkan di config)

Tag selalu dibuang dari teks sebelum TTS dan subtitle.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union

EXPRESSION_NAMES = ("happy", "excited", "surprised", "thinking", "explaining", "sad", "cute", "agree", "disagree", "narsis", "neutral")

PARAM_RANGES = {
    "FaceAngleX": (-30.0, 30.0),
    "FaceAngleY": (-30.0, 30.0),
    "FaceAngleZ": (-30.0, 30.0),
    "EyeOpenLeft": (0.0, 1.0),
    "EyeOpenRight": (0.0, 1.0),
    "EyeRightX": (-1.0, 1.0),
    "EyeRightY": (-1.0, 1.0),
    "MouthOpen": (0.0, 1.0),
    "MouthSmile": (0.0, 1.0),
    "Brows": (0.0, 1.0),
    "ViLuluBodyX": (-10.0, 10.0),
    "ViLuluBodyY": (-10.0, 10.0),
    "ViLuluBodyZ": (-10.0, 10.0),
    "ViLuluEyeSmile": (0.0, 1.0),
    "ViLuluCheek": (0.0, 1.0),
}

MAX_TAG_LEN = 200


@dataclass(frozen=True)
class ExprCue:
    name: str


@dataclass(frozen=True)
class ParamCue:
    values: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SessionChatCue:
    query: str


StreamItem = Union[str, ExprCue, ParamCue, SessionChatCue]


def parse_tag(kind: str, body: str, allow_param: bool) -> StreamItem | None:
    kind = kind.upper()
    if kind == "SESSION_CHAT":
        return SessionChatCue(body.strip() or "tail 10")
    if kind == "EXP":
        name = body.strip().lower()
        return ExprCue(name) if name in EXPRESSION_NAMES else None
    if kind == "PARAM" and allow_param:
        values: dict[str, float] = {}
        for part in body.split(","):
            if "=" not in part:
                continue
            key, raw = part.split("=", 1)
            key = key.strip()
            if key not in PARAM_RANGES:
                continue
            try:
                value = float(raw.strip())
            except ValueError:
                continue
            lo, hi = PARAM_RANGES[key]
            values[key] = max(lo, min(hi, value))
        return ParamCue(values) if values else None
    return None


class ExpressionTagStream:
    """Memisahkan teks dan tag dari stream token. Tag yang belum lengkap ditahan dulu."""

    def __init__(self, allow_param: bool = False) -> None:
        self._allow_param = allow_param
        self._buf = ""

    def feed(self, delta: str) -> list[StreamItem]:
        self._buf += delta
        return self._drain(final=False)

    def flush(self) -> list[StreamItem]:
        return self._drain(final=True)

    def _drain(self, final: bool) -> list[StreamItem]:
        out: list[StreamItem] = []
        while self._buf:
            start = self._buf.find("[")
            if start == -1:
                out.append(self._buf)
                self._buf = ""
                break
            if start > 0:
                out.append(self._buf[:start])
                self._buf = self._buf[start:]
                continue
            end = self._buf.find("]")
            if end == -1 or end > MAX_TAG_LEN:
                if final or len(self._buf) > MAX_TAG_LEN:
                    out.append(self._buf)
                    self._buf = ""
                break
            token = self._buf[: end + 1]
            self._buf = self._buf[end + 1 :]
            head, sep, body = token[1:-1].partition(":")
            if sep and head.strip().upper() in ("EXP", "PARAM", "SESSION_CHAT"):
                cue = parse_tag(head.strip(), body, self._allow_param)
                if cue is not None:
                    out.append(cue)
            else:
                out.append(token)
        return out


def split_stream(text: str, allow_param: bool = False) -> list[StreamItem]:
    """Pecah teks utuh menjadi urutan teks dan cue, untuk mode whole-response."""
    stream = ExpressionTagStream(allow_param=allow_param)
    return stream.feed(text) + stream.flush()


def clean_text(items: list[StreamItem]) -> str:
    return "".join(item for item in items if isinstance(item, str))
