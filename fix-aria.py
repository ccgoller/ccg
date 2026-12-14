#!/usr/bin/env python3
"""
Post-render script: fix Quarto navigation semantics, landmarks, focus order,
active-page indicators, table headers, and skip-link placement.

This runs as a Quarto post-render hook so accessibility fixes are baked into
every generated HTML file rather than relying solely on JavaScript timing.

Usage:
    python3 fix-aria.py [output_dir]

The output directory defaults to "_site" (Quarto's default) but can be
overridden via the first positional argument or the QUARTO_OUTPUT_DIR
environment variable.
"""
import os
import re
import sys
from pathlib import Path

DEFAULT_OUTPUT_DIR = "_site"

# Match any complete <button ...> opening tag, correctly skipping over
# quoted attribute values that may themselves contain ">".
_BUTTON_TAG = re.compile(
    r"""<button\b(?:[^>"']|"[^"]*"|'[^']*')*>""",
    re.DOTALL,
)
# Detect navbar-toggler as an exact CSS class (space- or quote-delimited).
_TOGGLER_CLASS = re.compile(
    r"""class="(?:[^"]* )?navbar-toggler(?= |")|"""
    r"""class='(?:[^']* )?navbar-toggler(?= |')"""
)
# The role="menu" (or role='menu') attribute to strip (with surrounding whitespace).
_ROLE_MENU = re.compile(r"""\s+role=["']menu["']""")


def _fix_button_tag(match: re.Match) -> str:
    """Remove role="menu" from a button tag that has the navbar-toggler class."""
    tag = match.group(0)
    if _TOGGLER_CLASS.search(tag):
        tag = _ROLE_MENU.sub("", tag)
    return tag


