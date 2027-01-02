# Carlos C. Goller — Personal Website

Source for the personal academic website of Carlos C. Goller, built with [Quarto](https://quarto.org/) and published with GitHub Pages.

**Live site:** <https://ccgoller.github.io/ccg/>

## Contents

| Path | Purpose |
| --- | --- |
| `*.qmd` | Site pages (home, about, research, publications, teaching, courses, mentoring, CV, contact, accessibility) |
| `_quarto.yml` | Site, navigation, and build configuration |
| `styles.css` | Site-wide theme, layout, and print styles |
| `works.bib`, `mentoring.bib` | Bibliographies that drive the publications, mentoring, and CV pages |
| `cv-bib.lua` | Pandoc filter that builds CV publication lists and mentoring counts |
| `fix-aria.py` | Post-render accessibility cleanup |
| `skip-link.html`, `aria-fix.html`, `nav-enhance.html`, `reader-mode.html` | Injected HTML for the skip link, ARIA fixes, navigation, and reader mode |
| `assets/` | Images and vendored DataTables/jQuery |

## Local development

Prerequisites: [Quarto](https://quarto.org/docs/get-started/) and Python 3 (for `fix-aria.py`).

```bash
quarto preview   # live-reloading local preview
quarto render    # full build into _site/
```

`_site/` and `.quarto/` are build output and are not tracked in Git.

## Deployment

`.github/workflows/deploy-pages.yml` renders the site and deploys `_site/` to GitHub Pages on every push to `main`. In **Settings → Pages**, set **Source** to **GitHub Actions**.

## Updating content

- **Publications and mentoring:** edit `works.bib` and `mentoring.bib`. The CV (`cv.qmd`) generates its publication lists and mentoring counts from these files via `cv-bib.lua`, so avoid editing citations by hand.
- **Impact statement:** edit `impact-statement.qmd`; the highlight panel and headline numbers at the top of `cv.qmd` are a hand-maintained summary, so update both together.
- **CV export:** use the “Print or save as PDF” button or the browser print dialog; the page has a dedicated print stylesheet.

## Accessibility

The site aims for accessible, keyboard-friendly navigation, but this is an ongoing effort and not a certification of WCAG compliance. See the published [accessibility statement](https://ccgoller.github.io/ccg/accessibility.html).

After `quarto render`, check each page at 320px, tablet, and desktop widths, and verify:

- The first <kbd>Tab</kbd> reaches “Skip to main content”, and <kbd>Enter</kbd> focuses the main landmark.
- Focus stays visible on navigation, search, reader mode, and table controls.
- The mobile menu, table sorting, search, filters, and citation downloads work.
- Enlarged text, reduced motion, table headings, and chart descriptions work with screen readers.

Notes:

- `fix-aria.py` runs after rendering to fix the navigation button role and move the skip link before navigation.
- Publications and mentoring tables load the vendored jQuery before DataTables; both are required for search and pagination. Basic sorting and filters still work if DataTables fails to load, and bibliography downloads work without JavaScript.

## License

Released under the MIT License; see [LICENSE](LICENSE).
