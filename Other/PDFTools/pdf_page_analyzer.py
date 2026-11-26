#!/usr/bin/env python3
"""Inspect one PDF page's geometry, typography, and approximate layout.
Usage: python pdf_page_analyzer.py example.pdf 1 [--json report.json]
Page numbers are 1-based. Requires: pip install pymupdf
"""
import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import fitz

PT_TO_MM = 25.4 / 72


def r(value, digits=2):
    return round(float(value), digits)


def rect_data(rect):
    return [r(rect.x0), r(rect.y0), r(rect.x1), r(rect.y1)]


def page_format(width, height):
    sizes = {"A4": (595.28, 841.89), "A5": (419.53, 595.28),
             "A6": (297.64, 419.53), "US Letter": (612, 792),
             "US Legal": (612, 1008), "B5": (498.9, 708.66)}
    for name, (w, h) in sizes.items():
        if (abs(width - w) < 4 and abs(height - h) < 4) or (abs(width - h) < 4 and abs(height - w) < 4):
            return name
    return "Custom"


def cluster(values, tolerance=1.0):
    """Return (representative value, count) clusters for near-identical measurements."""
    groups = []
    for value in sorted(values):
        if groups and abs(value - groups[-1][-1]) <= tolerance:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [(r(statistics.median(group)), len(group)) for group in groups]


def analyze(pdf_path, page_number):
    with fitz.open(pdf_path) as doc:
        if not (1 <= page_number <= len(doc)):
            raise ValueError("Page must be between 1 and {}".format(len(doc)))
        page = doc[page_number - 1]
        width, height = page.rect.width, page.rect.height
        raw = page.get_text("dict", sort=True)
        lines = []
        blocks = []
        image_blocks = []
        font_usage = defaultdict(lambda: {"characters": 0, "spans": 0, "examples": []})
        size_usage = defaultdict(lambda: {"characters": 0, "spans": 0, "examples": []})

        for block in raw["blocks"]:
            box = fitz.Rect(block["bbox"])
            if block["type"] == 1:
                image_blocks.append({"bbox_pt": rect_data(box),
                                     "width_pt": r(box.width), "height_pt": r(box.height)})
                continue
            if block["type"] != 0:
                continue
            text_lines = []
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                if not spans:
                    continue
                text = "".join(s["text"] for s in spans).strip()
                if not text:
                    continue
                lb = fitz.Rect(line["bbox"])
                dominant = max(spans, key=lambda s: len(s["text"].strip()))
                entry = {"text": text, "bbox_pt": rect_data(lb),
                         "font": dominant["font"], "size_pt": r(dominant["size"]),
                         "x0": lb.x0, "x1": lb.x1, "y0": lb.y0, "y1": lb.y1}
                lines.append(entry)
                text_lines.append(entry)
                for span in spans:
                    font = span["font"]
                    size = r(span["size"], 1)
                    chars = len(span["text"].strip())
                    for target, key in ((font_usage, font), (size_usage, size)):
                        target[key]["characters"] += chars
                        target[key]["spans"] += 1
                        if len(target[key]["examples"]) < 3:
                            target[key]["examples"].append(span["text"].strip()[:65])
            if text_lines:
                blocks.append({"bbox_pt": rect_data(box),
                               "text_preview": " ".join(x["text"] for x in text_lines)[:120],
                               "line_count": len(text_lines)})

        # Estimate margins from text only; illustrations and page furniture may distort them.
        if lines:
            text_box = fitz.Rect(min(x["x0"] for x in lines),
                                 min(x["y0"] for x in lines),
                                 max(x["x1"] for x in lines),
                                 max(x["y1"] for x in lines))
            margins = {"left": r(text_box.x0), "right": r(width - text_box.x1),
                       "top": r(text_box.y0), "bottom": r(height - text_box.y1)}
            bounds = rect_data(text_box)
        else:
            margins, bounds = None, None

        # Find a likely body-text size based on the number of characters.
        body_size = max(size_usage, key=lambda k: size_usage[k]["characters"]) if size_usage else None
        body_lines = [line for line in lines if body_size is not None
                      and abs(line["size_pt"] - body_size) <= 0.6
                      and len(line["text"]) >= 12]

        # Approximate columns using horizontal overlap of substantial body-text lines.
        # Split candidate lines at large gaps between their horizontal centers.
        # Avoid counting headers and footers as columns.
        candidates = [line for line in body_lines if width * 0.08 < line["x0"] < width * 0.92]
        centers = sorted((line["x0"] + line["x1"]) / 2 for line in candidates)
        columns = []
        if centers:
            groups = [[centers[0]]]
            for center in centers[1:]:
                if center - groups[-1][-1] > width * 0.18:
                    groups.append([center])
                else:
                    groups[-1].append(center)
            for group in groups:
                if len(group) < max(3, len(candidates) * 0.12):
                    continue
                matched = [line for line in candidates
                           if min(abs((line["x0"] + line["x1"]) / 2 - c) for c in group) < width * 0.09]
                if matched:
                    columns.append({"left_pt": r(statistics.median(x["x0"] for x in matched)),
                                    "right_pt": r(statistics.median(x["x1"] for x in matched)),
                                    "line_count": len(matched)})
        columns.sort(key=lambda c: c["left_pt"])
        gaps = [r(columns[i+1]["left_pt"] - columns[i]["right_pt"])
                for i in range(len(columns)-1)]

        # Within-block baseline spacing is more reliable than spacing across blocks.
        line_steps = []
        for block in raw["blocks"]:
            if block["type"] != 0:
                continue
            body = []
            for line in block.get("lines", []):
                spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
                if spans and body_size is not None and abs(max(spans, key=lambda s: len(s["text"]))["size"] - body_size) < 0.6:
                    body.append(line)
            for a, b in zip(body, body[1:]):
                delta = b["bbox"][1] - a["bbox"][1]
                if 0 < delta < (body_size * 3):
                    line_steps.append(delta)

        embedded = []
        for item in page.get_fonts(full=True):
            # xref, extension, type, basefont, resource_name, encoding, ...
            embedded.append({"base_font": item[3], "type": item[2],
                             "extension": item[1], "xref": item[0]})

        return {
            "file": str(pdf_path), "page": page_number, "total_pages": len(doc),
            "page_size": {"width_pt": r(width), "height_pt": r(height),
                          "width_mm": r(width * PT_TO_MM), "height_mm": r(height * PT_TO_MM),
                          "format": page_format(width, height),
                          "orientation": "landscape" if width > height else "portrait"},
            "text_bounds_pt": bounds, "estimated_text_margins_pt": margins,
            "estimated_text_margins_mm": ({k: r(v * PT_TO_MM) for k, v in margins.items()}
                                          if margins else None),
            "body_font_size_pt_estimate": body_size,
            "fonts_used": dict(sorted(font_usage.items(), key=lambda x: -x[1]["characters"])),
            "font_sizes_used": {str(k): v for k, v in sorted(size_usage.items(),
                                                            key=lambda x: -x[1]["characters"])},
            "fonts_in_page_resources": embedded,
            "text_line_count": len(lines), "text_block_count": len(blocks),
            "estimated_columns": columns, "estimated_column_gaps_pt": gaps,
            "estimated_body_line_pitch_pt": (r(statistics.median(line_steps)) if line_steps else None),
            "image_block_count": len(image_blocks), "image_blocks": image_blocks,
            "text_blocks": blocks,
        }


