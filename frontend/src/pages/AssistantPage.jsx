import { useEffect, useState } from "react";
import { getDashboardData } from "../services/dashboardService";
import PageHeading from "../components/common/PageHeading";
import Icon from "../components/common/Icon";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";
import { useToast } from "../hooks/useToast";

const suggestedQuestions = [
  "How many incidents occurred today?",
  "What is the most frequent violation?",
  "Summarize today's safety incidents.",
  "Which camera has the most incidents?",
];

function AssistantPage() {
  const notify = useToast();
  const [dashboard, setDashboard] = useState(null);
  const [statsError, setStatsError] = useState("");
  const [question, setQuestion] = useState("");

  useEffect(() => {
    let active = true;
    getDashboardData()
      .then((result) => { if (active) setDashboard(result); })
      .catch((error) => { if (active) setStatsError(error.message || "Incident data is unavailable."); });
    return () => { active = false; };
  }, []);

  function submitQuestion(event) {
    event.preventDefault();
    if (!question.trim()) return;
    notify("AI Assistant service is not configured yet. No AI response was generated.", "warning");
  }

  const stats = dashboard?.stats;

  return (
    <>
      <PageHeading
        eyebrow="Incident summaries"
        title="AI assistant"
        description="A future interface for summarizing recorded incident data. Safety decisions remain with the computer-vision system."
      />

      <Alert type="warning" title="AI Assistant service is not configured yet">
        Chat replies and generated daily reports are unavailable. This assistant will only summarize existing incident records when an LLM service is connected.
      </Alert>

      <div className="assistant-layout section-spacer">
        <Card className="chat-panel">
          <CardHeader title="Conversation" description="No assistant responses are generated in this build." action={<Badge variant="warning">Service unavailable</Badge>} />
          <div className="chat-panel__messages">
            <div className="chat-placeholder">
              <div>
                <span className="monitor-stage__icon"><Icon name="assistant" size={24} /></span>
                <strong>Ask about recorded incident data</strong>
                <p className="muted small-text" style={{ marginTop: 6 }}>Answers will be enabled after the summarization service is configured.</p>
              </div>
            </div>
          </div>
          <form className="chat-panel__composer" onSubmit={submitQuestion}>
            <input
              className="input"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="AI Assistant service is not configured yet"
              aria-label="Ask the AI assistant"
            />
            <Button type="submit" aria-label="Send question" disabled={!question.trim()}><Icon name="arrow" size={16} /></Button>
          </form>
        </Card>

        <div className="stack">
          <Card>
            <CardHeader title="Suggested questions" description="Questions are not sent until the AI service is configured." />
            <div className="ui-card__body">
              <div className="suggestion-list">
                {suggestedQuestions.map((item) => (
                  <button className="suggestion-chip" type="button" key={item} onClick={() => setQuestion(item)}>{item}</button>
                ))}
              </div>
            </div>
          </Card>

          <Card>
            <CardHeader title="Incident overview" description={dashboard ? "Counts from connected incident API" : "Live incident data unavailable"} />
            <div className="bar-list">
              {statsError ? <Alert type="danger" title="Incident data unavailable">{statsError}</Alert> : !stats ? (
                <div className="loading-state"><span className="loading-spinner" /> Loading incident summary…</div>
              ) : (
                <>
                  <div className="row" style={{ justifyContent: "space-between" }}><span>Total incidents</span><strong>{stats.total_incidents}</strong></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span>NO_HELMET</span><strong>{stats.no_helmet}</strong></div>
                  <div className="row" style={{ justifyContent: "space-between" }}><span>NO_VEST</span><strong>{stats.no_vest}</strong></div>
                  <Badge variant="success">Source: incident API</Badge>
                </>
              )}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}

export default AssistantPage;
