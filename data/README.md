# COCO caption pool

[`coco_val.txt`](coco_val.txt) provides an optional pool of [COCO captions](https://cocodataset.org/). No calibration or test split is predefined. Choose prompts by hand, sample them at random, or use your own prompts.

For the benchmark, create `calibration.txt` and `test.txt` in this directory using disjoint sets of benign prompts. Use UTF-8 text with one prompt per line. The benchmark adds the trigger automatically.

You can also use [prompt ranges](../docs/CONFIGURATION.md#prompt-ranges) to select captions directly from the pool.
