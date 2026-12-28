"""Check runtime compatibility without downloading or loading model weights."""
import platform
import sys


def main():
    print("Python:", sys.version.replace("\n", " "))
    print("Platform:", platform.platform())
    import torch
    import torchvision
    import transformers
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
    print("PyTorch:", torch.__version__)
    print("Torchvision:", torchvision.__version__)
    print("Transformers:", transformers.__version__)
    print("CUDA runtime:", torch.version.cuda)
    print("CUDA available:", torch.cuda.is_available())
    if torch.cuda.is_available():
        for index in range(torch.cuda.device_count()):
            props = torch.cuda.get_device_properties(index)
            print(f"GPU {index}: {props.name}, {props.total_memory / 1024**3:.2f} GiB")
    print("Qwen model and processor classes imported successfully.")


if __name__ == "__main__":
    main()
