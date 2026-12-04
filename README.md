# TripAdvisor Review Analysis & Authenticity Detection System

An AI-powered hotel review analysis system that processes TripAdvisor reviews, identifies potentially fake reviews, extracts aspect-based insights, and generates summarized user experiences using Large Language Models (LLMs).

## Overview

Online hotel reviews can contain misleading or inauthentic content, making it difficult for travellers to understand genuine customer experiences.

This project addresses that problem through an end-to-end pipeline that collects TripAdvisor reviews, evaluates their authenticity using a fine-tuned RoBERTa model, extracts relevant review insights, and generates concise summaries using LLMs.

Users can submit a TripAdvisor hotel URL through the web application and receive an analysis of the available reviews.

## Application Screenshots

### Home Page
![Home Page](screenshots/home.png)

### Analysis Progress
![Analysis Progress](screenshots/analysis-progress.png)

### Analysis Results
![Analysis Results](screenshots/results.png)

## Key Features

- **Automated Review Scraping:** Collects hotel reviews from TripAdvisor using the ZenRows API.
- **Review Parsing:** Converts scraped content into structured review data.
- **Fake Review Detection:** Uses a fine-tuned RoBERTa model to identify potentially inauthentic reviews.
- **Aspect-Based Evidence Extraction:** Extracts relevant information from accepted reviews.
- **LLM-Powered Summarization:** Generates summarized hotel experiences using Large Language Models.
- **Asynchronous Analysis:** Processes analysis jobs while displaying progress through the frontend.
- **Database Integration:** Stores hotel information, reviews, and extracted insights in PostgreSQL.
- **Dockerized Deployment:** Provides a containerized environment for running the application.

## System Architecture

The application consists of three main components:

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React, TypeScript | User interface and analysis progress |
| Backend | Python, FastAPI | API endpoints and pipeline orchestration |
| Database | PostgreSQL | Persistent storage of analysis results |
| ML Model | RoBERTa, Transformers | Review authenticity classification |
| Scraping | ZenRows API | TripAdvisor review collection |
| Summarization | OpenRouter API | LLM-based review summarization |
| Deployment | Docker Compose | Application and database services |

## Review Processing Workflow

1. **Submit Hotel URL:** The user provides a TripAdvisor hotel URL through the frontend.
2. **Scrape Reviews:** The backend collects review pages using the ZenRows API.
3. **Parse Reviews:** Scraped content is processed into structured review records.
4. **Classify Authenticity:** The RoBERTa classifier evaluates reviews and identifies potentially fake reviews.
5. **Extract Evidence:** Relevant aspect-based evidence is extracted from accepted reviews.
6. **Store Results:** Hotel information, reviews, and extracted data are stored in PostgreSQL.
7. **Generate Summaries:** An LLM generates concise summaries of customer experiences.
8. **Display Results:** The frontend presents the analysis results to the user.

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── analysis_jobs.py
│   │   └── api.py
│   ├── pipeline/
│   │   ├── aggregate.py
│   │   ├── classify.py
│   │   ├── extract.py
│   │   ├── load.py
│   │   ├── parse.py
│   │   ├── scrape.py
│   │   └── summarize.py
│   ├── scripts/
│   ├── sql/
│   │   └── schema.sql
│   └── data/                 # Generated data (not tracked)
│
├── frontend/
│   └── src/
│       ├── Components/
│       ├── Pages/
│       └── assets/
│
├── fine-tuning/
│   └── fake-comment-classification/
│       ├── src/
│       │   ├── config.py
│       │   ├── dataset.py
│       │   ├── data_prep.py
│       │   ├── evaluate.py
│       │   ├── model.py
│       │   └── train.py
│       └── experiments/
│           └── roberta-base-upsampling/
│               └── model configuration and tokenizer files
│
├── compose.yml
├── run-docker-stack.sh
├── run-local-macos.sh
├── run-local-windows.ps1
├── WINDOWS_SETUP.md
├── MACOS_LOCAL_SETUP.md
└── README.md
```

## Getting Started

### Prerequisites

- Git
- Docker Desktop with Docker Compose
- ZenRows API key
- OpenRouter API key

### 1. Clone the Repository

```bash
git clone https://github.com/DeSilva008/TripAdvisor-Review-Analysis-and-Authenticity-Detection-System.git

cd TripAdvisor-Review-Analysis-and-Authenticity-Detection-System
```

### 2. Configure Environment Variables

Create a `.env` file inside the `backend/` directory.

```env
OPENROUTER_API_KEY=your_openrouter_api_key
ZENROWS_API_KEY=your_zenrows_api_key

MODEL=deepseek/deepseek-v4-flash-0731
SUMMARY_MODEL=openai/gpt-4-turbo
```

Use your own API keys. Never commit your `.env` file.

### 3. Run the Application

Build and start the Docker services:

```bash
docker compose -f compose.yml up --build
```

Alternatively, on macOS/Linux, you can use:

```bash
chmod +x run-docker-stack.sh
./run-docker-stack.sh
```

### 4. Access the Application

Once the services are running:

- **Frontend:** http://127.0.0.1:5173
- **Backend:** Runs inside the Docker network.
- **PostgreSQL:** localhost port `55432`

For additional platform-specific instructions, see:

- [Windows Setup](WINDOWS_SETUP.md)
- [macOS Setup](MACOS_LOCAL_SETUP.md)

## Machine Learning Component

The project includes a dedicated fake-review classification module built around RoBERTa.

The module supports:

- Dataset preparation and preprocessing.
- Dataset loading and handling.
- Model configuration and training.
- Fine-tuning and experimentation.
- Model evaluation.

The trained model is used as part of the review-processing pipeline to assess review authenticity.

## Technologies Used

**Languages**
- Python
- TypeScript
- SQL

**Machine Learning & NLP**
- PyTorch
- Hugging Face Transformers
- RoBERTa
- Natural Language Processing

**Backend & Database**
- FastAPI
- PostgreSQL

**Frontend**
- React
- TypeScript
- CSS

**External Services & Deployment**
- ZenRows
- OpenRouter
- Docker
- Docker Compose

## Notes

- Scraped review data and generated job artifacts are not included in the repository.
- API keys and environment configuration files must be provided locally.
- Large trained model weights are excluded from GitHub and must be made available separately if required.
- The application depends on external API services for scraping and LLM-based summarization.

## Research & Development

This project combines machine learning, natural language processing, web scraping, and LLM-based summarization to explore ways of improving the reliability and usefulness of online hotel reviews.

