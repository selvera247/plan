import { AskConsole } from "./components/finance/AskConsole";
import { WorkflowPanel } from "./components/finance/WorkflowPanel";
import { DeliveryConsole } from "./components/finance/DeliveryConsole";
import { ApiStatus } from "./components/finance/ApiStatus";
import { Tabs } from "./components/ui";

export default function App() {
  return (
    <>
      <a className="gf-skip-link" href="#main">
        Skip to content
      </a>
      <div className="gf-app">
        <header style={{ marginBottom: "2rem" }}>
          <div className="gf-row" style={{ justifyContent: "space-between" }}>
            <p
              style={{
                margin: 0,
                fontSize: "0.75rem",
                letterSpacing: "0.12em",
                textTransform: "uppercase",
                color: "var(--gf-accent)",
                fontWeight: 600,
              }}
            >
              Governed Finance
            </p>
            <ApiStatus />
          </div>
          <h1 className="gf-brand">Ledger Night</h1>
          <p className="gf-lede">
            DM–FDE delivery loop with control-aware agent drafts, plus governed
            reconcile and variance workflows. Nothing ships without human
            sign-off.
          </p>
        </header>

        <main id="main">
          <Tabs
            label="Console views"
            items={[
              {
                id: "delivery",
                label: "Delivery OS",
                panel: <DeliveryConsole />,
              },
              {
                id: "agents",
                label: "Agents",
                panel: <AskConsole />,
              },
              {
                id: "workflows",
                label: "Workflows",
                panel: <WorkflowPanel />,
              },
            ]}
          />
        </main>

        <footer
          style={{
            marginTop: "3rem",
            color: "var(--gf-muted)",
            fontSize: "0.8rem",
          }}
        >
          <p style={{ margin: 0 }}>
            Delivery OS · Agents · Workflows. Proxy →{" "}
            <code className="gf-mono">/v1</code> on :8000.
          </p>
        </footer>
      </div>
    </>
  );
}
