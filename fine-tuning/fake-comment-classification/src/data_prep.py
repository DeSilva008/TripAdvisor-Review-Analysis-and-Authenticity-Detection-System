import pandas as pd
from sklearn.utils import resample
from src.config import TRAIN_PATH, VAL_PATH, TEST_PATH, RANDOM_SEED

# Load CSVs
def load_data(path):
    df = pd.read_csv(path)
    return df

# Upsample minority class (if needed)
def upsample_minority(df, label_col="label"):
    majority = df[df[label_col] == "genuine"]
    minority = df[df[label_col] == "fake"]
    if len(minority) == 0 or len(majority) == 0:
        return df
    minority_upsampled = resample(minority, 
                                  replace=True, 
                                  n_samples=len(majority), 
                                  random_state=RANDOM_SEED)
    upsampled = pd.concat([majority, minority_upsampled])
    return upsampled.sample(frac=1, random_state=RANDOM_SEED).reset_index(drop=True)

# Prepare train/val/test DataFrames
def get_datasets():
    train_df = load_data(TRAIN_PATH)
    val_df = load_data(VAL_PATH)
    test_df = load_data(TEST_PATH)
    train_df = upsample_minority(train_df, label_col="label")
    return train_df, val_df, test_df