def _fix_header_nav_semantics(text: str, filename: str) -> str:
    """Fix navbar landmarks, focus order, icons, logo link, dropdown role, and active page state."""
    header_match = re.search(r"<header\b[^>]*\bid=\"quarto-header\"[^>]*>.*?</header>", text, re.DOTALL)
    if not header_match:
        return text

    header = header_match.group(0)

    # 1. Label primary navigation landmark.
    header = re.sub(
        r'<nav\b([^>]*\bclass="[^"]*\bnavbar\b[^"]*"[^>]*)>',
        lambda m: m.group(0) if "aria-label=" in m.group(0) else f'<nav{m.group(1)} aria-label="Primary navigation">',
        header,
        count=1,
    )

    # 2. Mark navbar logo link presentational to avoid duplicate adjacent Home links.
    def _fix_logo_anchor(m: re.Match) -> str:
        block = m.group(0)
        opening_end = block.index(">")
        opening = block[: opening_end + 1]
        rest = block[opening_end + 1 :]
        if 'aria-hidden=' not in opening:
            opening = opening[:-1] + ' aria-hidden="true">'
        if 'tabindex=' not in opening:
            opening = opening[:-1] + ' tabindex="-1">'
        rest = re.sub(r'\balt="[^"]*"', 'alt=""', rest)
        return opening + rest

    header = re.sub(
        r'<a\b[^>]*\bclass="[^"]*\bnavbar-brand-logo\b[^"]*"[^>]*>.*?</a>',
        _fix_logo_anchor,
        header,
        count=1,
        flags=re.DOTALL,
    )

    # 3. Strip invalid unlabeled role="img" on decorative Bootstrap icons and hide from AT.
    def _fix_icon(m: re.Match) -> str:
        tag = m.group(0)
        tag = re.sub(r"""\s+role=["']img["']""", "", tag)
        if "aria-hidden=" not in tag:
            tag = tag[:-1] + ' aria-hidden="true">'
        return tag

    header = re.sub(r'<i\b[^>]*\bclass="[^"]*\bbi\b[^"]*"[^>]*>', _fix_icon, header)

    # 4. Convert every navbar dropdown toggle (#nav-menu-*) from <a href="#"> to semantic <button type="button">.
    def _fix_more_toggle(m: re.Match) -> str:
        opening = m.group(1)
        inner = m.group(2)
        opening = re.sub(r'\s+href="[^"]*"', "", opening)
        opening = re.sub(r'\s+role="[^"]*"', "", opening)
        opening = re.sub(r"^<a\b", '<button type="button"', opening)
        return f"{opening}{inner}</button>"

    header = re.sub(
        r'(<a\b[^>]*\bid="nav-menu-[^"]+"[^>]*>)(.*?)</a>',
        _fix_more_toggle,
        header,
        flags=re.DOTALL,
    )

    # 5. Make reader toggle an accessible button without empty href="".
    def _fix_reader_toggle(m: re.Match) -> str:
        tag = m.group(0)
        tag = re.sub(r'\s+href=""', "", tag)
        if "role=" not in tag:
            tag = tag[:-1] + ' role="button">'
        if "tabindex=" not in tag:
            tag = tag[:-1] + ' tabindex="0">'
        if "aria-label=" not in tag:
            tag = tag[:-1] + ' aria-label="Toggle focused reading mode">'
        if "aria-pressed=" not in tag:
            tag = tag[:-1] + ' aria-pressed="false">'
        tag = re.sub(r'\btitle="[^"]*"', 'title="Toggle focused reading mode"', tag)
        return tag

    header = re.sub(
        r'<a\b[^>]*\bclass="[^"]*\bquarto-reader-toggle\b[^"]*"[^>]*>',
        _fix_reader_toggle,
        header,
        count=1,
    )

    # 6. Move #quarto-search after .quarto-navbar-tools so DOM focus order matches visual order.
    search_match = re.search(r'[ \t]*<div\b[^>]*\bid="quarto-search"[^>]*></div>\n?', header)
    tools_match = re.search(r'<div\b[^>]*\bclass="[^"]*\bquarto-navbar-tools\b[^"]*"[^>]*>.*?</div>\s*</div>', header, re.DOTALL)
    # Match the full .quarto-navbar-tools wrapper precisely (contains one inner div).
    tools_block = re.search(
        r'<div\b[^>]*\bclass="[^"]*\bquarto-navbar-tools\b[^"]*"[^>]*>.*?</a>\s*</div>',
        header,
        re.DOTALL,
    )
    if search_match and tools_block and search_match.start() < tools_block.start():
        search_html = search_match.group(0).strip()
        header = header[: search_match.start()] + header[search_match.end() :]
        tools_block = re.search(
            r'<div\b[^>]*\bclass="[^"]*\bquarto-navbar-tools\b[^"]*"[^>]*>.*?</a>\s*</div>',
            header,
            re.DOTALL,
        )
        if tools_block:
            header = (
                header[: tools_block.end()]
                + "\n            "
                + search_html
                + header[tools_block.end() :]
            )

    # 7. Set aria-current="page" on Home brand link when on index.html.
    if filename == "index.html":
        header = re.sub(
            r'<a\s+class="navbar-brand"\s+href="\./index\.html">',
            '<a class="navbar-brand" href="./index.html" aria-current="page">',
            header,
            count=1,
        )

    # 8. Mark active dropdown item and its parent dropdown toggle on dropdown subpages.
    dropdown_href = f"./{filename}"
    dropdown_pattern = re.compile(
        r'<a\b([^>]*\bclass="[^"]*\bdropdown-item\b[^"]*"[^>]*\bhref="' + re.escape(dropdown_href) + r'"[^>]*)>'
    )
    if dropdown_pattern.search(header):
        def _mark_dropdown_item(m: re.Match) -> str:
            tag = m.group(0)
            if " active" not in tag and 'class="active' not in tag:
                tag = tag.replace('class="dropdown-item', 'class="dropdown-item active', 1)
            if "aria-current=" not in tag:
                tag = tag[:-1] + ' aria-current="page">'
            return tag

        header = dropdown_pattern.sub(_mark_dropdown_item, header, count=1)

        def _mark_more_active(m: re.Match) -> str:
            tag = m.group(0)
            if " active" not in tag:
                tag = tag.replace('class="nav-link dropdown-toggle', 'class="nav-link dropdown-toggle active', 1)
            return tag

        # Mark only the dropdown toggle whose menu contains the current page.
        def _mark_parent_block(m: re.Match) -> str:
            block = m.group(0)
            if f'href="{dropdown_href}"' not in block:
                return block
            return re.sub(r'<(?:a|button)\b[^>]*\bid="nav-menu-[^"]+"[^>]*>', _mark_more_active, block, count=1)

        header = re.sub(
            r'<(?:a|button)\b[^>]*\bid="nav-menu-[^"]+"[^>]*>.*?</ul>',
            _mark_parent_block,
            header,
            flags=re.DOTALL,
        )

    return text[: header_match.start()] + header + text[header_match.end() :]


