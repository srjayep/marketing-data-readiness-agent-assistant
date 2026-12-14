# Marketing Data Readiness Agent v1.0

**Can a manufacturer trust its customer data enough to launch an aftermarket service or replacement-parts campaign?**

A manufacturer wants to reach customers that have an active installation, a recent support issue, and permission to receive a service email. Before building the audience, the marketing team needs to know whether portal activity, installed-product records, support history, and consent link to the right account and contact. A complete support record is useful only if it belongs to the customer the team plans to contact.

## Industry reference — Siemens

Siemens uses **SiePortal** to connect product discovery, configuration, purchasing, repeat orders, and support. The platform brings together catalog, inventory, pricing, and account data through MuleSoft. Salesforce Data 360 provides access to order history, installed products, and service contracts held in Snowflake and the Siemens Data Cloud. That context helps the portal show the right products, pricing, and account details during a customer's purchase. [SiePortal case study](https://www.salesforce.com/customer-stories/siemens/agentic-b2b-orders/)

Siemens also uses AI to follow up on signals such as software downloads. One agent handles outreach, and another gathers qualification details. Predefined rules determine which leads go to a seller with a summary. Salesforce reports that the workflow covers approximately 2,500 in-scope leads per month across 132 countries and reduced initial response times from days to minutes. [Siemens lead qualification case study](https://www.salesforce.com/customer-stories/siemens/agentic-sales-leads/)

## Proposed aftermarket campaign

For an aftermarket pilot, the readiness agent would use **Collibra** to find the definitions, owners, and lineage for accounts, contacts, installed assets, and consent. It would read asset-to-account and contact-to-account match rates, source freshness, and field coverage from **Databricks**. The data owner would see which rule passed, what evidence is missing, and who owns the fix before the campaign proceeds. After approval, the BU could compare **service bookings or repeat parts orders** between the treatment and holdout groups.

## Bluestem Brands retail CDP reference

Tealium's Fingerhut case study describes how the retailer used first-party data and Tealium's CDP to personalize interactions in real time and test new campaigns. Tealium reports a 9% increase in rebuyer response rate. [Fingerhut Thrives in a Disruptive Industry — Tealium](https://tealium.com/resource/case-study/fingerhut-thrives-in-a-disruptive-industry/)

The proposed demo use case asks whether a retail brand can identify customers who have stopped ordering, confirm email eligibility, and measure whether outreach leads to incremental repeat orders. The data model and wider technology stack below are illustrative.

| CDP capability | Illustrative data | Reference stack and readiness check |
|---|---|---|
| Event collection | Storefront views and cart activity with brand, event time, and anonymous or signed-in ID | **Tealium EventStream** or a synthetic event feed. Check timestamp coverage and match rates from signed-in events to customer profiles. |
| Data integration | Commerce orders, returns, support cases, and a brand-scoped customer key | **Databricks** as a reference platform and **SQLite** in the demo. Check source freshness, unique order IDs and return linkage. |
| Identity and segmentation | Customer profile, last completed order, and brand-scoped identity mappings | **Tealium AudienceStream** as a reference CDP. Build a lapsed-customer segment after reviewing match rates and duplicate profiles. |
| Governance and quality | Dataset owners, source lineage, consent timestamps, and suppression status | **Collibra** for reference governance and **Great Expectations** for a runnable quality check. Require an approved definition of a completed order and an affirmative consent check for the brand and channel. |
| Campaign activation and measurement | Eligible audience, assignment to treatment or holdout, repeat orders, returns, and margin | **Adobe Journey Optimizer** as a reference activation platform. Compare repeat purchase rates and net margin after returns between groups using a fixed measurement window. |

The agent would use these inputs to prepare an approval brief that identifies gaps and who owns them. The runnable v1 uses synthetic retention fixtures. Brand-scoped order and return data are proposed extensions for the retail use case.

## Run the v1 simulation end to end

The runnable v1 models the same readiness and approval sequence using a **synthetic retention campaign**. Its fixtures cover web events, support tickets, call themes, and survey responses. Installed-product and parts-order records are inputs for the proposed aftermarket pilot. The walkthrough below reports the demo's simulated retention results.

| Step | What happens | What the team gets |
|---|---|---|
| **1. Submit the request** | The BU enters a note such as “Assess whether we can launch a 30-day retention campaign using web activity, support tickets, and call themes.” With OpenAI enabled, a small model proposes the business unit, objective, and timing from the note. | A saved case with proposed intake fields and the required data attributes. |
| **2. Identify governed data** | The agent retrieves a synthetic Collibra glossary, ownership and lineage metadata, and an AI inventory entry for the agent and scoring model. SQLite joins seeded web events, Zendesk-style tickets, CallMiner-style themes, and survey responses into 400 Customer 360 profiles. | Shared definitions, source-to-campaign lineage, and evidence tied to the dataset. |
| **3. Check launch readiness** | Great Expectations checks whether the email consent field is populated. Deterministic rules evaluate support ID match rate, consent field completeness, call-theme coverage, and freshness. Presence of a consent value is checked here. Affirmative consent is required later for activation eligibility. | A decision brief and source-stamped results with observed values, thresholds, and owners. |
| **4. Review the evidence** | In the blocked case, **91%** of support records match a customer ID against a **95%** minimum. The brief routes that issue to IT ingestion. In the missing-evidence case, the freshness check has no observation. Both cases reject approval. The ready case has a **98%** match rate and **9-hour** freshness against a **24-hour** maximum. | Either a clear reason to hold or a passing case a human can approve for simulation. |
| **5. Simulate campaign activation** | After a named demo reviewer approves, a fixed churn-risk score and affirmative email consent select **114** profiles. The simulator assigns **57** to treatment and **57** to holdout. Treated profiles receive a simulated billing-help or product-guide variant based on their call theme. | The eligible audience size, experiment allocation, and personalized asset counts. |
| **6. Measure and review** | The seeded simulation models **49.1%** retention in treatment and **40.4%** in holdout, a difference of **8.77 percentage points**. The results include synthetic NPS, campaign cost, incremental value, and modeled ROI. The API and MCP can answer questions about the saved case and its evidence. | A summary the BU can use to discuss the demo outcome and decide what evidence a real pilot would need. |

The planner can choose whether to retrieve governance metadata or quality evidence first. Code evaluates the checks and enforces the approval gate. LangGraph and SQLite save case state, so the CLI, API, and MCP can open the same case.

## Local setup

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e .
marketing-agent start --case-id ready-demo --note "Assess a 30-day retention campaign for the pilot BU"
marketing-agent approve --case-id ready-demo --reviewer "Demo data owner"
marketing-agent start --case-id blocked-demo --scenario blocked
marketing-agent start --case-id missing-demo --scenario missing
uvicorn interfaces:create_app --factory --host 127.0.0.1 --port 3000
```

Use a fresh case ID when repeating the walkthrough. After starting a case, use `marketing-agent show --case-id ready-demo` to review its latest state. To verify the approval gate, try `marketing-agent approve --case-id blocked-demo --reviewer "Demo data owner"` and expect a rejection.

Open local route `/docs` for interactive API calls. Run `marketing-mcp` as an MCP stdio server and point both transports at the same absolute `MARKETING_DB` to share case state. The optional `OPENAI_API_KEY` enables model planning, intake extraction, brief drafting, and grounded case Q&A. Override models with `MARKETING_PLANNER_MODEL` and `MARKETING_EXTRACTOR_MODEL`. Credential-free mode uses a fixed tool order and template briefs. An interrupted model step can be retried with `marketing-agent resume --case-id ID`.

## Agent stack

The project follows the two-model pattern used in CareOps Compass and Busbar Fit MCP. It uses Python, FastAPI, LangGraph, SQLite checkpoints, MCP, and the OpenAI Responses API. The planner defaults to `gpt-4.1` and the intake extractor defaults to `gpt-4.1-nano`. The walkthrough runs without credentials using deterministic orchestration and template briefs.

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

Proprietary platforms in the map are represented by synthetic fixtures, metadata, or simulated behavior. The demo uses the open-source libraries directly.

## Decisions and limits

The planner chooses between evidence collection orders. Code owns threshold evaluation and campaign eligibility. Missing or failing evidence blocks approval. A reviewer name records a local demonstration decision. Authentication and enterprise access enforcement require a deployed integration. The demo never contacts vendor systems or activates an actual audience. Reported NPS and ROI are synthetic. The seeded churn score and retention outcomes illustrate the workflow and cannot support a real marketing decision. Use synthetic notes only, especially when enabling the optional model endpoint.
