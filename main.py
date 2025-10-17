#!/usr/bin/env python3
"""
Generate a large test PDF with:
- num_pages total pages (default 2000)
- n_top top-level sections (default 5)
- m_depth levels of nested “folder” bookmarks beneath the top level (default 3)
- 1 bookmark per page at the leaf level (so lowest folder level can contain many page bookmarks)

Dependencies:
    pip install reportlab
"""

import math
import argparse
from dataclasses import dataclass
from typing import Dict, Tuple, Set, List

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph


LOREM = (
    "Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed non risus. "
    "Suspendisse lectus tortor, dignissim sit amet, adipiscing nec, ultricies sed, dolor. "
    "Cras elementum ultrices diam. Maecenas ligula massa, varius a, semper congue, euismod non, mi. "
    "Proin porttitor, orci nec nonummy molestie, enim est eleifend mi, non fermentum diam nisl sit amet erat. "
    "Duis semper. Duis arcu massa, scelerisque vitae, consequat in, pretium a, enim.",

    "Pellentesque congue. Ut in risus volutpat libero pharetra tempor. Cras vestibulum bibendum augue. "
    "Praesent egestas leo in pede. Praesent blandit odio eu enim. Pellentesque sed dui ut augue blandit sodales. "
    "Vestibulum ante ipsum primis in faucibus orci luctus et ultrices posuere cubilia Curae; Aliquam nibh. "
    "Mauris ac mauris sed pede pellentesque fermentum. Maecenas adipiscing ante non diam sodales hendrerit.",

    "Ut velit mauris, egestas sed, gravida nec, ornare ut, mi. Aenean ut orci vel massa suscipit pulvinar. "
    "Nulla sollicitudin. Fusce varius, ligula non tempus aliquam, nunc turpis ullamcorper nibh, in tempus sapien eros vitae ligula. "
    "Pellentesque rhoncus nunc et augue. Integer id felis. Curabitur aliquet pellentesque diam. Integer quis metus vitae elit lobortis egestas."
)


@dataclass(frozen=True)
class Node:
    path: Tuple[int, ...]  # e.g., (0, 2, 4) for Section1/Sub3/Sub5


def index_to_path(idx: int, base: int, depth: int) -> Tuple[int, ...]:
    """Convert an integer to a base-`base` tuple of length `depth` (most-significant first)."""
    digits = [0] * depth
    for i in range(depth - 1, -1, -1):
        digits[i] = idx % base
        idx //= base
    return tuple(digits)


def title_for_level(path_prefix: Tuple[int, ...]) -> str:
    """Human-readable titles for each folder level based on the path prefix length."""
    level = len(path_prefix)
    # Customize labels per level:
    if level == 1:
        return f"Section {path_prefix[0] + 1}"
    else:
        return f"Sub {level}-{path_prefix[-1] + 1}"  # e.g., "Sub 2-3" means level 2, item 3


def build_lorem_paragraphs(styles) -> List[Paragraph]:
    body: ParagraphStyle = styles["BodyText"]
    # Slightly larger and tighter for dense test pages
    dense = ParagraphStyle(
        "Dense",
        parent=body,
        fontName="Times-Roman",
        fontSize=11,
        leading=14,
        spaceAfter=8,
    )
    return [Paragraph(text, dense) for text in LOREM]


def generate_pdf(
    output_path: str = "test_2000_pages_bookmarks.pdf",
    num_pages: int = 2000,
    n_top: int = 5,
    m_depth: int = 3,
    pagesize=LETTER,
):
    """
    Create a PDF with `num_pages`. Bookmarks form an m_depth-level folder hierarchy
    with `n_top` items per level (balanced). Each *leaf* contains page-level bookmarks.
    """
    if n_top < 1:
        raise ValueError("n_top must be >= 1")
    if m_depth < 1:
        raise ValueError("m_depth must be >= 1")
    if num_pages < 1:
        raise ValueError("num_pages must be >= 1")

    c = canvas.Canvas(output_path, pagesize=pagesize)
    c.setTitle(f"Test PDF: {num_pages} pages, {n_top} top, depth {m_depth}")
    c.setAuthor("PDF Generator Script")

    width, height = pagesize
    margin = 0.75 * inch
    text_width = width - 2 * margin
    y_start = height - margin

    styles = getSampleStyleSheet()
    paras = build_lorem_paragraphs(styles)

    # Hierarchy math
    leaves = n_top ** m_depth  # number of leaf folders
    pages_per_leaf = math.ceil(num_pages / leaves)

    created_nodes: Set[Node] = set()  # tracks which folder nodes are already outlined
    # Remember the page key that first introduced a given node (to point the folder to its first page)
    node_first_page_key: Dict[Node, str] = {}

    for page_idx in range(num_pages):
        page_num = page_idx + 1
        # Which leaf (folder) does this page belong to?
        leaf_idx = min(page_idx // pages_per_leaf, leaves - 1)
        path = index_to_path(leaf_idx, base=n_top, depth=m_depth)  # tuple like (a, b, c)

        # Bookmark for this actual page
        page_key = f"page_{page_num}"
        c.bookmarkPage(page_key)

        # Ensure the folder path is outlined (once), pointing to the *first* page seen in that node
        for level in range(1, m_depth + 1):
            node = Node(path=path[:level])
            if node not in created_nodes:
                # Parent’s outline must exist before child; this loop is in order, so it’s fine.
                created_nodes.add(node)
                # If this is the first page we see for this node, remember its key
                if node not in node_first_page_key:
                    node_first_page_key[node] = page_key

                c.addOutlineEntry(
                    title_for_level(node.path),
                    node_first_page_key[node],
                    level=level - 1,               # outline levels are 0-based in ReportLab
                    closed=(level < m_depth)        # collapse higher folders by default
                )

        # Add the *page-level* bookmark as a child under the leaf folder
        c.addOutlineEntry(
            f"Page {page_num}",
            page_key,
            level=m_depth,  # one level deeper than the folders
            closed=False
        )

        # ---- Page content (3 dense paragraphs, 2 breaks) ----
        y = y_start
        for p in paras:
            w, h = p.wrap(text_width, height)  # compute needed height
            if y - h < margin:  # new page if not enough room (unlikely here, but safe)
                c.showPage()
                c.bookmarkPage(page_key)  # ensure bookmark still targets this page
                y = y_start
            p.drawOn(c, margin, y - h)
            y -= (h + 12)  # small gap between paragraphs

        c.showPage()

    c.save()
    print(f"✅ Wrote {output_path} with {num_pages} pages, {n_top} top-levels, depth {m_depth}.")


def parse_args():
    ap = argparse.ArgumentParser(description="Generate a large test PDF with hierarchical bookmarks.")
    ap.add_argument("-o", "--output", default="test_2000_pages_bookmarks.pdf", help="Output PDF path")
    ap.add_argument("-p", "--pages", type=int, default=2000, help="Total number of pages")
    ap.add_argument("-n", "--n_top", type=int, default=5, help="Number of top-level sections")
    ap.add_argument("-m", "--m_depth", type=int, default=3, help="Depth of folder-style bookmark levels")
    return ap.parse_args()


if __name__ == "__main__":
    args = parse_args()
    generate_pdf(
        output_path=args.output,
        num_pages=args.pages,
        n_top=args.n_top,
        m_depth=args.m_depth,
    )