def _fix_title_block_and_landmarks(text: str) -> str:
    """Prevent duplicate <h1> elements on custom-hero/page-card pages, ensure all about.html
    content sits inside the single <main> landmark, label #TOC, make Back-to-Top keyboard
    focusable, and hide decorative callout/back-to-top icons from assistive technology."""
    import html as _html

    has_custom_h1 = bool(
        re.search(r'class="[^"]*\b(?:page-card|home-page)\b[^"]*"', text)
    )
    if has_custom_h1:
        text = re.sub(
            r'\n?<header\b[^>]*\bid="title-block-header"[^>]*>.*?</header>\n?',
            "\n",
            text,
            count=1,
            flags=re.DOTALL,
        )
    elif 'class="quarto-about-trestles"' in text:
        # On about.html, Quarto places .about-entity (portrait, H1, links) outside <main>.
        # Wrap .quarto-about-trestles inside <main id="quarto-document-content" tabindex="-1">
        # and convert the inner <main class="content" ...> to <div class="content"> so all
        # main content is inside a single <main> landmark while keeping Quarto's trestles CSS intact.
        text = re.sub(
            r'<header\b([^>]*\bid="title-block-header"[^>]*)>',
            lambda m: m.group(0) if "role=" in m.group(0) else f'<header{m.group(1)} role="none">',
            text,
            count=1,
        )
        if '<main id="quarto-document-content" tabindex="-1" class="about-main-landmark">' not in text:
            text = re.sub(
                r'<div class="quarto-about-trestles">',
                '<main id="quarto-document-content" tabindex="-1" class="about-main-landmark">\n<div class="quarto-about-trestles">',
                text,
                count=1,
            )
            text = re.sub(
                r'<main class="content" id="quarto-document-content"[^>]*>',
                '<div class="content">',
                text,
                count=1,
            )
            text = re.sub(
                r'</main></div>\s*</div>\s*(?=<!-- /main -->)',
                '</div></div>\n</div>\n</main> ',
                text,
                count=1,
            )

    # Label Quarto's table of contents navigation landmark and disambiguate in-page TOC links (WCAG 2.4.4 & 2.5.3).
    toc_match = re.search(r'<nav\b[^>]*\bid="TOC"[^>]*>.*?</nav>', text, re.DOTALL)
    if toc_match:
        toc_html = toc_match.group(0)
        toc_html = re.sub(
            r'<nav\b([^>]*\bid="TOC"[^>]*)>',
            lambda m: m.group(0)
            if ("aria-label=" in m.group(0) or "aria-labelledby=" in m.group(0))
            else f'<nav{m.group(1)} aria-labelledby="toc-title">',
            toc_html,
            count=1,
        )

        def _label_toc_link(lm: re.Match) -> str:
            opening, inner, closing = lm.group(1), lm.group(2), lm.group(3)
            if "aria-label=" in opening:
                return lm.group(0)
            plain = re.sub(r"<[^>]+>", "", inner)
            plain = re.sub(r"\s+", " ", _html.unescape(plain)).strip()
            if not plain:
                return lm.group(0)
            label = _html.escape(f"{plain} (on this page)", quote=True)
            return f'{opening[:-1]} aria-label="{label}">{inner}{closing}'

        toc_html = re.sub(
            r'(<a\b[^>]*\bhref="#[^"]*"[^>]*>)(.*?)(</a>)',
            _label_toc_link,
            toc_html,
            flags=re.DOTALL,
        )
        text = text[: toc_match.start()] + toc_html + text[toc_match.end() :]

    # Make Quarto's Back-to-Top control keyboard-focusable (WCAG 2.1.1) and hide its decorative arrow icon.
    def _fix_btt(bm: re.Match) -> str:
        block = bm.group(0)
        opening_end = block.index(">")
        opening = block[: opening_end + 1]
        rest = block[opening_end + 1 :]
        if "tabindex=" not in opening:
            opening = opening[:-1] + ' tabindex="0">'
        rest = re.sub(
            r'<i\b([^>]*\bclass="[^"]*\bbi\b[^"]*"[^>]*)>',
            lambda im: im.group(0) if "aria-hidden=" in im.group(0) else f'<i{im.group(1)} aria-hidden="true">',
            rest,
        )
        return opening + rest

    text = re.sub(
        r'<a\b[^>]*\bid="quarto-back-to-top"[^>]*>.*?</a>',
        _fix_btt,
        text,
        count=1,
        flags=re.DOTALL,
    )

    # Hide empty decorative callout icons from assistive technology.
    text = re.sub(
        r'<i\b([^>]*\bclass="[^"]*\bcallout-icon\b[^"]*"[^>]*)>',
        lambda im: im.group(0) if "aria-hidden=" in im.group(0) else f'<i{im.group(1)} aria-hidden="true">',
        text,
    )

    return text


