"""Processing pipeline: parse, normalize, chunk, flag and embed (system-design.md T1, T2, T6, T7).

Parsing is a small Markdown heading parser, enough for the policy source; production uses a
parsing libraries for Office files and Amazon Textract for PDFs.
"""

import re

from kb.ingestion.models import PolicyFrontMatter, PolicyRecord
from kb.models import POLICY_SOURCE, Chunk, KnowledgeItem, Section, group_principal, policy_item_id
from kb.providers.protocols import EmbeddingProvider

HEADING = re.compile(r"^(#{1,6})\s+(.+?)(?:\s+#+)?\s*$")
FENCE = re.compile(r"^(```|~~~)")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
INTRODUCTION = "Introduction"
MAX_CHUNK_CHARS = 1200
HEADER_SEPARATOR = " › "
INSTRUCTION_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in [
        r"ignore (all |any )?(previous|prior|above) instructions",
        r"\byou are now\b",
        r"\bsystem prompt\b",
        r"disregard (the |all )?(previous|prior|above)",
        r"ignora (le |tutte le )?istruzioni precedenti",
    ]
]
CONTAINS_INSTRUCTIONS = "contains_instructions"


def parse_sections(body: str) -> tuple[str | None, list[Section]]:
    """Splits Markdown into sections keyed by their heading path; the H1 is returned as title."""
    title: str | None = None
    stack: list[tuple[int, str]] = []
    sections: list[Section] = []
    lines: list[str] = []
    in_fence = False

    def flush() -> None:
        text = "\n".join(lines).strip()
        if text:
            path = [heading for _, heading in stack] or [INTRODUCTION]
            sections.append(Section(path=path, text=text))
        lines.clear()

    for line in body.splitlines():
        if FENCE.match(line.strip()):
            in_fence = not in_fence
        match = None if in_fence else HEADING.match(line)
        if not match:
            lines.append(line)
            continue
        flush()
        level, heading = len(match.group(1)), match.group(2).strip()
        if level == 1 and title is None:
            title = heading
            continue
        stack = [(lvl, text) for lvl, text in stack if lvl < level] + [(level, heading)]
    flush()
    return title, sections


def normalize(record: PolicyRecord) -> KnowledgeItem:
    _, sections = parse_sections(record.body)
    return item_from_policy(
        record.front_matter,
        sections,
        source_path=record.source_path,
        content_hash=record.content_hash,
        body_hash=record.body_hash,
    )


def item_from_policy(
    front_matter: PolicyFrontMatter,
    sections: list[Section],
    source_path: str,
    content_hash: str,
    body_hash: str,
) -> KnowledgeItem:
    return KnowledgeItem(
        item_id=policy_item_id(front_matter.id),
        source=POLICY_SOURCE,
        source_path=source_path,
        title=front_matter.title,
        language=front_matter.language,
        owner=front_matter.owner,
        countries=front_matter.countries,
        employment_types=front_matter.employment_types,
        effective_from=front_matter.effective_from,
        effective_to=front_matter.effective_to,
        supersedes=policy_item_id(front_matter.supersedes) if front_matter.supersedes else None,
        system_of_record=front_matter.system_of_record,
        acl=sorted({group_principal(group) for group in front_matter.allowed_groups}),
        sections=sections,
        content_hash=content_hash,
        body_hash=body_hash,
    )


def chunk_item(item: KnowledgeItem, version: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in item.sections:
        header = HEADER_SEPARATOR.join([item.title, *section.path])
        for text in split_text(section.text):
            chunks.append(
                Chunk(
                    chunk_id=f"{item.item_id}#{version}#{len(chunks)}",
                    item_id=item.item_id,
                    version=version,
                    ordinal=len(chunks),
                    section_path=section.path,
                    header=header,
                    text=text,
                    language=item.language,
                    flags=instruction_flags(text),
                )
            )
    return chunks


def split_text(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    """Packs paragraphs, then sentences, into pieces of at most `max_chars` characters."""
    units: list[str] = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        if len(paragraph) <= max_chars:
            units.append(paragraph)
        else:
            units += _split_long(paragraph, max_chars)
    pieces: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}" if current else unit
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            current = unit
    if current:
        pieces.append(current)
    return pieces


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for sentence in SENTENCE_END.split(paragraph):
        while len(sentence) > max_chars:
            pieces.append(sentence[:max_chars])
            sentence = sentence[max_chars:]
        candidate = f"{current} {sentence}" if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            pieces.append(current)
            current = sentence
    if current:
        pieces.append(current)
    return pieces


def instruction_flags(text: str) -> list[str]:
    """Heuristic flag for instruction-like text; it marks risk for the agent, it is no defense."""
    return [CONTAINS_INSTRUCTIONS] if any(p.search(text) for p in INSTRUCTION_PATTERNS) else []


def embedding_input(chunk: Chunk) -> str:
    return f"{chunk.header}\n\n{chunk.text}"


def embed_chunks(chunks: list[Chunk], embedder: EmbeddingProvider) -> list[Chunk]:
    if not chunks:
        return []
    vectors = embedder.embed_documents([embedding_input(chunk) for chunk in chunks])
    return [
        chunk.model_copy(update={"embedding": vector, "embedding_model": embedder.model_id})
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