def print_report(data):
    p = data["page_size"]
    print("\nPDF PAGE ANALYSIS")
    print("File: {} | Page: {}/{}".format(data["file"], data["page"], data["total_pages"]))
    print("\nPAGE SIZE")
    print("  {} x {} pt | {} x {} mm | {} ({})".format(
        p["width_pt"], p["height_pt"], p["width_mm"], p["height_mm"],
        p["format"], p["orientation"]))
    print("\nESTIMATED TEXT MARGINS (page edge to outermost text)")
    if data["estimated_text_margins_pt"]:
        for side, pt in data["estimated_text_margins_pt"].items():
            print("  {:>6}: {:>7.2f} pt  ({:.2f} mm)".format(
                side, pt, data["estimated_text_margins_mm"][side]))
    else:
        print("  No extractable text")
    print("\nFONTS (by characters)")
    for name, info in data["fonts_used"].items():
        print("  {}: {} chars, {} spans | e.g. {!r}".format(
            name, info["characters"], info["spans"], info["examples"][0] if info["examples"] else ""))
    print("\nFONT SIZES (by characters)")
    for size, info in data["font_sizes_used"].items():
        print("  {:>6} pt: {} chars, {} spans | e.g. {!r}".format(
            size, info["characters"], info["spans"], info["examples"][0] if info["examples"] else ""))
    print("\nLAYOUT (heuristic)")
    print("  Body size: {} pt".format(data["body_font_size_pt_estimate"]))
    print("  Text blocks: {} | Lines: {}".format(data["text_block_count"], data["text_line_count"]))
    print("  Columns found: {}".format(len(data["estimated_columns"])))
    for i, col in enumerate(data["estimated_columns"], 1):
        print("    Column {}: x={}..{} pt, {} lines".format(
            i, col["left_pt"], col["right_pt"], col["line_count"]))
    print("  Column gaps: {} pt".format(data["estimated_column_gaps_pt"]))
    print("  Median body line pitch: {} pt".format(data["estimated_body_line_pitch_pt"]))
    print("\nIMAGES")
    print("  Image blocks: {}".format(data["image_block_count"]))
    for i, item in enumerate(data["image_blocks"], 1):
        print("    {}: {} (width {} pt, height {} pt)".format(
            i, item["bbox_pt"], item["width_pt"], item["height_pt"]))
    print("\nNote: Margins, columns, and line pitch are inferred from extractable text.")
    print("Scanned PDFs may require OCR; decorative text, headers, and footers affect estimates.")


def main():
    parser = argparse.ArgumentParser(description="Analyze typography and layout of one PDF page")
    parser.add_argument("pdf", nargs="?", help="PDF path (defaults to first PDF beside this script)")
    parser.add_argument("page", type=int, nargs="?", default=1, help="1-based page number")
    parser.add_argument("--json", nargs="?", const="auto", help="Also save full report as JSON")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    if args.pdf:
        pdf_path = Path(args.pdf)
        if not pdf_path.is_absolute():
            pdf_path = folder / pdf_path
    else:
        candidates = sorted(folder.glob("*.pdf"))
        if not candidates:
            parser.error("No PDF found beside the script; specify a PDF filename")
        pdf_path = candidates[0]
    if not pdf_path.is_file():
        parser.error("PDF not found: {}".format(pdf_path))
    result = analyze(pdf_path, args.page)
    print_report(result)
    if args.json is not None:
        output = (folder / (pdf_path.stem + "-page-{}-analysis.json".format(args.page))
                  if args.json == "auto" else Path(args.json))
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\nJSON saved:", output)

if __name__ == "__main__":
    main()
