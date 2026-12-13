# Optional image metrics

The default MSE comparison needs no weights in this directory. For the optional metrics, place complete local model files in the following directories.

| Metric | Directory relative to the repository root |
| --- | --- |
| CLIP or UAS | `Pretrained_models/clip-vit-large-patch14/` |
| DINO | `Pretrained_models/dinov2-base/` |

Include the model and processor configurations with the weights. The LPIPS library manages its AlexNet weights separately. See [Scores and decisions](../docs/CONFIGURATION.md#scores-and-decisions) for how the metrics are used.
