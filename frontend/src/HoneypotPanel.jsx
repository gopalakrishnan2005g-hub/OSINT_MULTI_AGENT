
import { useCallback, useEffect, useState } from "react";
import "./HoneypotPanel.css";

// Uses the deployed backend when VITE_API_URL is configured.
// Falls back to localhost for local development.
const API = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const PLATFORMS = [
  { value: "test_messenger", label: "Test Messenger" },
  { value: "test_instagram", label: "Test Instagram" },
  { value: "test_whatsapp", label: "Test WhatsApp" },
  { value: "test_telegram", label: "Test Telegram" },
  { value: "test_x", label: "Test X" },
  { value: "test_ecommerce", label: "Test E-commerce" },
];

function getInvestigationId(item) {
  return item?.id ?? item?.investigation_id ?? "";
}

function getInvestigationLabel(item) {
  const id = getInvestigationId(item);
  const name =
    item?.title ||
    item?.name ||
    item?.investigation_name ||
    `Investigation ${id}`;

  const status = item?.status ? ` — ${item.status}` : "";
  return `${name} (ID: ${id})${status}`;
}

function makeTestId(prefix) {
  if (globalThis.crypto?.randomUUID) {
    return `${prefix}-${globalThis.crypto.randomUUID()}`;
  }

  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 100000)}`;
}

async function readResponse(response) {
  const text = await response.text();

  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = {
      detail: text || "The server returned an empty response.",
    };
  }

  if (!response.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : JSON.stringify(data?.detail ?? data);

    throw new Error(`HTTP ${response.status}: ${detail}`);
  }

  return data;
}

export default function HoneypotPanel() {
  const [investigations, setInvestigations] = useState([]);
  const [investigationId, setInvestigationId] = useState("");
  const [platform, setPlatform] = useState("test_messenger");

  const [accountId, setAccountId] = useState(
    "authorized-test-account-01"
  );

  const [conversationId, setConversationId] = useState(() =>
    makeTestId("test-conversation")
  );

  const [messageId, setMessageId] = useState(() =>
    makeTestId("test-message")
  );

  const [messageText, setMessageText] = useState(
    "Authorized honeypot integration test. Contact test@example.com. Test URL https://example.com/test"
  );

  const [sourceUrl, setSourceUrl] = useState("");
  const [authorized, setAuthorized] = useState(false);
  const [consent, setConsent] = useState(false);

  const [loadingInvestigations, setLoadingInvestigations] =
    useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const loadInvestigations = useCallback(async () => {
    setLoadingInvestigations(true);
    setError("");

    try {
      const response = await fetch(`${API}/investigations/`);
      const data = await readResponse(response);

      const list = Array.isArray(data)
        ? data
        : Array.isArray(data?.investigations)
          ? data.investigations
          : Array.isArray(data?.items)
            ? data.items
            : null;

      if (!list) {
        throw new Error(
          "The investigations endpoint returned an unexpected format."
        );
      }

      setInvestigations(list);

      setInvestigationId((current) => {
        const stillExists = list.some(
          (item) =>
            String(getInvestigationId(item)) === String(current)
        );

        if (stillExists) return current;

        const openInvestigation = list.find(
          (item) =>
            String(item?.status ?? "").toLowerCase() === "open"
        );

        return String(
          getInvestigationId(openInvestigation || list[0]) || ""
        );
      });
    } catch (err) {
      setError(
        `Could not load investigations. ${err.message} ` +
          "Check the backend URL, server status, CORS settings, " +
          "and GET /investigations/ route."
      );
    } finally {
      setLoadingInvestigations(false);
    }
  }, []);

  useEffect(() => {
    loadInvestigations();
  }, [loadInvestigations]);

  const resetTestIds = () => {
    setConversationId(makeTestId("test-conversation"));
    setMessageId(makeTestId("test-message"));
    setResult(null);
    setError("");
  };

  const submitTestMessage = async (event) => {
    event.preventDefault();
    setError("");
    setResult(null);

    if (!investigationId) {
      setError("Select an investigation first.");
      return;
    }

    if (
      !accountId.trim() ||
      !conversationId.trim() ||
      !messageId.trim()
    ) {
      setError(
        "Account ID, conversation ID and message ID are required."
      );
      return;
    }

    if (!messageText.trim()) {
      setError("Enter a synthetic test message.");
      return;
    }

    if (!authorized || !consent) {
      setError(
        "Confirm both authorized testing and participant consent before submitting."
      );
      return;
    }

    const selected = investigations.find(
      (item) =>
        String(getInvestigationId(item)) === String(investigationId)
    );

    if (
      selected?.status &&
      String(selected.status).toLowerCase() !== "open"
    ) {
      setError(
        `This investigation is "${selected.status}". Select an open investigation.`
      );
      return;
    }

    const payload = {
      investigation_id: Number(investigationId),
      platform,
      account_id: accountId.trim(),
      conversation_id: conversationId.trim(),
      message_id: messageId.trim(),
      message_text: messageText.trim(),
      received_at: null,
      source_url: sourceUrl.trim() || null,
      authorized_test_event: true,
      participant_consent_confirmed: true,
    };

    setSubmitting(true);

    try {
      const response = await fetch(
        `${API}/connectors/test/inbound-message`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify(payload),
        }
      );

      const data = await readResponse(response);
      setResult(data);

      if (
        data?.status === "captured" ||
        data?.status === "already_captured"
      ) {
        await loadInvestigations();
      }
    } catch (err) {
      setError(
        `${err.message}. Check the backend logs, CORS settings, ` +
          "and the endpoint's Swagger response."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="honeypot-panel">
      <div className="honeypot-heading">
        <div>
          <p className="honeypot-eyebrow">
            CONTROLLED TEST ENVIRONMENT
          </p>

          <h2>Honeypot Test Console</h2>

          <p className="honeypot-description">
            Submit a consented synthetic message to the configured
            evidence pipeline.
          </p>
        </div>

        <span className="honeypot-badge">
          SIMULATION ONLY
        </span>
      </div>

      <div className="honeypot-notice">
        <strong>Safety boundary:</strong> This console submits only
        a test event to your configured backend. It does not connect
        to live social media accounts or collect messages from real
        users.
      </div>

      <div className="honeypot-toolbar">
        <button
          type="button"
          className="honeypot-secondary"
          onClick={loadInvestigations}
          disabled={loadingInvestigations || submitting}
        >
          {loadingInvestigations
            ? "Loading..."
            : "Refresh investigations"}
        </button>

        <button
          type="button"
          className="honeypot-secondary"
          onClick={resetTestIds}
          disabled={submitting}
        >
          New test IDs
        </button>
      </div>

      <form
        onSubmit={submitTestMessage}
        className="honeypot-form"
      >
        <div className="honeypot-field">
          <label htmlFor="hp-investigation">
            Investigation
          </label>

          <select
            id="hp-investigation"
            value={investigationId}
            onChange={(event) =>
              setInvestigationId(event.target.value)
            }
            disabled={loadingInvestigations || submitting}
            required
          >
            <option value="">Select an investigation</option>

            {investigations.map((item) => {
              const id = getInvestigationId(item);

              return (
                <option key={id} value={String(id)}>
                  {getInvestigationLabel(item)}
                </option>
              );
            })}
          </select>

          {!loadingInvestigations &&
            investigations.length === 0 && (
              <small>
                No investigations returned. Create an investigation
                or verify the backend endpoint.
              </small>
            )}
        </div>

        <div className="honeypot-field">
          <label htmlFor="hp-platform">Test platform</label>

          <select
            id="hp-platform"
            value={platform}
            onChange={(event) =>
              setPlatform(event.target.value)
            }
            disabled={submitting}
          >
            {PLATFORMS.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </div>

        <div className="honeypot-grid">
          <div className="honeypot-field">
            <label htmlFor="hp-account">
              Test account ID
            </label>

            <input
              id="hp-account"
              value={accountId}
              onChange={(event) =>
                setAccountId(event.target.value)
              }
              maxLength={200}
              required
              disabled={submitting}
            />
          </div>

          <div className="honeypot-field">
            <label htmlFor="hp-conversation">
              Conversation ID
            </label>

            <input
              id="hp-conversation"
              value={conversationId}
              onChange={(event) =>
                setConversationId(event.target.value)
              }
              maxLength={200}
              required
              disabled={submitting}
            />
          </div>
        </div>

        <div className="honeypot-field">
          <label htmlFor="hp-message-id">Message ID</label>

          <input
            id="hp-message-id"
            value={messageId}
            onChange={(event) =>
              setMessageId(event.target.value)
            }
            maxLength={200}
            required
            disabled={submitting}
          />
        </div>

        <div className="honeypot-field">
          <label htmlFor="hp-message">
            Synthetic message text
          </label>

          <textarea
            id="hp-message"
            value={messageText}
            onChange={(event) =>
              setMessageText(event.target.value)
            }
            rows={5}
            maxLength={10000}
            required
            disabled={submitting}
          />

          <small>
            Use fictional test data only. The backend may extract
            indicators such as email addresses and URLs.
          </small>
        </div>

        <div className="honeypot-field">
          <label htmlFor="hp-source-url">
            Test source URL (optional)
          </label>

          <input
            id="hp-source-url"
            type="url"
            placeholder="https://example.com/test"
            value={sourceUrl}
            onChange={(event) =>
              setSourceUrl(event.target.value)
            }
            maxLength={2000}
            disabled={submitting}
          />
        </div>

        <div className="honeypot-consent">
          <label>
            <input
              type="checkbox"
              checked={authorized}
              onChange={(event) =>
                setAuthorized(event.target.checked)
              }
              disabled={submitting}
            />
            I am authorized to run this controlled test.
          </label>

          <label>
            <input
              type="checkbox"
              checked={consent}
              onChange={(event) =>
                setConsent(event.target.checked)
              }
              disabled={submitting}
            />
            Participant consent is confirmed for this test event.
          </label>
        </div>

        <button
          type="submit"
          className="honeypot-primary"
          disabled={
            submitting ||
            loadingInvestigations ||
            !investigationId ||
            !authorized ||
            !consent
          }
        >
          {submitting
            ? "Submitting test event..."
            : "Submit simulated message"}
        </button>
      </form>

      {error && (
        <div
          className="honeypot-result honeypot-error"
          role="alert"
        >
          <h3>Test could not complete</h3>
          <p>{error}</p>
        </div>
      )}

      {result && (
        <div
          className="honeypot-result"
          aria-live="polite"
        >
          <h3>Backend response</h3>

          <p>
            <strong>Status:</strong>{" "}
            {result.status || "Response received"}
          </p>

          <p>
            <strong>Simulation only:</strong>{" "}
            {String(result.simulation_only ?? "Not provided")}
          </p>

          {result.investigation_id != null && (
            <p>
              <strong>Investigation ID:</strong>{" "}
              {result.investigation_id}
            </p>
          )}

          {result.evidence_id != null && (
            <p>
              <strong>Evidence ID:</strong>{" "}
              {result.evidence_id}
            </p>
          )}

          {result.evidence_type && (
            <p>
              <strong>Evidence type:</strong>{" "}
              {result.evidence_type}
            </p>
          )}

          {result.extraction_status && (
            <p>
              <strong>Extraction status:</strong>{" "}
              {result.extraction_status}
            </p>
          )}

          {result.sha256_hash && (
            <div className="honeypot-hash">
              <strong>SHA-256 hash</strong>
              <code>{result.sha256_hash}</code>
            </div>
          )}

          {result.message && <p>{result.message}</p>}

          {result.status === "already_captured" && (
            <p>
              This test event was already captured. Check the
              existing evidence rather than creating duplicate
              records.
            </p>
          )}

          <details>
            <summary>View full response JSON</summary>
            <pre>{JSON.stringify(result, null, 2)}</pre>
          </details>
        </div>
      )}
    </section>
  );
}
