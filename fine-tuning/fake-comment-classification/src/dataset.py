import torch
from torch.utils.data import Dataset
from transformers import RobertaTokenizer
from src.config import MODEL_NAME, MAX_LENGTH

class CommentDataset(Dataset):
    def __init__(self, df, tokenizer=None):
        self.texts = df["comments"].tolist()
        self.labels = df["label"].map({"genuine": 0, "fake": 1}).tolist()
        self.tokenizer = tokenizer or RobertaTokenizer.from_pretrained(MODEL_NAME)

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, idx):
        text = self.texts[idx]
        label = self.labels[idx]
        encoding = self.tokenizer(
            text,
            truncation=True,
            padding="max_length",
            max_length=MAX_LENGTH,
            return_tensors="pt"
        )
        item = {key: val.squeeze(0) for key, val in encoding.items()}
        item["labels"] = torch.tensor(label, dtype=torch.long)
        return item
