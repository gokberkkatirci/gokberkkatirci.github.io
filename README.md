# Gökberk Katırcı Personal Website

Static GitHub Pages website for technical articles, publications, professional experience, hobby hardware designs, and public Python projects. Plain HTML, CSS, and JavaScript: no build step, no framework, no external requests.

## Professional Profile

The homepage introduces battery and test-system engineering: low- and high-voltage test systems, wiring harness design, PCB testing, test data acquisition software, and lifetime aging simulations. The hardware, software, and articles are personal projects and are kept apart from these professional fields.

The engineering section summarizes fields of work; the hardware section presents the public repositories of the CAN and isoSPI adapters and of the guitar electronics; the projects section links to public source code. Keep the introduction, engineering section, timeline, English/German/Turkish CV summaries, and search metadata consistent when updating the profile. Employers appear only in "About me" and the CV, by name, job title, and dates: no internal projects, products, customers, or test results. The checker rejects employer names anywhere else.

Every page carries the personal-website note in the footer, and every page that shows the boards carries the hardware disclaimer. What has been built and tested is stated only in the adapter and guitar repositories, not on the website. Do not describe a board as built or tested here, and mark its pictures as renderings.

## Local Preview

```bash
python3 -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/`.

## Structure

- `index.html`: homepage with the impedance explorer, work, hardware, software, articles, publications, and CV
- `blog/`: article index grouped by topic, and one folder per article with its figures
- `projects/`: pages for the software tools, the CAN and isoSPI adapters, and the guitar electronics
- `privacy/`: privacy notice, linked in every footer; update it before adding cookies, analytics, forms, or outside resources
- `Codes/`: public source code and downloadable GUI package
- `css/base.css`: colors for light and dark, type, layout, header, footer
- `css/components.css`: buttons, lists, cards, tables, figures
- `css/home.css` and `css/article.css`: page-specific styles
- `js/main.js`: navigation, theme switch, and section highlighting; `js/impedance.js`: impedance explorer; `js/post.js`: table of contents and citation links
- `scripts/check_site.py`: dependency-free structural and privacy checks

Colors use `light-dark()`: the site follows the system setting until a visitor picks a theme. The impedance explorer is drawn as static SVG first and works as a figure without JavaScript.

After changing a CSS or JavaScript file, raise the version in the `?v=` part of its links on every page, so that browsers load the new file.

## Content Workflow

1. Use an existing published article as the structural reference.
2. Write articles as articles: a short summary first, sections in the order a reader needs them, and links between related articles. No acknowledgments, funding notes, or journal wording.
3. Preserve equations, tables, figures, and citation anchors when importing research material, and check that no raw LaTeX or double-escaped HTML remains visible.
4. Export figures as PNG on a white background with Arial, about 1,900 px wide, and give each an `alt` text, `width`, and `height`.
5. Add the article to `blog/index.html`, `sitemap.xml`, and `feed.xml`, and to `EXPECTED_POST_STRUCTURE` in `scripts/check_site.py`. Update the homepage if the article should appear there.
6. Run the checks and inspect the result at mobile and desktop widths, in both themes.

When JSON-LD metadata changes or a page is added, regenerate the page-specific CSP hashes before running the checks:

```bash
python3 scripts/update_csp.py
```

```bash
python3 scripts/check_site.py
```

## Privacy

Downloadable CVs, office documents, manuscript sources, contact details, private datasets, credentials, CAN databases and bus recordings, build outputs, caches, and local editor configuration must not be committed. Neither may internal information of current or former employers. `.gitignore` excludes these file classes, while the checker rejects them if they appear anywhere in the public tree. The clean EIS GUI source ZIP is the only approved archive.

Inter and KaTeX are versioned, licensed, and served locally. Their release sources and checksums are recorded in `assets/THIRD_PARTY.md`. Public pages use a restrictive CSP and make no runtime requests to font or JavaScript CDNs.

## EIS GUI Package

`Codes/eis-fit-gui-source.zip` must exactly match `Codes/eis-fit-gui/`. The launcher reports missing dependencies but never installs packages implicitly. Rebuild the ZIP after source changes:

```bash
cd Codes
zip -r -FS eis-fit-gui-source.zip eis-fit-gui -x '*/__pycache__/*' '*.pyc'
```

## License

The MIT License in `LICENSE` covers the source code of this repository. The adapter designs have their own licenses in the [adapter repository](https://github.com/gokberkkatirci/CAN-and-isoSPI-Adapter): CERN-OHL-P v2 for the hardware and MIT for the firmware. The guitar boards and their pictures (`assets/images/guitar-electronics*`) come from the [guitar repository](https://github.com/gokberkkatirci/guitar-electronics) and are licensed under CERN-OHL-P v2. Article texts, figures, and photographs are © Gökberk Katırcı, all rights reserved, unless a caption or `assets/THIRD_PARTY.md` says otherwise.
