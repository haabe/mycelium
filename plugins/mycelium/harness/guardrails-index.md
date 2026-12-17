# Guardrails Quick Index

Compact reference for lazy loading. Load full rule from `guardrails.md` only when a trigger matches.

| ID | Level | Trigger condition | One-line rule |
|---|---|---|---|
| G-S1 | BLOCK | Committing, pushing or logging credentials, tokens, keys; typing one into a shell command | No plaintext secret in the repository or a log |
| G-S2 | REVIEW | Solution handles user data or needs system permissions | Run STRIDE threat model first |
| G-S3 | REVIEW | Adding any new data collection point | Privacy by Design assessment required |
| G-S4 | REVIEW | Processing external input (user, API, file, URL) | Validate, sanitize, escape all inputs |
| G-S5 | NUDGE | Collecting any user data | Minimize data; prefer anonymous/aggregated |
| G-S6 | NUDGE | Setting up auth, CORS, sessions, permissions | Secure defaults: opt INTO less security |
| G-S7 | REVIEW | Building user-facing AI interaction | Disclose AI nature (EU AI Act Art 50) |
| G-S8 | NUDGE | Building AI-powered product | Assess EU AI Act risk classification |
| G-D1 | REVIEW | Starting work on a Complex-domain problem | Don't skip discovery; probe-sense-respond |
| G-D2 | NUDGE | Interpreting research findings | Triangulate: 2+ independent evidence types (distinct `source_class`) -- `check_source_independence.py` |
| G-D3 | NUDGE | Designing interview/survey questions | Story-based only; no hypotheticals |
| G-D4 | NUDGE | Validating opportunities in OST | 2+ evidence sources per opportunity -- `check_source_independence.py` |
| G-D5 | NUDGE | Before conducting any research | Run bias checklist first |
| G-D6 | NUDGE | Mapping user needs | Include emotional + social, not just functional |
| G-D7 | NUDGE | User surfaces an idea mid-build | Route to OST now; state where/disposition/scale; challenges resolve visibly |
| G-V1 | REVIEW | Marking any delivery complete | Run validation suite for product type |
| G-V2 | REVIEW | Shipping user-facing work | Check Downe's 15 service principles |
| G-V3 | NUDGE | Creating new code/content | Check for existing implementations first (DRY) |
| G-V4 | NUDGE | Adding features or abstractions | Build only what's needed now (YAGNI) |
| G-V5 | NUDGE | Choosing between approaches | Pick the simplest working solution (KISS) |
| G-V6 | NUDGE | Structuring code architecture | Separate layers; depend on abstractions (SoC) |
| G-V7 | REVIEW | Writing implementation code | Tests alongside, not after |
| G-V8 | REVIEW | Building user-facing interfaces | Accessibility built in: semantic HTML, ARIA, keyboard, contrast |
| G-V9 | REVIEW | Designing user flows | Error, empty, and loading states designed |
| G-V10 | REVIEW | Completing user-facing interface | Nielsen's 10 heuristics checked |
| G-V11 | REVIEW | Starting any delivery work | Declare 1-3 measurable success criteria first |
| G-L1 | REVIEW | Moving leaf to L4 delivery | Four Risks + ICE + assumptions must be done |
| G-L2 | REVIEW | Delivering a GIST idea (L4) | Must trace to a validated-assumption OST leaf; the bank itself takes any idea |
| G-L3 | NUDGE | Archiving a solution | Check if it serves an unexamined segment |
| G-P1 | REVIEW | Any decision a diamond records | Update canvas files |
| G-P2 | NUDGE | Evaluating progress | Check all 5 BVSSH dimensions |
| G-P3 | NUDGE | Logging a decision | Cite the theory that informed it |
| G-P4 | REVIEW | Any significant decision | Log in decision-log.md |
| G-P5 | BLOCK | Starting any implementation task | Read corrections.md first |
| G-P6 | NUDGE | Major transition (L2->L3, L3->L4) | Play devil's advocate first |
| G-P7 | REVIEW | Completing any batch of changes | Close the loop: verify, log corrections, log patterns |
| G-M1 | REVIEW | Writing decision log at L5 | No promotional language in decision log |
| G-M2 | NUDGE | Launching to users | Test ideas responsibly — select users first, not all |