def _fix_static_tables(text: str) -> str:
    """Enhance static tables inside .branded-table-scroll with scope='col', aria-label,
    explicit ARIA roles, data-label attributes, and column-count classes for
    accessible container-responsive resizing."""
    import html as _html

    def _strip_tags(fragment: str) -> str:
        plain = re.sub(r"<[^>]+>", "", fragment)
        return re.sub(r"\s+", " ", _html.unescape(plain)).strip()

    def _enhance_wrapper(m: re.Match) -> str:
        block = m.group(0)
        label_match = re.search(r'aria-label="([^"]+)"', block)
        label = label_match.group(1) if label_match else None

        # Extract column header names from <thead>.
        thead_match = re.search(r"<thead\b[^>]*>(.*?)</thead>", block, re.DOTALL)
        headers: list[str] = []
        if thead_match:
            headers = [
                _strip_tags(th_inner)
                for th_inner in re.findall(r"<th\b[^>]*>(.*?)</th>", thead_match.group(1), re.DOTALL)
            ]

        is_wide = len(headers) >= 3

        def _update_table_tag(tm: re.Match) -> str:
            tag = tm.group(0)
            if label and "aria-label=" not in tag:
                tag = tag[:-1] + f' aria-label="{label}">'
            if "role=" not in tag:
                tag = tag[:-1] + ' role="table">'
            if is_wide and "branded-table-wide" not in tag:
                if 'class="' in tag:
                    tag = tag.replace('class="', 'class="branded-table-wide ', 1)
                else:
                    tag = tag[:-1] + ' class="branded-table-wide">'
            return tag

        block = re.sub(r"<table\b[^>]*>", _update_table_tag, block, count=1)

        def _add_thead_semantics(tm: re.Match) -> str:
            thead = tm.group(0)
            thead = re.sub(
                r"<thead\b([^>]*)>",
                lambda em: em.group(0) if "role=" in em.group(0) else f'<thead{em.group(1)} role="rowgroup">',
                thead,
                count=1,
            )
            thead = re.sub(
                r"<tr\b([^>]*)>",
                lambda rm: rm.group(0) if "role=" in rm.group(0) else f'<tr{rm.group(1)} role="row">',
                thead,
            )
            thead = re.sub(
                r"<th\b([^>]*)>",
                lambda thm: (
                    (thm.group(0) if "scope=" in thm.group(0) else f'<th scope="col"{thm.group(1)}>')
                ),
                thead,
            )
            thead = re.sub(
                r"<th\b([^>]*)>",
                lambda thm: thm.group(0) if "role=" in thm.group(0) else f'<th{thm.group(1)} role="columnheader">',
                thead,
            )
            return thead

        block = re.sub(r"<thead\b[^>]*>.*?</thead>", _add_thead_semantics, block, flags=re.DOTALL)

        def _add_tbody_semantics(bm: re.Match) -> str:
            tbody = bm.group(0)
            tbody = re.sub(
                r"<tbody\b([^>]*)>",
                lambda em: em.group(0) if "role=" in em.group(0) else f'<tbody{em.group(1)} role="rowgroup">',
                tbody,
                count=1,
            )

            def _enhance_row(rm: re.Match) -> str:
                row = rm.group(0)
                row = re.sub(
                    r"<tr\b([^>]*)>",
                    lambda trm: trm.group(0) if "role=" in trm.group(0) else f'<tr{trm.group(1)} role="row">',
                    row,
                    count=1,
                )
                col_idx = 0

                def _enhance_cell(cm: re.Match) -> str:
                    nonlocal col_idx
                    tag = cm.group(0)
                    col_label = headers[col_idx] if col_idx < len(headers) else ""
                    col_idx += 1
                    if "role=" not in tag:
                        tag = tag[:-1] + ' role="cell">'
                    if col_label and "data-label=" not in tag:
                        escaped = _html.escape(col_label, quote=True)
                        tag = tag[:-1] + f' data-label="{escaped}">'
                    return tag

                return re.sub(r"<td\b[^>]*>", _enhance_cell, row)

            return re.sub(r"<tr\b[^>]*>.*?</tr>", _enhance_row, tbody, flags=re.DOTALL)

        block = re.sub(r"<tbody\b[^>]*>.*?</tbody>", _add_tbody_semantics, block, flags=re.DOTALL)
        return block

    return re.sub(
        r'<div\b[^>]*\bclass="[^"]*\bbranded-table-scroll\b[^"]*"[^>]*>.*?</table>\s*</div>',
        _enhance_wrapper,
        text,
        flags=re.DOTALL,
    )


