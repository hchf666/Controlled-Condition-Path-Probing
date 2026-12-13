# PNRG project page

An English and Chinese companion to [PNRG on arXiv](https://arxiv.org/abs/2612.01062).

Open [index.html](index.html) in a browser from your local copy of the repository. The interactive figures and examples run in the browser with JavaScript. No model download, Python environment or build step is required.

To publish on [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site), go to **Settings → Pages**, choose **Deploy from a branch**, select the branch containing the site and set the source folder to **/docs**. Keep the relative paths intact. The website reads its images, fonts and data from the [assets](assets/) folder in this directory.

## Explore the paper

- **Method** shows the three model calls and the separate offline calibration path. Change the example, replay the sequence, select a step or expand the diagram.
- **Examples** lets you drag a divider between the prompt and null reconstructions. Changing the grid in the mosaic preview only resizes the displayed reference image. The published reconstructions stay fixed.
- **Results** includes the main benchmark, additional backbones, and runtime. The CSV action exports the current table and filters.
- **Analysis** covers internal scores, visual anchors, adaptive attacks and six ablations. Switch metrics or select tested settings on each chart. The two calibration-size regions use different sampling protocols.
- **Citation** provides the BibTeX entry.

Use the waveform button in the top bar to switch motion on or off. The page also honors the system setting for reduced motion. Language, theme and motion preferences are stored locally when the browser allows it.

On wide screens, enable **Linked zoom** in Examples to inspect one area across all three images. In Analysis, hover over or tap a point to read its values. With the scatter plot focused, use the arrow keys to inspect samples. The benchmark highlights the active row and column. White and dark cube icons distinguish white-box and black-box access.

## Sources and precision

The project page follows [arXiv v1](https://arxiv.org/html/2612.01062v1). It presents published observations and does not run a diffusion model.

| Resource | Source |
| --- | --- |
| `assets/site-data.js` | Tables 1, 2, 3 and 5 and Figure 5. Missing AUROC values represent binary decisions. |
| `assets/scatter.js` | The authors' 3,000 paired observations for Figures 3 and 7. Coordinates are log10 scores with six decimals. Each setting has 500 benign and 500 trigger-bearing prompts. |
| `assets/adaptive.js` | Figure 6. Coordinates were read from the vector plots. Panel b does not report FID. |
| `assets/ablations.js` | Figures 10–15. Coordinates were read from each vector plot. The calibration-size study averages 200 subsets at 5, 10 and 20 prompts and uses the first n prompts in fixed order for n ≥ 30. |
| `assets/overview/`, `assets/pairs/` | Individual image samples extracted from Figures 2 and 8. The page redraws the diagrams, connectors, labels, and plots. |

The two CLIP comparisons use different inputs. Table 5 scores the reference image against a prompt. The metric ablation compares two reconstructed images.

## Files

`index.html` contains the page content and publication metadata. `app.js` handles language, theme, examples and citation controls. `diagram.js` draws the method. `charts.js` renders the tables and plots. `field.js` draws the decorative background. The local Inter font is accompanied by its license in `assets/Inter-LICENSE.txt`.
