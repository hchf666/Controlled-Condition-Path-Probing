# Environment

## Inference

Install a matching PyTorch and torchvision pair for your hardware, then install the [runtime dependencies](../requirements.txt) from the repository root.

```bash
python -m pip install -r requirements.txt
```

Supply the [model weights](CONFIGURATION.md#model-assets) and [choose your prompts](CONFIGURATION.md#prompt-partitions). The default MSE calculation uses `lpips.im2tensor` for image conversion, so the `lpips` package is required even when LPIPS scoring is disabled.

## Clip Skip

For a fresh environment that supports both guidance and Clip Skip, install a matching PyTorch and torchvision pair first, then run this command from the repository root.

```bash
python -m pip install -r requirements.txt "diffusers==0.36.0" "transformers==4.57.3" "accelerate==1.12.0"
```

This combination passed a small CPU inference test in both modes. With Diffusers 0.41.0 and Transformers 5.20.0, the SD v1.4 Clip Skip pipeline raised an error when accessing `CLIPTextModel.text_model`. Use the versions above if you encounter that error.

## CPU tests

The lightweight tests require NumPy, PyYAML and Pillow. They run without model weights or a GPU.

```bash
python -m pip install numpy PyYAML Pillow
python -m unittest discover -s tests -v
```

## Reference environment

The following versions were recorded in the development environment. The exact commit of the Diffusers development build is unknown. The requirements file leaves versions unpinned.

| Package | Version |
| --- | --- |
| Python | 3.10.19 |
| torch | 2.7.1+cu118 |
| torchvision | 0.22.1+cu118 |
| lpips | 0.1.4 |
| numpy | 2.1.2 |
| Pillow | 11.3.0 |
| PyYAML | 6.0.3 |
| diffusers | 0.36.0.dev0 |
| transformers | 4.57.3 |
| accelerate | 1.12.0 |
| safetensors | 0.7.0 |
| tqdm | 4.67.1 |
| sentencepiece | 0.2.1 |
| protobuf | 6.33.2 |
| matplotlib | 3.10.8 |
| seaborn | 0.13.2 |
