import csv
import hashlib
import json
import math
import unittest
from augment_existing_turning import DATA, BACKUP, SEED, augment

# Once duration/orientation augmentation is active, the noise-only stage is
# historical and is tested against its preserved snapshot.
if (DATA / 'transform_augmentation.json').exists():
    DATA = BACKUP.parent / 'turning_stability_noise_only'


class AugmentationTests(unittest.TestCase):
    def test_backup_and_signal_invariants(self):
        audit = json.loads((DATA / 'noise_augmentation.json').read_text())
        self.assertEqual(len(audit['trials']), 30)
        self.assertEqual((DATA / 'turning_30day_manifest.csv').read_bytes(),
                         (BACKUP / 'turning_30day_manifest.csv').read_bytes())
        for item in audit['trials']:
            before, after = BACKUP / item['file_name'], DATA / item['file_name']
            self.assertEqual(hashlib.sha256(before.read_bytes()).hexdigest(), item['original_sha256'])
            self.assertEqual(hashlib.sha256(after.read_bytes()).hexdigest(), item['augmented_sha256'])
            with before.open() as f:
                old = list(csv.DictReader(f))
            with after.open() as f:
                new = list(csv.DictReader(f))
            self.assertEqual(len(old), len(new))
            self.assertEqual(list(old[0]), list(new[0]))
            self.assertNotEqual(before.read_bytes(), after.read_bytes())
            for a, b in zip(old, new):
                self.assertEqual(a['elapsed_s'], b['elapsed_s'])
                self.assertEqual(a['counter_ms'], b['counter_ms'])
                self.assertTrue(all(math.isfinite(float(v)) for v in b.values()))
                self.assertAlmostEqual(float(b['a_mag_g']), math.sqrt(sum(float(b[k])**2 for k in ('ax_g','ay_g','az_g'))), places=7)
                self.assertLessEqual(abs(float(b['g_mag_lsb']) - math.sqrt(sum(float(b[k])**2 for k in ('gx_lsb','gy_lsb','gz_lsb')))), 0.5)

    def test_reproducible_and_label_independent(self):
        row = dict(elapsed_s='4', counter_ms='4000', ax_g='0', ay_g='0', az_g='1',
                   gx_lsb='0', gy_lsb='0', gz_lsb='10', a_mag_g='1', g_mag_lsb='10')
        self.assertEqual(augment([row], 0.06103515625, SEED), augment([row], 0.06103515625, SEED))


if __name__ == '__main__':
    unittest.main()
