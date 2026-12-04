import torch
from torch.utils.data import DataLoader
from pathlib import Path
from transformers import RobertaForSequenceClassification
from src.config import BATCH_SIZE, TEST_PATH
from src.data_prep import load_data
from src.dataset import CommentDataset
from src.model import get_tokenizer


def evaluate():
    test_df = load_data(TEST_PATH)
    tokenizer = get_tokenizer()
    test_dataset = CommentDataset(test_df, tokenizer=tokenizer)
    test_loader = DataLoader(test_dataset, batch_size=BATCH_SIZE)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_dir = Path(__file__).resolve().parents[1] / "experiments" / "roberta-base-upsampling"
    model = RobertaForSequenceClassification.from_pretrained(model_dir).to(device)
    model.eval()
    correct = 0
    total = 0
    for batch in test_loader:
        batch = {k: v.to(device) for k, v in batch.items()}
        with torch.no_grad():
            outputs = model(**batch)
            preds = torch.argmax(outputs.logits, dim=1)
            correct += (preds == batch["labels"]).sum().item()
            total += batch["labels"].size(0)
    acc = correct / total
    print(f"Test Accuracy: {acc:.4f}")

if __name__ == "__main__":
    evaluate()
