import json
import re
from pathlib import Path

from bs4 import BeautifulSoup


RAW_DIR = Path("data/raw")
PROCESSED_DIR = Path("data/processed")
CHUNKS_PATH = PROCESSED_DIR / "chunks.jsonl"

CHUNK_SIZE_WORDS = 450
CHUNK_OVERLAP_WORDS = 75


def extract_clean_text(html_path: Path) -> str:
    """
    Extract readable text from an SEC HTML filing.
    """

    html = html_path.read_text(
        encoding="utf-8",
        errors="ignore",
    )

    soup = BeautifulSoup(
        html,
        "html.parser",
    )

    # Remove content that is not useful for natural-language retrieval.
    for tag in soup(
        ["script", "style", "noscript", "svg"]
    ):
        tag.decompose()

    # Remove hidden Inline XBRL metadata while keeping
    # visible financial facts in the filing.
    for tag in soup.find_all():
        tag_name = (tag.name or "").lower()

        if tag_name in {"ix:header", "ix:hidden"}:
            tag.decompose()

    raw_text = soup.get_text(
        separator="\n",
        strip=True,
    )

    cleaned_lines = []
    previous_line = None

    for line in raw_text.splitlines():

        line = re.sub(
            r"\s+",
            " ",
            line,
        ).strip()

        if not line:
            continue

        # Remove immediate duplicate lines.
        if line == previous_line:
            continue

        cleaned_lines.append(line)
        previous_line = line

    return "\n".join(cleaned_lines)


def parse_file_metadata(html_path: Path) -> dict:
    """
    Extract ticker, form, and filing date from the filename.
    """

    pattern = (
        r"^(?P<ticker>[^_]+)_"
        r"(?P<form>10-K|10-Q)_"
        r"(?P<filing_date>\d{4}-\d{2}-\d{2})$"
    )

    match = re.match(
        pattern,
        html_path.stem,
    )

    if not match:
        raise ValueError(
            f"Unexpected filename format: {html_path.name}"
        )

    metadata = match.groupdict()

    sidecar = html_path.with_suffix(".json")

    if sidecar.exists():
        metadata.update(
            json.loads(sidecar.read_text(encoding="utf-8"))
        )

    return metadata


def chunk_text(
    text: str,
    chunk_size_words: int = CHUNK_SIZE_WORDS,
    overlap_words: int = CHUNK_OVERLAP_WORDS,
) -> list[str]:
    """
    Split text into overlapping word-based chunks.
    """

    if overlap_words >= chunk_size_words:
        raise ValueError(
            "overlap_words must be smaller than chunk_size_words"
        )

    words = text.split()

    chunks = []

    step = chunk_size_words - overlap_words

    for start in range(
        0,
        len(words),
        step,
    ):
        end = min(
            start + chunk_size_words,
            len(words),
        )

        chunk = " ".join(
            words[start:end]
        )

        if chunk:
            chunks.append(chunk)

        if end == len(words):
            break

    return chunks


def prepare_documents():
    """
    Parse all SEC filings and generate clean text + JSONL chunks.
    """

    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    html_files = sorted(
        RAW_DIR.glob("*.htm")
    )

    if not html_files:
        raise FileNotFoundError(
            "No .htm files found in data/raw"
        )

    all_chunks = []

    for html_path in html_files:

        metadata = parse_file_metadata(
            html_path
        )

        print(
            f"\nProcessing: {html_path.name}"
        )

        clean_text = extract_clean_text(
            html_path
        )

        text_output_path = (
            PROCESSED_DIR
            / f"{html_path.stem}.txt"
        )

        text_output_path.write_text(
            clean_text,
            encoding="utf-8",
        )

        chunks = chunk_text(
            clean_text
        )

        for index, chunk in enumerate(chunks):

            chunk_record = {
                "chunk_id": (
                    f"{metadata['ticker']}_"
                    f"{metadata['form']}_"
                    f"{metadata['filing_date']}_"
                    f"{index:04d}"
                ),
                "ticker": metadata["ticker"],
                "form": metadata["form"],
                "filing_date": metadata["filing_date"],
                "period_end": metadata.get("period_end"),
                "accession_number": metadata.get("accession_number"),
                "source_url": metadata.get("source_url"),
                "source_file": html_path.name,
                "chunk_index": index,
                "text": chunk,
            }

            all_chunks.append(
                chunk_record
            )

        print(
            "Clean text characters:",
            len(clean_text),
        )

        print(
            "Chunks created:",
            len(chunks),
        )

    with CHUNKS_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        for chunk in all_chunks:

            file.write(
                json.dumps(
                    chunk,
                    ensure_ascii=False,
                )
                + "\n"
            )

    print(
        "\nTotal chunks:",
        len(all_chunks),
    )

    print(
        "Chunks saved to:",
        CHUNKS_PATH,
    )


if __name__ == "__main__":
    prepare_documents()
