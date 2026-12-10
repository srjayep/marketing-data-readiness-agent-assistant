# Marketing Data Readiness Agent v1.0

A local synthetic Customer 360 retention workflow based on the AI stack in CareOps Compass and Busbar Fit MCP. The implementation uses Python, FastAPI, LangGraph, SQLite checkpoints, MCP, and the OpenAI Responses API. The planner defaults to `gpt-4.1` and the intake extractor defaults to `gpt-4.1-nano`.

## Run

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e .
marketing-agent start --case-id ready-demo
marketing-agent approve --case-id ready-demo --reviewer "Demo data owner"
marketing-agent start --case-id blocked-demo --scenario blocked
marketing-agent start --case-id missing-demo --scenario missing
uvicorn interfaces:create_app --factory --host 127.0.0.1 --port 3000
```

Open local route `/docs` for interactive API calls. Run `marketing-mcp` as an MCP stdio server and point both transports at the same absolute `MARKETING_DB` to share case state. The optional `OPENAI_API_KEY` enables model planning, intake extraction, brief drafting, and grounded case Q&A. Override models with `MARKETING_PLANNER_MODEL` and `MARKETING_EXTRACTOR_MODEL`. Credential-free mode uses a fixed tool order and template briefs. An interrupted model step can be retried with `marketing-agent resume --case-id ID`.

## Coverage by stage

| Stage | Capability | v1 implementation |
|---|---|---|
| Define | Data governance, catalog and stewardship | Synthetic Collibra glossary with definitions and owners |
| Define | AI governance | Synthetic Collibra AI inventory for the agent and churn score |
| Collect | Digital experience and content | AEM and Firefly fixture with two named campaign assets |
| Collect | Tags and behavioral events | Tealium iQ and EventStream stand-in produces seeded visit counts |
| Collect | Consent and privacy | Synthetic affirmative channel consent used in audience eligibility |
| Collect | Conversation analytics | CallMiner fixture produces conversation themes |
| Collect | Customer support and service AI | Zendesk fixture produces ticket counts and unresolved IDs |
| Collect | Voice of customer and NPS | Qualtrics-style synthetic survey responses used to compute NPS |
| Integrate | Ingestion, integration and storage | Open-source SQLite joins synthetic sources into customer profiles as a Databricks stand-in |
| Integrate | Lineage and access | Synthetic Collibra and Unity Catalog metadata with lineage and documented audience approval |
| Integrate | Quality, readiness and BU scorecards | Open-source Great Expectations and deterministic thresholds with source-stamped findings with owners |
| Activate | CDP and Customer 360 | Joined profiles and a simulated Tealium AudienceStream audience |
| Activate | Predictive analytics and AI | Deterministic churn-risk scoring as a Dataiku and Mosaic AI stand-in |
| Activate | Journey orchestration | Simulated Adobe Journey Optimizer campaign with seeded delivery assignment |
| Activate | Personalization and experimentation | Simulated Adobe Target asset assignment with a randomized holdout |
| Measure | Digital analytics and campaign effectiveness | Synthetic retention events and group rates as an Adobe Customer Journey Analytics stand-in |
| Measure | Attribution and ROI | Incremental holdout comparison with explicit cost and value assumptions |
| Measure | Analytics assistant | MCP and API Q&A over cited case evidence, as a Genie or Dataiku LLM Mesh stand-in |

The capability map uses representative products and uses synthetic stand-ins for proprietary services. The open-source libraries are used directly.

## Decisions and limits

The planner chooses between evidence collection orders. Code owns threshold evaluation and campaign eligibility. Missing or failing evidence blocks approval. A reviewer name records a local demonstration decision. Authentication and enterprise access enforcement require a deployed integration. The demo never contacts vendor systems or activates an actual audience. Reported NPS and ROI are synthetic. The seeded churn score and retention outcomes illustrate the workflow and cannot support a real marketing decision. Use synthetic notes only, especially when enabling the optional model endpoint.
