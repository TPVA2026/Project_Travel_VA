# OpenAI migration ledger

Application: Travel VA. Implementation requested: switch from FreeModel to OpenAI and run end-to-end.
Credential decision: user added their own OPENAI_API_KEY to backend/.env and explicitly requested running it. Reuse authorized; no key provisioned or displayed.
Selected provider/model: direct OpenAI Responses API, gpt-6-luna (explicit user correction). Existing httpx dependency is sufficient.
Scope: one provider stage covering Generate, pipeline, repair and revision through the common request_text dispatcher; then verification/live demo. Both stages authorized by the user's request. No push requested.
Compatibility: same CandidatePlan/schema/grounding/M4/ranking contracts; Gemini and FreeModel remain selectable. Direct Responses provides strict structured text output rather than FreeModel's forced submission function, with no actual tool execution in either route.

## Capability assessment

| Capability | Decision and evidence |
| --- | --- |
| Model Selection | User explicitly selected gpt-6-luna after initial recommendation. Official model page confirms Responses and structured outputs. OPENAI_MODEL remains configurable. |
| Instruction File Naming | Not applicable: existing app system prompt and instruction files are unchanged. |
| Migrate from Chat Completions to the Responses API | Implemented additive direct /v1/responses route using existing httpx. Legacy Gemini and FreeModel routes retained; no framework rewrite. |
| Streaming | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| WebSocket Mode | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Data Privacy and Residency | Preserve server-only credentials and public curated-place data. No raw provider bodies or secrets in errors. |
| Zero Data Retention | No ZDR enrollment was stated or inferred. store:false only controls response application storage; does not assert ZDR. |
| Data Residency | No residency constraint supplied for this local demo. Default official endpoint, no regional configuration changes. |
| Processing Tiers | Default processing; no paid priority, Flex or Batch configuration introduced for interactive requests. |
| Prompt Caching | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Prompt Cache Keys | No new cache keys. Independent short requests; existing providers have no explicit keys to preserve. |
| Extended Cache Retention for Earlier Models | Not applicable to selected gpt-6-luna; no extended retention requested. |
| Explicit Cache Breakpoints for GPT-5.6 and Later | Not introduced for this narrowly authorized provider/demo migration; short independent requests and no cache-performance requirement. |
| Prompt Cache Diagnostics | No baseline comparison response exists; optimization is not required for the requested demo. |
| State Management | Independent, stateless calls preserve current app behavior. store:false; no previous_response_id or conversation IDs. |
| Instruction Persistence Gotcha | System instructions are resent on every request, including repair/revision; no stored chaining. |
| Reasoning | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Encrypted Reasoning Items | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Reasoning Effort | low for the requested gpt-6-luna, supported by its official model page, to suit the short itinerary demo. |
| Reasoning Preservation | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Reasoning Summaries and Tool-Call Preambles | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Verbosity | No explicit verbosity override; fixed schema constrains structure and preserves the model default. No new free-text product behavior. |
| Maximum Output Tokens | No new token cap; preserves existing provider behavior. Incomplete responses are rejected. |
| Assistant Message Phases | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Context Compaction | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Structured Outputs | Implemented strict text.format JSON schema preserving every CandidatePlan property, required field and nullable numeric. Pydantic/grounding are still mandatory. |
| Tools | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Tool Choice | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Tool Search and Additional Tools | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Parallel Tool Calls | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Programmatic Tool Calling | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |
| Model-Aligned Tool Interfaces | Not applicable to the complete, single-response itinerary workflow: no streaming, long-lived conversation, agent tools, assistant replay, or external tool side effects are part of the approved migration. |

## Invocation coverage

- Generate/pipeline: common dispatcher now routes AI_PROVIDER=openai to openai_client; same prompt/context and local validation.
- Multiple candidates: existing bounded orchestration uses the dispatcher for every candidate.
- Repair/revision: existing code already uses the shared dispatcher and retains validation.
- Evaluate/Rank: deterministic, no direct OpenAI calls.
- Error policy: sanitized status plus allowlisted reason; timeout, 429 and malformed outputs are not automatically retried or switched to another provider.
- Options: explicit api_key/model/timeout overrides retained; legacy max_retries/sleep accepted but no inference retries performed.

## Validation

Focused protocol and retained FreeModel tests: 71 passed. Complete backend suite: 743 passed, 8 skipped, 1 xfailed. Full frontend suite attempted: six existing form tests fail with ERR_UNSUPPORTED_ESM_URL_SCHEME on Windows; API tests, including place lookup and cost rendering, pass. Live frontend/manifest/input validation: HTTP 200. Live OpenAI gpt-6-luna request: HTTP 401 invalid_api_key; no retries. Environment does not override the file key, which has no whitespace. End-to-end AI verification is blocked by authentication. Existing fixture Evaluate/Rank: HTTP 200; main transport projection: 800000 VND. No claim of successful AI generation.

## Official sources

- https://developers.openai.com/api/docs/models/gpt-6-luna
- https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses
- https://developers.openai.com/api/reference/resources/responses/methods/create

## Outcome

OpenAI provider and configuration implemented. Live inference blocked by the supplied key being rejected by OpenAI. No additional model/provider changes or repeated paid requests attempted. User must supply valid credentials before the authorized live-verification stage can finish. No optional later stages proposed.
