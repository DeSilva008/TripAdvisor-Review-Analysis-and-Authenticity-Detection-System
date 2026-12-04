from transformers import RobertaForSequenceClassification, RobertaTokenizer
from src.config import MODEL_NAME

def get_model():
    model = RobertaForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2)
    return model


def get_tokenizer():
    return RobertaTokenizer.from_pretrained(MODEL_NAME)