def _fix_footer_current(text: str, filename: str) -> str:
    """Mark current page link inside footer navigation with aria-current='page'."""
    footer_match = re.search(r"<footer\b[^>]*>.*?</footer>", text, re.DOTALL)
    if not footer_match:
        return text

    footer = footer_match.group(0)
    pattern = re.compile(r'<a\b([^>]*\bhref="(?:\./)?' + re.escape(filename) + r'"[^>]*)>')

    def _mark(m: re.Match) -> str:
        tag = m.group(0)
        if "aria-current=" not in tag:
            tag = tag[:-1] + ' aria-current="page">'
        return tag

    footer = pattern.sub(_mark, footer, count=1)
    return text[: footer_match.start()] + footer + text[footer_match.end() :]


def fix_file(path: Path) -> bool:
    """Apply static accessibility and navigation cleanup to a rendered HTML file.

    Args:
        path: Path to the HTML file to process.

    Returns:
        ``True`` if the file was modified and written back, ``False`` if no
        changes were needed.

    Raises:
        OSError: If the file cannot be read or written.
    """
    text = path.read_text(encoding="utf-8")
    new_text = _BUTTON_TAG.sub(_fix_button_tag, text)

    # Quarto inserts include-before-body inside main, after the navigation.
    # Move the skip link ahead of the header and make its destination focusable.
    skip_link = re.search(r'<a class="skip-link" href="#quarto-document-content">[^<]*</a>', new_text)
    if skip_link:
        body_open = re.search(r"<body\b[^>]*>", new_text)
        # Only move if not already immediately after <body>.
        if body_open and not new_text[body_open.end() :].lstrip().startswith(skip_link.group(0)):
            new_text = new_text.replace(skip_link.group(0), "", 1)
            new_text = re.sub(
                r"(<body\b[^>]*>)",
                lambda match: match.group(0) + "\n" + skip_link.group(0),
                new_text,
                count=1,
            )
        new_text = re.sub(
            r'<main\b[^>]*\bid="quarto-document-content"[^>]*>',
            lambda match: match.group(0) if "tabindex=" in match.group(0) else match.group(0)[:-1] + ' tabindex="-1">',
            new_text,
            count=1,
        )

    new_text = _fix_header_nav_semantics(new_text, path.name)
    new_text = _fix_title_block_and_landmarks(new_text)
    new_text = _fix_static_tables(new_text)
    new_text = _fix_footer_current(new_text, path.name)

    if new_text != text:
        path.write_text(new_text, encoding="utf-8")
        print(f"Applied accessibility cleanup to {path}", file=sys.stderr)
        return True
    return False


def main() -> int:
    """Process all HTML files in the output directory.

    Returns:
        0 on success, 1 if any file could not be processed due to I/O errors.
    """
    output_dir = (
        sys.argv[1]
        if len(sys.argv) > 1
        else os.environ.get("QUARTO_OUTPUT_DIR", DEFAULT_OUTPUT_DIR)
    )
    output_path = Path(output_dir)
    if not output_path.exists():
        print(f"Output directory {output_path} not found; skipping.", file=sys.stderr)
        return 0
    errors = 0
    for html_file in sorted(output_path.rglob("*.html")):
        try:
            fix_file(html_file)
        except OSError as exc:
            print(f"Warning: could not process {html_file}: {exc}", file=sys.stderr)
            errors += 1
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
