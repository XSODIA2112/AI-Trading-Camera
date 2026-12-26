import os

MAX_IMAGE_BYTES = max(1, int(os.getenv("MAX_IMAGE_BYTES", "5000000")))
