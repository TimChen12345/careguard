import csv
import tempfile
import unittest
from pathlib import Path
from evaluate_day_split import audit_groups


class IsolationTests(unittest.TestCase):
    def check(self, same_group=False, duplicate=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'a.csv').write_text('one')
            (root / 'b.csv').write_text('one' if duplicate else 'two')
            rows = [dict(day_number=1, file_name='a.csv', group_id='a', base_source_sha256='shared'),
                    dict(day_number=2, file_name='b.csv', group_id='a' if same_group else 'b', base_source_sha256='shared')]
            with (root / 'turning_30day_manifest.csv').open('w', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            return audit_groups(root, [dict(day_number=1, split='train'), dict(day_number=2, split='test')])

    def test_family_leak_rejected(self):
        with self.assertRaisesRegex(ValueError, 'family crosses'):
            self.check(same_group=True)

    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            self.check(duplicate=True)

    def test_shared_base_disclosed(self):
        audit = self.check()
        self.assertEqual(audit['unique_base_sources'], 1)
        self.assertFalse(audit['independent_source_validation'])


if __name__ == '__main__':
    unittest.main()
