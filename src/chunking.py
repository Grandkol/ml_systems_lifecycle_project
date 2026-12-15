import re
from pathlib import Path


def parse_markdown(file_path: str | Path) -> list[dict]:
    path = Path(file_path)
    text = path.read_text(encoding="utf-8-sig")

    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)

    chunks = []
    section = ""

    blocks = re.split(r"(?=^#{1,3} )", text, flags=re.MULTILINE)

    for block in blocks:
        title, _, body = block.partition("\n")

        if title.startswith("## "):
            section = re.sub(r"^## (?:\d+\. )?", "", title).strip()
            continue

        match = re.match(r"^### (\d+)\. (.+)", title)

        answer = re.sub(r"(?m)^---[ \t]*$", "", body).strip()

        if match and answer:
            chunks.append({
                "id": int(match[1]),
                "section": section,
                "question": match[2].strip(),
                "answer": answer,
                "source": path.name
            })

    return chunks