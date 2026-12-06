# Real IMU models

This folder contains the English model implementations used by
`../analyze_real_imu.py`:

- `neural_network_model.py`: NumPy two-hidden-layer multilayer perceptron.
- `random_forest_model.py`: NumPy bootstrap random forest with Gini splits.
- `analysis_results/`: generated predictions, evaluation metrics, confusion
  matrices, movement metrics, and detected inactivity periods.

The models use the same 2-second feature windows and the same file-level
train/validation/test split. The raw recordings remain in `../imu_logs/`.
