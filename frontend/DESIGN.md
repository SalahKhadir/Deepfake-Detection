# MédiaTrace design

MédiaTrace is a French-language inspection workspace for images and video. The visual hierarchy follows the analysis: select a file, inspect the preview, read the classification, and examine the sampled timestamps.

**Dial** · ENERGY 1 / RHYTHM 2 / MOTION 1

| Decision                                              | Purpose                                                                                                                                                                                                |
| ----------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Charcoal canvas, dark media stage, off-white text     | A dark surround recedes behind the source media and reduces glare during inspection.                                                                                                                   |
| Teal accent, muted coral warning                      | Teal identifies the analysis action, selected controls, and the Real score. Coral identifies Fake scores and warnings. Text names the state or class in every case.                                    |
| System sans serif with tabular numerals               | French copy remains readable without a font download. Percentages, durations, and timestamps align for comparison.                                                                                     |
| Compact page title and roomy media stage              | The upload control is visible early, and the selected media has the largest continuous surface.                                                                                                        |
| One bordered input surface and an open results column | The dashed target identifies where to drop a file. Rules group the model readout and sampled frames without giving every metric a box.                                                                 |
| Brand mark, media icons, and status dot               | The existing scan-line mark identifies the product. Media icons distinguish input modes, and the status dot reflects the readiness response.                                                           |
| Straight score tracks on a shared 0–100% scale        | A reader can compare Real and Fake scores and read exact values without estimating bar lengths. The repeated tracks tie each frame to the summary.                                                     |
| Editorial methodology                                 | Two ordered process rows describe the inference paths. The model and limitations read as reference material beneath them.                                                                              |
| Visible focus, active styles, and static loading text | Controls give immediate feedback with no sustained motion. The loading state keeps its space and announces progress through a live region.                                                             |
| Adaptive layout and reserved preview dimensions       | Phone layouts stack the input and result, tablet layouts keep compact controls, and wide layouts show both together. A reserved 16:9 stage fits images and video without changing their aspect ratios. |
