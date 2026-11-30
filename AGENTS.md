# Agents (spec §6.5, §8)

The agent store is `engine/assetforge_engine/agents.py` (table `agents`, activity in `agent_activity`). The UI is the Agents page.

An agent is **data**. Its fields are role, instructions, provider and model override, tools, skills, knowledge access (project/style/global), permissions and retry limit. The engine resolves the agent for each role whenever an AI step runs, and the step appears in that agent's activity log with its provider, duration, success and error.

| Agent | Used for |
|---|---|
| Art Director | Style analysis from reference images; project art direction |
| Concept Artist | Concept images. Reported as skipped until an image provider exists. |
| 3D Artist | Model plans and revisions: toolkit ops only, never code |
| Texture Artist | Material and palette choices in plans and reskins |
| Technical Artist | Triangle budgets, Roblox optimisation, export settings |
| Quality Inspector | Visual review of real renders against the technical report and references |
| Knowledge Manager | Turns approve/reject feedback into proposed guidelines. These are used only after you accept them. |
| Workflow Supervisor | Repair-loop limits and the routing of workflow decisions |

Rules:
- Action permissions are enforced by the engine (`AIPlanner._require`):
  - `plan_models` for planning;
  - `revise_models` for modify and repair;
  - `review_assets` for visual review;
  - `analyze_styles` for style analysis;
  - `write_knowledge` for Knowledge Manager proposals.

  If the agent for a step lacks the permission, the step fails with a clear message. `spend_paid_api` and `approve_assets` are recorded but not yet enforced. Paid API keys are opt-in in Settings, and asset approval is always a user action.
- The retry limit caps the validator-feedback attempts.
- Custom agents can be added with the `custom` role. Each default agent can be reset.
- Agents never get shell or file tools. Each CLI runs with its tools disabled or with a read-only sandbox (see SECURITY.md).

Tests: `engine/tests/test_workflows.py::test_agents_defaults_edit_and_planner_uses_instructions`.
