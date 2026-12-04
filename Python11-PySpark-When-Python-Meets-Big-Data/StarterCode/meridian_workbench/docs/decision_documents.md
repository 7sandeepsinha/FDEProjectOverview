# ADR, RFC or design document?

Choose by the decision and by who must agree to it.

| | ADR | RFC | Design document |
| --- | --- | --- | --- |
| Question it answers | What did we decide, and why? | Should we do this? What do you think? | How will the whole thing work? |
| When | After the decision is made, or as the last step of making it | Before the decision, while others can still change it | Before building something large |
| Audience | The next engineer, and anyone asking why | The people who will be affected and must agree | The engineers who will build and review it |
| Length | One page | Two to five pages | As long as the system needs |
| Ends with | Consequences, and when to look again | A decision, or a clear no | A plan others can build from |
| Example here | ADR 0001: the LLM client port | "Should Friday's run use a second provider?" sent to the ops lead | The Workbench as a service, with queues and workers |

An RFC often ends in an ADR. A design document often contains several ADRs. If you cannot say what
was decided in one sentence, you are writing an RFC or a design, not an ADR.
