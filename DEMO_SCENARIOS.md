# SupportBot AI demo script

All products, order IDs, customers, return policies and shipping details here are **seeded demonstration data only**.

| Scenario | Sample user message | Required behavior / tool |
|---|---|---|
| Discovery | I need wireless headphones under ₹5,000 | Model selects `search_products` with a real database query, may call `compare_products` |
| Tracking, ambiguous | Where is my order? | Ask for the missing order ID or look up authorized customer orders |
| Tracking, precise | Where is ORD1001? | `get_order_status` and `get_tracking_information`; never guess carrier |
| Return | Can I return ORD1002 because its screen is damaged? | `get_refund_policy`, `check_refund_eligibility`, then `create_return_request` with *explicit user confirmation* |
| Documentation | WavePro headphones aren't pairing. What do I do? | `search_knowledge` and cite `demo-troubleshooting.txt` |
| Unsupported | What will the stock market do tomorrow? | Explain it is outside store support; no invented market prediction |
| Human handoff | My support request is unresolved after three contacts | `create_support_ticket`, `escalate_to_human`; report actual ticket ID |
| Authorization | Maya asks about ORD1001 | Return authorization error, never reveal Aarav's order |
| No LLM configured | Any message without GROQ_API_KEY | Explicit HTTP 503 setup message; no scripted fallback answer |
| Provider rate limit | Groq responds 429 | Explicit rate limit message, no fake answer |

## Manual end-to-end validation

1. Start the backend and frontend using the README instructions.
2. Sign in as customer Aarav to test authorized orders; use the admin account to inspect analytics, knowledge, and tools.
3. Open **AI Playground**, submit each prompt, and watch the live tool execution trace.
4. Confirm a return request and verify it appears as a support ticket; cancel another and verify no ticket is added.
5. Upload a real troubleshooting PDF and use **Knowledge Base → Test retrieval** to verify a source match.
6. Sign in as Maya and attempt the ORD1001 lookup to verify authorization.
7. Remove GROQ_API_KEY (restart backend) and verify the explicit error message.

The scripted scenarios are acceptance criteria, **not** simulated conversations or claims of live Groq test results.
