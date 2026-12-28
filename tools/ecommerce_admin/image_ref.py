"""Resolve the same immutable service image for CI and Helm."""
from pathlib import Path
import re

import yaml


def image_ref(root):
    sample = yaml.safe_load((root / "samples/ecommerce-ops-zh-cn/sample.yaml").read_bytes())
    chart = yaml.safe_load((root / "deploy/charts/bkn-commerce-admin/values.yaml").read_bytes())
    service, = (s for s in sample["spec"]["services"] if s["name"] == "commerce-admin")
    digest = service["image"]["digest"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Expected a pinned commerce-admin SHA-256 digest")
    if digest != chart["image"]["digest"]:
        raise ValueError("Sample and Helm chart reference different commerce-admin images")
    registry = chart["image"]["registry"]
    if registry != "swr.cn-east-3.myhuaweicloud.com/openbkn-ai" or service["image"]["repository"] != "ecommerce-admin":
        raise ValueError("Unexpected commerce-admin image repository")
    return f"{registry}/ecommerce-admin@{digest}"


if __name__ == "__main__":
    print(image_ref(Path(__file__).resolve().parents[2]))
