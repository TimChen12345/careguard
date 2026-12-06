"""Export the current Stage 5 neural-network models as PyTorch checkpoints.

Stage 5 was trained with a dependency-free implementation. This exporter
maps the exact learned weights into an equivalent PyTorch MLP and saves binary
.pth files containing the state dict plus all metadata needed for inference.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import torch

from pytorch_model import TurningStabilityMLP, load_checkpoint


SCRIPT_DIR = Path(__file__).resolve().parent
SOURCE_DIR = SCRIPT_DIR / "stage5_neural_network"
OUTPUT_DIR = SOURCE_DIR / "pytorch_checkpoints"


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def state_dict_from_json(network: dict[str, Any]) -> dict[str, torch.Tensor]:
    return {
        "fc1.weight": torch.tensor(network["w1"], dtype=torch.float32),
        "fc1.bias": torch.tensor(network["b1"], dtype=torch.float32),
        "fc2.weight": torch.tensor([network["w2"]], dtype=torch.float32),
        "fc2.bias": torch.tensor([network["b2"]], dtype=torch.float32),
    }


def export_one(source_path: Path, output_path: Path) -> dict[str, Any]:
    source = read_json(source_path)
    checkpoint = {
        "format": "pytorch_turning_stability_checkpoint",
        "format_version": 1,
        "source_training_backend": "python_standard_library",
        "source_json": str(source_path),
        "model_type": source["model_type"],
        "feature_names": source["feature_names"],
        "classes": source["classes"],
        "hidden_size": source["hidden_size"],
        "epochs": source["epochs"],
        "learning_rate": source["learning_rate"],
        "l2": source["l2"],
        "seed": source["seed"],
        "scaler": source["scaler"],
        "trained_on_trial_ids": source["trained_on_trial_ids"],
        "test_trial_ids": source.get("test_trial_ids", []),
        "training_history": source.get("training_history", []),
        "model_state_dict": state_dict_from_json(source["network"]),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save(checkpoint, output_path)

    # Verify both deserialisation and state-dict compatibility immediately.
    model, loaded = load_checkpoint(output_path)
    if set(model.state_dict()) != set(loaded["model_state_dict"]):
        raise RuntimeError(f"Checkpoint state dict mismatch: {output_path}")
    return {
        "path": str(output_path),
        "source": str(source_path),
        "trial_count": len(checkpoint["trained_on_trial_ids"]),
        "test_trial_ids": checkpoint["test_trial_ids"],
        "size_bytes": output_path.stat().st_size,
    }


def main() -> None:
    if not SOURCE_DIR.exists():
        raise FileNotFoundError(f"Stage 5 directory not found: {SOURCE_DIR}")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    exported = []
    for source_path in sorted((SOURCE_DIR / "fold_models").glob("trial_*_out.json")):
        exported.append(
            export_one(source_path, OUTPUT_DIR / f"{source_path.stem}.pth")
        )
    final_source = SOURCE_DIR / "final_model.json"
    exported.append(export_one(final_source, OUTPUT_DIR / "final_model.pth"))

    manifest = {
        "format": "pytorch_turning_stability_checkpoint_manifest",
        "source_stage": 5,
        "source_directory": str(SOURCE_DIR),
        "checkpoint_directory": str(OUTPUT_DIR),
        "checkpoint_count": len(exported),
        "checkpoints": exported,
        "note": (
            "These .pth files contain the exact Stage 5 learned weights, "
            "exported into an equivalent PyTorch MLP for portable loading."
        ),
    }
    (OUTPUT_DIR / "checkpoint_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
