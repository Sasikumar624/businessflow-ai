# BusinessFlow AI agent instructions

Read [businessai-agent.md](businessai-agent.md) completely before implementation; it is the approved project guide. Read [docs/sprint.md](docs/sprint.md) to find the first unfinished ticket. Implement only the authorized ticket, inspect existing changes first, and record actual verification evidence in the sprint log.

Non-negotiable rules: keep incremental LLM and hosting spend at ₹0; never enable billing; use synthetic data; keep replay visibly distinct from live inference; require authorized human approval for the exact plan before any business-table writes; never allow the model to execute SQL, send email, approve itself, or choose arbitrary tools. Do not commit secrets, overwrite unrelated work, deploy, push, or perform destructive operations without authorization.

Use small typed changes and preserve the guide's architecture and quality gates. Report only commands and results actually observed. Keep the project status incomplete when a gate is blocked or failing.
