# Configuration file for fake comment classification

MODEL_NAME = "roberta-base"
MAX_LENGTH = 128
BATCH_SIZE = 16
EPOCHS = 3
LEARNING_RATE = 2e-5
RANDOM_SEED = 42

# Paths
TRAIN_PATH = "../data/processed/train.csv"
VAL_PATH = "../data/processed/val.csv"
TEST_PATH = "../data/processed/test.csv"

# Experiment tracking
WANDB_PROJECT = "fake-comment-classification"
WANDB_RUN_NAME = "roberta-base-upsampling"
