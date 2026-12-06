import hashlib
import json
import math
import unittest
from transform_existing_turning import DATA, BACKUP, read, rotate, time_map, transform


class TransformTests(unittest.TestCase):
    def test_rotation_preserves_norm(self):
        v = (1., 2., 3.)
        rotated = rotate(v, (0.2, -0.1, 0.25))
        self.assertAlmostEqual(sum(x*x for x in v), sum(x*x for x in rotated))

    def test_time_mapping_preserves_integral(self):
        for duration in (1.6, 4.5):
            start, rate = time_map(3.5, 3.5, 6, 3.5+duration, 12)
            end, _ = time_map(3.5+duration, 3.5, 6, 3.5+duration, 12)
            self.assertAlmostEqual(start, 3.5)
            self.assertAlmostEqual(end, 6)
            self.assertAlmostEqual(rate*duration, 2.5)

    def test_source_and_manifest_consistency(self):
        manifest = read(DATA/'turning_30day_manifest.csv')
        originals = {m['file_name']:m for m in read(BACKUP/'turning_30day_manifest.csv')}
        audit = json.loads((DATA/'transform_augmentation.json').read_text(encoding='utf-8'))
        records = {r['file_name']:r for r in audit['trials']}
        self.assertEqual(len(manifest), 30)
        index = {int(m['day_number']):m for m in read(DATA.parent/'all_indicators_30day_manifest.csv') if m['indicator']=='turning_stability'}
        for m in manifest:
            name = m['file_name']
            old = originals[name]
            record = records[name]
            self.assertEqual(m['label'], old['label'])
            self.assertEqual(m['turn_direction'], old['turn_direction'])
            self.assertEqual(float(m['turning_end_s']), float(index[int(m['day_number'])]['action_end_s']))
            self.assertEqual(hashlib.sha256((BACKUP/name).read_bytes()).hexdigest(), record['original_sha256'])
            self.assertEqual(hashlib.sha256((DATA/name).read_bytes()).hexdigest(), record['augmented_sha256'])
            source = read(BACKUP/name)
            rows = read(DATA/name)
            regenerated, _ = transform(source, old, record['parameters']['seed'])
            self.assertEqual(len(rows), len(source))
            for a,b,c in zip(source,rows,regenerated):
                self.assertEqual(a['elapsed_s'], b['elapsed_s'])
                self.assertEqual(a['counter_ms'], b['counter_ms'])
                self.assertEqual(set(a), set(b))
                self.assertTrue(all(math.isfinite(float(v)) for v in b.values()))
                self.assertTrue(all(float(b[k])==float(c[k]) for k in b))
                self.assertAlmostEqual(float(b['a_mag_g']),math.sqrt(sum(float(b[k])**2 for k in ('ax_g','ay_g','az_g'))),places=7)
                self.assertLessEqual(abs(float(b['g_mag_lsb'])-math.sqrt(sum(float(b[k])**2 for k in ('gx_lsb','gy_lsb','gz_lsb')))),0.5)


if __name__ == '__main__':
    unittest.main()
