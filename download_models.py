"""Download the recognition and scoring models once, resuming after connection drops."""
import os
import sys
import time

os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

from huggingface_hub import list_repo_files, snapshot_download

# The design document names TrOCR base. Pass microsoft/trocr-small-handwritten for a much smaller recogniser.
MODELS = ["sentence-transformers/all-MiniLM-L6-v2", "cross-encoder/nli-deberta-v3-base",
          "microsoft/trocr-base-handwritten"]
SKIP = ["*.h5", "*.msgpack", "*.ot", "*.onnx", "onnx/*", "openvino/*", "tf_*", "rust_*"]


def main():
    for name in sys.argv[1:] or MODELS:
        for attempt in range(1, 41):
            try:
                # one copy of the weights is enough
                extra = ["pytorch_model.bin"] if "model.safetensors" in list_repo_files(name) else []
                snapshot_download(name, ignore_patterns=SKIP + extra)
                print(f"DONE {name}", flush=True)
                break
            except Exception as error:
                print(f"attempt {attempt} {name}: {type(error).__name__}: {str(error)[:200]}", flush=True)
                time.sleep(10)
        else:
            sys.exit(f"FAILED {name}")


if __name__ == "__main__":
    main()
