#!/usr/bin/env python3
"""Prepare PDF reading material, crop figures, and audit Markdown."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def writable(paths, overwrite):
    existing = [str(p) for p in paths if p.exists()]
    if existing and not overwrite:
        raise ValueError("Output exists; use --overwrite for your own generated files: " + ", ".join(existing[:5]))


def contact_sheet(paths, out):
    from PIL import Image, ImageDraw
    cell_w, cell_h = 330, 450
    canvas = Image.new("RGB", (cell_w * 3, cell_h * ((len(paths) + 2) // 3)), "#eeeeee")
    draw = ImageDraw.Draw(canvas)
    for k, path in enumerate(paths):
        with Image.open(path) as source:
            im = source.convert("RGB")
        im.thumbnail((cell_w - 12, cell_h - 28))
        x, y = (k % 3) * cell_w, (k // 3) * cell_h
        canvas.paste(im, (x + (cell_w - im.width) // 2, y + 24))
        draw.text((x + 8, y + 6), path.stem, fill="black")
    canvas.save(out)


def prepare(args):
    import pdfplumber
    source, work = args.pdf.resolve(), args.work.resolve()
    if not 0 <= args.top_margin < 0.4 or not 0 <= args.bottom_margin < 0.4:
        raise ValueError("Margins must be fractions in [0, 0.4).")
    with pdfplumber.open(source) as pdf:
        files = [work / "inventory.json"]
        for i in range(1, len(pdf.pages) + 1):
            files += [work / f"page_{i:02d}.txt", work / f"cols_{i:02d}.txt", work / f"page_{i:02d}.png"]
        files += [work / f"contact_{k + 1:02d}.png" for k in range((len(pdf.pages) + 11) // 12)]
        writable(files, args.overwrite)
        work.mkdir(parents=True, exist_ok=True)
        inventory = {"source_pdf": str(source), "page_count": len(pdf.pages), "pages": []}
        images = []
        for i, page in enumerate(pdf.pages, 1):
            (work / f"page_{i:02d}.txt").write_text(page.extract_text(x_tolerance=0.7) or "", encoding="utf-8")
            x0, top, x1, bottom = page.bbox
            width, height = x1 - x0, bottom - top
            col_text = []
            for col in range(args.columns):
                box = (x0 + width * col / args.columns, top + args.top_margin * height,
                       x0 + width * (col + 1) / args.columns, bottom - args.bottom_margin * height)
                col_text.append(page.crop(box).extract_text(x_tolerance=0.7) or "")
            (work / f"cols_{i:02d}.txt").write_text("\n\n--- NEXT COLUMN ---\n\n".join(col_text), encoding="utf-8")
            img = work / f"page_{i:02d}.png"
            page.to_image(resolution=args.dpi).save(img)
            images.append(img)
            labels = []
            for line in page.extract_text_lines(x_tolerance=0.7):
                if re.search(r"^(?:Fig(?:ure)?\.?\s*\d|Table\s*\d|Algorithm\s*\d|References|Appendix)", line["text"], re.I):
                    labels.append({"text": line["text"], "bbox": [line[k] for k in ("x0", "top", "x1", "bottom")]})
            inventory["pages"].append({
                "page": i, "bbox": list(page.bbox), "text_chars": len(page.chars),
                "image_boxes": [[im[k] for k in ("x0", "top", "x1", "bottom")] for im in page.images],
                "label_candidates": labels,
            })
        for k in range(0, len(images), 12):
            contact_sheet(images[k:k + 12], work / f"contact_{k // 12 + 1:02d}.png")
        write_json(work / "inventory.json", inventory)
    print(json.dumps({"page_count": inventory["page_count"], "work": str(work)}, ensure_ascii=False))


def crop(args):
    import pdfplumber
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    assets = args.assets.resolve()
    figures = manifest["figures"]
    targets = [assets / f["file"] for f in figures]
    if len(set(targets)) != len(targets):
        raise ValueError("Duplicate figure filenames.")
    for target in targets:
        if target.parent != assets or target.suffix.lower() != ".png":
            raise ValueError("Figure file must be a plain .png filename.")
    writable(targets, args.overwrite)
    with pdfplumber.open(args.pdf) as pdf:
        # Check all coordinates before writing any crops.
        for figure in figures:
            page_no = int(figure["page"])
            if not 1 <= page_no <= len(pdf.pages):
                raise ValueError(f"Invalid page: {page_no}")
            box = figure["bbox"]
            if len(box) != 4:
                raise ValueError("bbox needs four coordinates.")
            bx0, bt, bx1, bb = pdf.pages[page_no - 1].bbox
            if not (bx0 <= box[0] < box[2] <= bx1 and bt <= box[1] < box[3] <= bb):
                raise ValueError(f"Out-of-page crop: figure {figure['id']}")
        assets.mkdir(parents=True, exist_ok=True)
        for figure, target in zip(figures, targets):
            pdf.pages[int(figure["page"]) - 1].crop(tuple(figure["bbox"])).to_image(resolution=args.dpi).save(target)
    print(json.dumps({"figures": len(figures), "assets": str(assets)}, ensure_ascii=False))


def strip_code(text):
    """Remove fenced code and inline code before inspecting Markdown syntax."""
    result, fence = [], None
    for line in text.splitlines():
        m = re.match(r"^\s*([`~]{3,})", line)
        if m:
            token = m[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            result.append("")
        else:
            result.append("" if fence else re.sub(r"`+[^`\n]*`+", "", line))
    return "\n".join(result)


def local_links(text, base):
    # Handles conventional inline links, reference links, and HTML image tags.
    targets = re.findall(r"!?\[[^\]\n]*\]\(\s*(<[^>]+>|[^)\n]+)\)", text)
    targets += re.findall(r"^\s*\[[^\]]+\]:\s*(<[^>]+>|\S+)", text, re.M)
    targets += re.findall(r"<img\b[^>]*\bsrc=[\"']([^\"']+)[\"']", text, re.I)
    files, issues = set(), []
    for target in targets:
        target = target.strip()
        if target.startswith("<"):
            target = target[1:target.index(">")]
        else:
            target = re.split(r'\s+["\']', target, maxsplit=1)[0]
        parsed = urlsplit(target)
        if parsed.scheme or parsed.netloc:
            if parsed.scheme == "file":
                issues.append("Nonportable file URI: " + target)
            continue
        if not parsed.path:
            continue
        path = (base / unquote(parsed.path)).resolve()
        if not path.is_relative_to(base):
            issues.append("Local link outside document directory: " + target)
        elif not path.is_file():
            issues.append("Missing local link: " + target)
        else:
            files.add(path)
    return files, issues


def next_block(text, marker, kind):
    start = text.find(marker)
    if start < 0:
        return []
    lines = text[start:].splitlines()[1:]
    table, begun = [], False
    for line in lines:
        if line.lstrip().startswith("|"):
            table.append(line)
            begun = True
        elif begun:
            break
        elif re.match(r"^#{1,6}\s", line):
            break
    rows = []
    for line in table:
        cells = re.split(r"(?<!\\)\|", line.strip().strip("|"))
        if all(re.fullmatch(r"\s*:?-+:?\s*", cell) for cell in cells):
            continue
        rows.append([c.strip() for c in cells])
    return rows


def fenced_line_count(text, marker):
    """Count physical source lines in the first fenced block after the caption."""
    start = text.find(marker)
    if start < 0:
        return None
    fence = None
    count = 0
    for line in text[start:].splitlines()[1:]:
        if fence is not None:
            stripped = line.strip()
            if stripped.startswith(fence) and set(stripped) == {fence[0]}:
                return count
            count += 1
        elif re.match(r"^#{1,6}\s", line):
            break
        else:
            opener = re.match(r"^\s*(`{3,}|~{3,})", line)
            if opener:
                fence = opener[1]
    return None


def inspect_document(md, manifest_path=None):
    md = md.resolve()
    text = md.read_text(encoding="utf-8")
    clean = strip_code(text)
    files, errors = local_links(clean, md.parent)
    tags = re.findall(r"\\tag\*?\{([^}]+)\}", clean)
    warnings = []
    if len(re.findall(r"(?<!\\)\$\$", clean)) % 2:
        errors.append("Unpaired display-math delimiters.")
    if re.search(r"<!--[^>]*(?:INSERT|TODO)|\bTODO\b|待翻译|待补充|cid:", clean):
        errors.append("Unfinished placeholder or PDF extraction artifact.")
    if manifest_path:
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
        needed = {"source_pdf", "page_count", "coverage", "sections", "equations",
                  "figures", "tables", "algorithms", "reference_count", "references_heading"}
        missing = sorted(needed - m.keys())
        if missing:
            errors.append("Missing manifest fields: " + ", ".join(missing))
        else:
            source = Path(m["source_pdf"]).expanduser().resolve()
            if source not in files:
                errors.append("Source PDF is missing from the document's local links.")
            page_numbers = [c["page"] for c in m["coverage"]]
            if sorted(page_numbers) != list(range(1, m["page_count"] + 1)):
                errors.append("Coverage must list every source page exactly once.")
            if any(c.get("status") != "verified" or not c.get("content") for c in m["coverage"]):
                errors.append("Some source pages have not been marked verified with content notes.")
            if tags != [str(t) for t in m["equations"]]:
                errors.append("Equation tags differ from source manifest (missing/duplicate/order).")
            for section in m["sections"]:
                if section not in clean.splitlines():
                    errors.append("Missing section: " + section)
            for kind in ("figures", "tables"):
                for item in m[kind]:
                    if clean.count(item["caption"]) != 1:
                        errors.append(f"Expected one {kind} caption: {item['id']}")
                    if kind == "figures" and not any(p.name == item["file"] for p in files):
                        errors.append("Figure not linked: " + item["file"])
                    if kind == "tables":
                        rows = next_block(clean, item["caption"], kind)
                        if len(rows) != item["data_rows"] + 1 or any(len(r) != item["columns"] for r in rows):
                            errors.append(f"Table shape mismatch: {item['id']}")
            for algorithm in m["algorithms"]:
                marker = algorithm["heading"]
                if algorithm.get("format", "table") == "code":
                    count = fenced_line_count(text, marker) if clean.count(marker) == 1 else None
                    if count != algorithm["lines"]:
                        errors.append(f"Code listing line count mismatch: {marker} ({count}, expected {algorithm['lines']})")
                    continue
                rows = next_block(clean, marker, "algorithm")
                nums = [r[0] for r in rows[1:]]
                if nums != [str(i) for i in range(1, algorithm["lines"] + 1)]:
                    errors.append("Algorithm line numbering mismatch: " + marker)
            heading = m["references_heading"]
            if heading not in clean and m["reference_count"]:
                errors.append("Missing references heading.")
            else:
                section = clean.split(heading, 1)[-1]
                section = re.split(r"\n#{1,6}\s", section, maxsplit=1)[0]
                count = len(re.findall(r"^\d+\.\s", section, re.M))
                if count != m["reference_count"]:
                    errors.append(f"Reference count: got {count}, expected {m['reference_count']}")
    else:
        warnings.append("No source manifest: semantic coverage/count completeness not checked.")
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "equation_tags": tags, "local_files": sorted(str(p) for p in files)}


def check(args):
    report = inspect_document(args.md, args.manifest)
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("pdf", type=Path)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--columns", type=int, choices=(1, 2), default=2)
    p.add_argument("--top-margin", type=float, default=0.06)
    p.add_argument("--bottom-margin", type=float, default=0.06)
    p.add_argument("--dpi", type=int, default=90)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=prepare)
    p = sub.add_parser("crop")
    p.add_argument("pdf", type=Path)
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--assets", type=Path, required=True)
    p.add_argument("--dpi", type=int, default=250)
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=crop)
    p = sub.add_parser("check")
    p.add_argument("md", type=Path)
    p.add_argument("--manifest", type=Path)
    p.add_argument("--report", type=Path)
    p.set_defaults(func=check)
    args = parser.parse_args()
    try:
        return args.func(args) or 0
    except (ValueError, OSError, KeyError, ImportError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
