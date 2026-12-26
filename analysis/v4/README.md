# Regenerate the figures

Use Python with ReportLab 5.0.1, including its bundled Vera typefaces, and the [fixed release](https://github.com/zubin-zhou/SpaceWx-Bench/tree/2ef6385e15325d8a9d5cda5ab8ccbbd6d4d928ec). From the source root run

    python analysis/draw.py PATH_TO_CHECKOUT/experiments

The supplied vector PDFs are ready for pdfLaTeX. The scientific diagrams use the same file names as the typesetting source.

1. atlas.pdf uses the 31 December 2023 and 1 January 2024 D6 reports for the 2 January target. The schematic illustrates the two uses of a file.
2. backup.pdf reads atlas/archive/common.csv and findings/links.csv.
3. inputs.pdf reads findings/contrasts.csv and findings/solar_hac.csv.
4. flare.pdf uses unified/matrix/out/pairs.csv, unified/time/out/summary.csv, findings/matched.csv and findings/costs.csv.

Run python analysis/tools/benchmark.py tables --out tables in the release to assemble Table 3 from its 102 source cells. See [the study guide](https://github.com/zubin-zhou/SpaceWx-Bench/tree/2ef6385e15325d8a9d5cda5ab8ccbbd6d4d928ec/experiments/findings).
