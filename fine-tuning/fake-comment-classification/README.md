# Fake Comment Classification with RoBERTa

This project fine-tunes a RoBERTa model to classify comments as fake or genuine using PyTorch and Hugging Face Transformers. Experiment tracking is done with Weights & Biases.

## File Structure
- `data/processed/`: Contains train.csv, val.csv, test.csv
- `src/`: Source code for data prep, model, training, evaluation
- `experiments/`: Saved models and results
- `notebooks/`: Exploratory analysis

## Setup
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Set up Weights & Biases (optional, for experiment tracking):
   ```bash
   wandb login
   ```

## Run Fine-Tuning
To start training:
```bash
bash run.sh
```

## Scripts
- `src/train.py`: Fine-tunes RoBERTa and logs metrics
- `src/evaluate.py`: Evaluates the trained model on the test set

## Customization
- Change hyperparameters in `src/config.py`
- Update data files in `data/processed/`

## Results
Model weights and logs are saved in `experiments/roberta_base_upsampling/`.
