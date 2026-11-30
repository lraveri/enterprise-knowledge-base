---
name: latex
description: Create, edit, structure, build, and troubleshoot LaTeX projects that must produce a PDF as the final output. Use when working with `.tex` files, shared preambles, bibliography or asset files, when setting up a LaTeX project from scratch, when creating a `Makefile` for PDF compilation, or when diagnosing why a LaTeX source does not generate the expected PDF artifact.
---

# Working with LaTeX

## Overview

Use this skill for generic LaTeX work where the expected deliverable is always a PDF.
When the project is incomplete, define a clean folder structure, create a `Makefile`, compile, and verify the final PDF artifact.

## Recommended Project Structure

When the repository does not already define a structure, prefer:

- `main.tex` or another single root file such as `theory.tex`, `thesis.tex`, or `slides.tex`
- `src/` for shared files such as `preamble.tex`, `commands.tex`, or custom `*.sty`
- `sections/` for split content files included from the root file
- `assets/` for images and static resources
- `bibliography/` for `.bib` files when needed
- `build/` for intermediate compilation output
- `output/` for final PDF deliverables

Treat `build/` and `output/` as generated directories.

## Creating the Build Flow

Do not assume a `Makefile` already exists.
If the project does not define one, create it so the PDF build is repeatable.
Use `make pdf` as the preferred project-level command for generating the PDF.

`make pdf` is not a built-in standard of `make`.
`pdf` is a custom target defined inside the `Makefile`, so the skill should create that target explicitly when setting up a project from scratch.

Prefer a structure like this:

```make
ROOT ?= main
BUILD_DIR := build
OUTPUT_DIR := output
PDF := $(BUILD_DIR)/$(ROOT).pdf
FINAL_PDF := $(OUTPUT_DIR)/$(ROOT).pdf

.PHONY: pdf export clean

pdf: $(PDF) export

$(PDF): $(ROOT).tex
	mkdir -p $(BUILD_DIR)
	tectonic --synctex --keep-logs --outdir $(BUILD_DIR) $(ROOT).tex

export: $(PDF)
	mkdir -p $(OUTPUT_DIR)
	cp $(PDF) $(FINAL_PDF)

clean:
	rm -rf $(BUILD_DIR)
```

Adapt dependencies when the root file also relies on shared files such as `src/preamble.tex`, `src/commands.tex`, `bibliography/references.bib`, or generated assets.

## Version Control and Gitignore

Treat LaTeX build artifacts as generated files.
Keep the source files in version control and ignore everything that can be reproduced from the sources, except the final PDF deliverable when the project is meant to store released PDFs in the repository.

When defining a project from scratch, prefer tracking:

- `*.tex`
- `*.sty`
- `*.bib`
- image and asset source files
- `Makefile`
- `README.md`
- the final PDF in `output/`

Prefer ignoring:

- `build/`
- `*.aux`
- `*.log`
- `*.out`
- `*.toc`
- `*.fls`
- `*.fdb_latexmk`
- `*.synctex.gz`
- `*.xdv`
- `*.nav`
- `*.snm`
- `*.vrb`
- temporary bibliography files such as `*.bbl`, `*.blg`, `*.bcf`, `*.run.xml`

If the repository tracks only the final deliverable PDF, keep `output/` versioned and ignore the intermediate build directory.

A good default `.gitignore` for a new project is:

```gitignore
build/

*.aux
*.log
*.out
*.toc
*.fls
*.fdb_latexmk
*.synctex.gz
*.xdv
*.nav
*.snm
*.vrb
*.bbl
*.blg
*.bcf
*.run.xml
```

## Preferred Build Order

1. If a repository already documents a build command, use it.
2. If a repository has no build entrypoint, create a `Makefile` with a `pdf` target so the final command is `make pdf`.
3. Prefer `tectonic` for a simple and reproducible PDF build when the project does not require another engine.
4. When using `tectonic`, run the build command outside the sandbox rather than trying the sandbox first, because this environment can fail with runtime panics such as `system-configuration ... Attempted to create a NULL object` or related `reqwest` event-loop panics that are not caused by the LaTeX source.
5. Use `latexmk`, `pdflatex`, `xelatex`, or `lualatex` only when the project needs that specific engine or already standardizes on it.

## Editing Rules

- Preserve the repository's existing structure and naming.
- Keep shared style and macro definitions in shared files when the project already does that.
- Do not duplicate preambles or commands across lesson or chapter files unless the project already follows that pattern.
- Prefer small, local edits over broad restructuring.
- When creating new content, keep source files separated by purpose if the project already distinguishes theory, exercises, chapters, appendices, or handouts.
- When creating a project from scratch, keep one clear root `.tex` file and move reusable pieces into `src/` or `sections/`.

## Build Verification

After each meaningful change:

1. Run the relevant build command.
   Prefer `make pdf` when the project follows the recommended structure.
2. Confirm where the generated PDF was written.
3. Verify both the intermediate PDF in `build/` and the final PDF in `output/` when the project uses this two-step layout.
4. Report both:
   - the build command used
   - the output path that was produced

## Troubleshooting

When the PDF build fails:

1. Read the first concrete LaTeX error, not only the final failure line.
2. Check for:
   - missing included files
   - wrong relative paths
   - missing packages or unsupported engine assumptions
   - malformed environments or unmatched braces
   - references to images, bibliography, or macros that do not exist
   - a `Makefile` that points to the wrong root file or wrong output directory
3. If `tectonic` was run in sandbox and hit one of these runtime panics, stop treating it as a source-level build failure and rerun the build command outside the sandbox before changing source files.
4. Fix the narrowest real cause first.
5. Re-run the same build command after each fix.
6. If the repository uses an output directory, confirm the PDF was regenerated and not left stale from an older run.

## Output Conventions

- Always treat the PDF as the required final artifact.
- Prefer repository-defined PDF names and export locations when they already exist.
- When defining a project from scratch, prefer `build/` for compiler output and `output/` for the final delivered PDF.
- If both an intermediate build PDF and a final exported PDF exist, treat the PDF in `output/` as the delivery target unless the user says otherwise.

## Typical Triggers

- "Create a new LaTeX project and make sure it outputs a PDF."
- "Fix this `.tex` build error."
- "Set up the folder structure and `Makefile` for this LaTeX repo."
- "Why does this LaTeX source not generate the final PDF?"
- "Convert this LaTeX project into a clean PDF deliverable."
