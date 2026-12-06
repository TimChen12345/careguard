"""Tests for selecting the supported real-IMU analysis recordings."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyze_real_imu import (  # noqa: E402
    is_supported_recording_filename,
    label_at,
    load_expanded_ready_manifest,
)


class SupportedRecordingFilenameTests(unittest.TestCase):
    def test_accepts_supported_protocol_files(self) -> None:
        self.assertTrue(is_supported_recording_filename("walking_normal_1.csv"))
        self.assertTrue(
            is_supported_recording_filename(
                "Standing10s_StandToSit2s_Sitting10s_SitToStand2s_Standing10s_1.csv"
            )
        )
        self.assertTrue(
            is_supported_recording_filename(
                "Sitting10s_SitToStand2s_Standing10s_StandToSit2s_Sitting10s_1.csv"
            )
        )

    def test_rejects_files_with_different_protocols(self) -> None:
        self.assertFalse(is_supported_recording_filename("QuietStanding_60s_1.csv"))
        self.assertFalse(
            is_supported_recording_filename("Standing10s_TurnRight2s_Standing10s_1.csv")
        )

    def test_expanded_scope_accepts_only_ready_whole_file_protocols(self) -> None:
        self.assertTrue(
            is_supported_recording_filename("QuietStanding_60s_1.csv", expanded_ready=True)
        )
        self.assertTrue(
            is_supported_recording_filename("StraightWalk_45s_1.csv", expanded_ready=True)
        )
        self.assertTrue(
            is_supported_recording_filename("Walk_10m_1.csv", expanded_ready=True)
        )
        self.assertFalse(
            is_supported_recording_filename("SitToStand_5Reps_1.csv", expanded_ready=True)
        )
        self.assertFalse(
            is_supported_recording_filename(
                "Standing10s_TurnRight2s_Standing10s_1.csv", expanded_ready=True
            )
        )

    def test_expanded_whole_file_labels(self) -> None:
        self.assertEqual(label_at(30.0, "standing"), "STANDING")
        self.assertEqual(label_at(30.0, "walking"), "WALKING")

    def test_manifest_selects_25_ready_recordings(self) -> None:
        manifest = Path(__file__).resolve().parents[1] / "protocol_manifest.csv"
        assignments = load_expanded_ready_manifest(manifest)
        self.assertEqual(len(assignments), 25)
        self.assertEqual(assignments["QuietStanding_60s_1.csv"], "train")
        self.assertNotIn("SitToStand_5Reps_1.csv", assignments)


if __name__ == "__main__":
    unittest.main()
