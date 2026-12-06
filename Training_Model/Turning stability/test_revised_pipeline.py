"""Regression checks for feature selection, timestamp handling and resume."""
import tempfile
import unittest
from pathlib import Path
import torch
from revised_pipeline import FEATURES, prepare, train_nn
from extract_turning_features import feature_row


class RevisedTests(unittest.TestCase):
    def test_inputs(self):
        rows, audit = prepare()
        self.assertEqual(len(rows), 5)
        self.assertEqual(sum(r['label']=='stable' for r in rows), 2)
        self.assertFalse({'sample_count','sample_rate_hz','acceleration_dynamic_rms_g'} & set(FEATURES))
        self.assertEqual(sum(r['status']=='excluded_unverified_gyro_scale' for r in audit), 3)
        self.assertTrue(all(r['status']!='confirmed_full_trial' for r in audit))

    def test_duplicate_timestamp_rejected(self):
        row = dict(time_s=0.,gx_dps=1.,gy_dps=1.,gz_dps=1.,ax_g=0.,ay_g=0.,az_g=1.,g_mag_dps=1.732,a_mag_g=1.)
        with self.assertRaisesRegex(ValueError,'strictly increasing'):
            feature_row(dict(trial_id='test',label='stable',source_format='samples_csv',sample_rate_hz=30),[row,row])

    def test_exact_resume_and_context_guard(self):
        x = [[float(i+j)/10 for j in range(len(FEATURES))] for i in range(4)]
        context = dict(data_sha256='test',train_ids=['a','b','c','d'])
        with tempfile.TemporaryDirectory() as tmp:
            uninterrupted, _, _ = train_nn(x,[0,0,1,1],context,Path(tmp)/'full.pth',epochs=20)
            partial = Path(tmp)/'partial.pth'
            train_nn(x,[0,0,1,1],context,partial,epochs=10)
            resumed, _, _ = train_nn(x,[0,0,1,1],context,partial,epochs=20,resume=True)
            for name,value in uninterrupted.state_dict().items():
                self.assertTrue(torch.equal(value,resumed.state_dict()[name]))
            with self.assertRaisesRegex(ValueError,'mismatch'):
                train_nn(x,[0,0,1,1],{},partial,epochs=30,resume=True)


if __name__=='__main__':
    torch.set_num_threads(1)
    unittest.main()
