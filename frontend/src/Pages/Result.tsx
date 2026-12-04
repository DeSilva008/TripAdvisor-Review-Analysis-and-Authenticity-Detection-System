import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import Header from "../Components/Header";
import HotelResult from "../Components/HotelResult";
import backgroundImage from "../assets/BG1.jfif";
import "./Result.css";

interface AspectSummary {
  text: string;
  mentions: number | null;
  positive: number | null;
  negative: number | null;
  mixed: number | null;
  pct_positive: number | null;
}

interface AnalyseResponse {
  status: "ready" | "pending" | "not_analysed";
  message?: string;
  hotel?: {
    hotel_id: string;
    name: string;
    location: string | null;
    site_rating: number | null;
    site_review_count: number | null;
  };
  reviews_analysed?: number;
  summaries?: Record<string, AspectSummary | null>;
}

interface AnalysisStep {
  key: string;
  label: string;
  status: "pending" | "running" | "completed" | "failed";
}

interface AnalysisEvent {
  stage: string;
  message: string;
  timestamp: string;
}

interface AnalysisJobResponse {
  job_id: string;
  url: string;
  hotel_id: string;
  status: "queued" | "running" | "completed" | "failed";
  current_stage: string;
  steps: AnalysisStep[];
  events: AnalysisEvent[];
  analysis: AnalyseResponse | null;
  error: string | null;
}

const stepDescriptions: Record<string, { pending: string; running: string; completed: string }> = {
  scraping: {
    pending: "Waiting to start collecting review pages.",
    running: "Collecting TripAdvisor review pages and narrowing the time window to recent guest feedback.",
    completed: "Review pages were collected successfully and the review window was identified.",
  },
  parsing: {
    pending: "Waiting to turn raw pages into structured reviews.",
    running: "Reading the downloaded pages, splitting them into individual reviews, and removing duplicates.",
    completed: "Raw pages were converted into structured review records ready for extraction.",
  },
  classifying: {
    pending: "Waiting to screen reviews for suspicious or low-trust content.",
    running: "Using the review authenticity classifier to estimate which reviews look genuine and which may be suspicious.",
    completed: "Review records were screened for fake-review risk before evidence extraction continued.",
  },
  extracting: {
    pending: "Waiting to extract evidence from each review.",
    running: "Reviewing each comment to identify what guests said about food, accommodation, and customer care.",
    completed: "Aspect-level evidence was extracted from the reviews and checked against the source text.",
  },
  loading: {
    pending: "Waiting to write processed data into the database.",
    running: "Saving hotel details, review records, and extracted evidence into the project database.",
    completed: "The processed hotel data is now stored in the database for analysis and lookup.",
  },
  summarizing: {
    pending: "Waiting to turn the evidence into readable summaries.",
    running: "Combining the counted evidence into guest-facing summaries for each hotel aspect.",
    completed: "The final summaries were generated and are ready to display.",
  },
};

const humanizeEvent = (message: string) => {
  if (message.startsWith("Hotel:")) {
    return `Working on ${message.replace("Hotel: ", "")}.`;
  }
  if (message.startsWith("Cutoff:")) {
    return `Limiting the analysis to reviews within the last two years (${message.replace("Cutoff: ", "")}).`;
  }
  if (message.includes("already downloaded")) {
    return "Reusing previously downloaded review pages when available to avoid unnecessary requests.";
  }
  if (message.includes("Success!")) {
    return "Successfully fetched another review page from TripAdvisor.";
  }
  if (message.includes("newest date on page:")) {
    return `Found review activity on ${message.replace("newest date on page: ", "")}.`;
  }
  if (message.includes("duplicates removed")) {
    return "Removed duplicate reviews and kept a clean set of records for analysis.";
  }
  if (message.includes("Screening") && message.includes("reviews")) {
    return "Screening parsed reviews with the review authenticity classifier.";
  }
  if (message.includes("Review authenticity classifier ready.")) {
    return "The review authenticity classifier is ready and is now scoring the parsed reviews.";
  }
  if (message.includes("Flagged") && message.includes("authenticity review")) {
    return message;
  }
  if (message.includes("older than")) {
    return "Filtered out reviews that fall outside the analysis window.";
  }
  if (message.includes("written")) {
    return "Stored extracted review evidence for the current batch.";
  }
  if (message.includes("aspect rows loaded")) {
    return "Loaded aspect-level evidence into the database.";
  }
  if (message.includes("reviews loaded")) {
    return "Loaded structured reviews into the database.";
  }
  if (message.includes("Saved to hotel_summaries")) {
    return "Saved the final hotel summaries to the database.";
  }
  return message;
};

const summaryForStep = (step: AnalysisStep, events: AnalysisEvent[]) => {
  const latestEvent = [...events].reverse().find((event) => event.stage === step.key);
  if (latestEvent) {
    return humanizeEvent(latestEvent.message);
  }
  return stepDescriptions[step.key]?.[step.status === "running" ? "running" : "completed"]
    ?? "Processing this step.";
};

const startAnalysis = async (url: string): Promise<AnalysisJobResponse> => {
  const res = await fetch("/api/analysis-jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url }),
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? "Could not load this hotel.");
  }
  return res.json();
};

