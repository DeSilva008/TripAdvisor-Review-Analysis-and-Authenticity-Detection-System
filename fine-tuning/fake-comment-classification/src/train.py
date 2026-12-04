import torch
from torch.utils.data import DataLoader
from pathlib import Path
from transformers import AdamW, get_linear_schedule_with_warmup
import wandb
from src.config import BATCH_SIZE, EPOCHS, LEARNING_RATE, WANDB_PROJECT, WANDB_RUN_NAME, RANDOM_SEED
from src.data_prep import get_datasets
from src.dataset import CommentDataset
from src.model import get_model, get_tokenizer


def set_seed(seed):
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


def train():
    set_seed(RANDOM_SEED)
    wandb.init(project=WANDB_PROJECT, name=WANDB_RUN_NAME)

    train_df, val_df, _ = get_datasets()
    tokenizer = get_tokenizer()
    train_dataset = CommentDataset(train_df, tokenizer=tokenizer)
    val_dataset = CommentDataset(val_df, tokenizer=tokenizer)

    train_loader = DataLoader(train_dataset, batch_size=BATCH_SIZE, shuffle=True)
    val_loader = DataLoader(val_dataset, batch_size=BATCH_SIZE)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = get_model().to(device)
    optimizer = AdamW(model.parameters(), lr=LEARNING_RATE)
    total_steps = len(train_loader) * EPOCHS
    scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=0, num_training_steps=total_steps)

    for epoch in range(EPOCHS):
        model.train()
        total_loss = 0
        for batch in train_loader:
            optimizer.zero_grad()
            batch = {k: v.to(device) for k, v in batch.items()}
            outputs = model(**batch)
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            scheduler.step()
            total_loss += loss.item()
        avg_train_loss = total_loss / len(train_loader)
        wandb.log({"train_loss": avg_train_loss, "epoch": epoch})

        # Validation
        model.eval()
        val_loss = 0
        correct = 0
        total = 0
        with torch.no_grad():
            for batch in val_loader:
                batch = {k: v.to(device) for k, v in batch.items()}
                outputs = model(**batch)
                loss = outputs.loss
                val_loss += loss.item()
                preds = torch.argmax(outputs.logits, dim=1)
                correct += (preds == batch["labels"]).sum().item()
                total += batch["labels"].size(0)
        avg_val_loss = val_loss / len(val_loader)
        val_acc = correct / total
        wandb.log({"val_loss": avg_val_loss, "val_acc": val_acc, "epoch": epoch})
        print(f"Epoch {epoch+1}/{EPOCHS} | Train Loss: {avg_train_loss:.4f} | Val Loss: {avg_val_loss:.4f} | Val Acc: {val_acc:.4f}")

    output_dir = Path(__file__).resolve().parents[1] / "experiments" / WANDB_RUN_NAME
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(output_dir)
    tokenizer.save_pretrained(output_dir)
    wandb.finish()
    print(f"Saved model to {output_dir}")

if __name__ == "__main__":
    train()
