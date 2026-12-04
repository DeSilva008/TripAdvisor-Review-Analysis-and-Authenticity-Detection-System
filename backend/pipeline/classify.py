import argparse
import os
from pathlib import Path
from typing import Callable, Optional

import pandas as pd
from transformers import pipeline

REVIEW_CLASSIFIER_NAME = os.getenv(
    "REVIEW_AUTHENTICITY_MODEL",
    os.getenv("FAKE_REVIEW_ZERO_SHOT_MODEL", "roberta-large-mnli"),
)
REVIEW_CLASSIFIER_THRESHOLD = float(os.getenv("FAKE_REVIEW_THRESHOLD", "0.592"))
REVIEW_CLASSIFIER_DIR = (
    Path(__file__).resolve().parents[2]
    / "fine-tuning"
    / "fake-comment-classification"
    / "experiments"
    / "roberta-base-upsampling"
)


def emit(message: str, progress_callback: Optional[Callable[[str], None]] = None):
    if progress_callback:
        progress_callback(message)
    else:
        print(message)


def resolve_classifier_source() -> tuple[str, str]:
    model_dir = os.getenv("FAKE_REVIEW_MODEL_DIR", str(REVIEW_CLASSIFIER_DIR))
    config_path = Path(model_dir) / "config.json"
    if config_path.exists():
        return ("text-classification", model_dir)
    return ("zero-shot-classification", REVIEW_CLASSIFIER_NAME)


def build_review_classifier():
    task, model_name = resolve_classifier_source()
    if task == "text-classification":
        return task, model_name, pipeline(
            task,
            model=model_name,
            tokenizer=model_name,
            truncation=True,
            max_length=256,
        )
    return task, model_name, pipeline(task, model=model_name)


def score_review_authenticity(
    texts: list[str],
    progress_callback: Optional[Callable[[str], None]] = None,
):
    task, model_name, clf = build_review_classifier()
    emit("Review authenticity classifier ready.", progress_callback)

    results = []
    if task == "text-classification":
        raw = clf(texts, batch_size=16)
        for item in raw:
            label = str(item["label"]).lower()
            score = float(item["score"])
            authenticity_risk_score = score if label.endswith("1") or "fake" in label else 1 - score
            is_fake = authenticity_risk_score >= REVIEW_CLASSIFIER_THRESHOLD
            results.append({
                "fake_label": "fake" if is_fake else "genuine",
                "spam_score": round(authenticity_risk_score, 4),
                "is_fake": is_fake,
                "classifier_model": "review_authenticity_classifier",
            })
        return results

    for text in texts:
        response = clf(
            text,
            candidate_labels=["genuine review", "fake review"],
            hypothesis_template="This hotel review is a {}.",
            multi_label=False,
        )
        scores = dict(zip(response["labels"], response["scores"]))
        authenticity_risk_score = float(scores.get("fake review", 0.0))
        is_fake = authenticity_risk_score >= REVIEW_CLASSIFIER_THRESHOLD
        results.append({
            "fake_label": "fake" if is_fake else "genuine",
            "spam_score": round(authenticity_risk_score, 4),
            "is_fake": is_fake,
            "classifier_model": "review_authenticity_classifier",
        })
    return results


def main(csv_path: str,
         output_path: Optional[str] = None,
         progress_callback: Optional[Callable[[str], None]] = None):
    output_path = output_path or csv_path
    df = pd.read_csv(csv_path)
    if "text" not in df.columns:
        raise RuntimeError("Expected a 'text' column in the parsed reviews CSV.")

    texts = df["text"].fillna("").astype(str).tolist()
    emit(f"Screening {len(texts)} reviews for authenticity risk.", progress_callback)
    predictions = score_review_authenticity(texts, progress_callback)

    pred_df = pd.DataFrame(predictions)
    for column in pred_df.columns:
        df[column] = pred_df[column]

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output, index=False, encoding="utf-8")
    flagged = int(df["is_fake"].fillna(False).sum())
    emit(f"Flagged {flagged} reviews for additional authenticity review.", progress_callback)
    emit(f"Saved classified reviews to {output}", progress_callback)
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("--output")
    args = parser.parse_args()
    main(args.csv_path, output_path=args.output)