const fetchAnalysisJob = async (jobId: string): Promise<AnalysisJobResponse> => {
  const res = await fetch(`/api/analysis-jobs/${jobId}`);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail ?? "Could not load analysis progress.");
  }
  return res.json();
};

const Results = () => {
  const [searchParams] = useSearchParams();
  const url = searchParams.get("url") || "";
  const [jobId, setJobId] = useState<string | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [showResults, setShowResults] = useState(false);

  useEffect(() => {
    let cancelled = false;

    if (!url) {
      setJobId(null);
      setStartError(null);
      setIsStarting(false);
      setShowResults(false);
      return;
    }

    setIsStarting(true);
    setStartError(null);
    setJobId(null);
    setShowResults(false);

    startAnalysis(url)
      .then((job) => {
        if (!cancelled) {
          setJobId(job.job_id);
        }
      })
      .catch((error: Error) => {
        if (!cancelled) {
          setStartError(error.message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsStarting(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [url]);

  const { data, isLoading, isError, error } = useQuery({
    queryKey: ["analysis-job", jobId],
    queryFn: () => fetchAnalysisJob(jobId!),
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "completed" || status === "failed" ? false : 1500;
    },
    refetchIntervalInBackground: true,
  });

  const wrapper = (children: React.ReactNode) => (
    <div className="page-wrapper" style={{ backgroundImage: `url(${backgroundImage})` }}>
      <Header />
      {children}
    </div>
  );

  const renderProgress = (job: AnalysisJobResponse) => (
    <div className="analysis-shell">
      <div className="analysis-panel">
        <div className="analysis-panel__header">
          <p className="analysis-panel__eyebrow">Live analysis pipeline</p>
          <h2 className="analysis-panel__title">Processing hotel reviews</h2>
          <p className="analysis-panel__subtitle">
            Current stage: {job.current_stage.replace(/_/g, " ")}
          </p>
        </div>

        <div className="analysis-step-cards">
          {job.steps
            .filter((step) => step.status === "running" || step.status === "completed")
            .map((step, index) => (
              <div key={step.key} className={`analysis-step-card analysis-step-card--${step.status}`}>
                <div className="analysis-step-card__rail">
                  <div className="analysis-step__status-dot" />
                  {index < job.steps.filter((item) => item.status === "running" || item.status === "completed").length - 1 ? (
                    <div className="analysis-step-card__line" />
                  ) : null}
                </div>
                <div className="analysis-step-card__body">
                  <div className="analysis-step-card__header">
                    <p className="analysis-step__label">{step.label}</p>
                    <p className="analysis-step__state">{step.status}</p>
                  </div>
                  <p className="analysis-step-card__summary">{summaryForStep(step, job.events)}</p>
                </div>
              </div>
            ))}
        </div>
      </div>
    </div>
  );

  if (!url) return wrapper(<p className="result-message">No hotel URL was given.</p>);
  if (startError) return wrapper(<p className="result-message">{startError}</p>);
  if (isStarting || (!jobId && !startError)) {
    return wrapper(<p className="result-message">Starting live analysis…</p>);
  }
  if (isLoading && !data) return wrapper(<p className="result-message">Connecting to the analysis pipeline…</p>);
  if (isError)
    return wrapper(<p className="result-message">{(error as Error).message}</p>);

  if (data?.status === "failed") {
    return wrapper(
      <div className="analysis-shell">
        <div className="analysis-panel analysis-panel--error">
          <h2 className="analysis-panel__title">Analysis failed</h2>
          <p className="analysis-panel__subtitle">{data.error ?? "The backend could not complete the analysis."}</p>
          <div className="analysis-log__entries">
            {data.events.slice(-10).map((event, index) => (
              <div key={`${event.timestamp}-${index}`} className="analysis-log__entry">
                <p className="analysis-log__message">{event.message}</p>
                <p className="analysis-log__meta">{event.stage}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (data && data.status !== "completed") {
    return wrapper(renderProgress(data));
  }

  const analysis = data?.analysis;

  if (data?.status === "completed" && !showResults) {
    return wrapper(
      <div className="analysis-shell">
        <div className="analysis-panel analysis-panel--complete">
          <p className="analysis-panel__eyebrow">Analysis complete</p>
          <h2 className="analysis-panel__title">The hotel summary is ready</h2>
          <p className="analysis-panel__subtitle">
            The review pipeline finished successfully. Open the final results when you are ready.
          </p>
          <button className="analysis-panel__action" onClick={() => setShowResults(true)}>
            Load results
          </button>
        </div>
      </div>
    );
  }

  if (!analysis || analysis.status !== "ready") {
    return wrapper(
      <p className="result-message">
        {analysis?.message ?? "This hotel has not been analysed yet."}
      </p>
    );
  }

  const s = analysis.summaries!;
  const missing = "No reviewer in this period commented on this topic.";

  return wrapper(
    <>
      <HotelResult
        name={analysis.hotel!.name}
        foodSummary={s.food?.text ?? missing}
        accommodationSummary={s.accommodation?.text ?? missing}
        serviceSummary={s.customer_care?.text ?? missing}
      />
      <p className="result-footnote">
        Based on {analysis.reviews_analysed} reviews
        {analysis.hotel!.location ? ` · ${analysis.hotel!.location}` : ""}
      </p>
    </>
  );
};

export default Results;