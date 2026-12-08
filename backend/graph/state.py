import operator
from typing import TypedDict, List, Annotated, Optional
from pydantic import BaseModel, Field


# --- ১. Pydantic Structured Output Schemas ---

class WorkflowPlanSchema(BaseModel):
    workflow_category: str = Field(
        description="Category of the enterprise request, e.g., 'Customer Operations', 'Market & Financial Analysis', or 'Incident Response'."
    )
    requires_external_action: bool = Field(
        description="True if the request asks to send an email, create a ticket, or trigger an external action requiring human approval."
    )
    steps: List[str] = Field(
        description="3 to 4 concise, actionable execution steps for the worker agents."
    )


class ProposedActionSchema(BaseModel):
    action_type: str = Field(
        description="Type of enterprise action, e.g., 'CREATE_SUPPORT_TICKET', 'SEND_EXECUTIVE_EMAIL', or 'LOG_COMPLIANCE_ALERT'."
    )
    target: str = Field(
        description="Recipient email, team queue, or system endpoint for the action."
    )
    payload: str = Field(
        description="Complete, ready-to-send content or ticket description."
    )
    risk_level: str = Field(
        description="Estimated operational risk level: 'LOW', 'MEDIUM', or 'HIGH'."
    )


class SupervisorAuditSchema(BaseModel):
    is_approved: bool = Field(
        description="True if the research, calculations, and proposed action are accurate, grounded, and ready for final delivery."
    )
    critique_notes: str = Field(
        description="Brief 1-2 sentence audit note explaining approval or required corrections."
    )
    executive_summary: str = Field(
        description="Clean, structured Markdown executive report summarizing findings, metrics, and actions taken."
    )


# --- ২. LangGraph Observable State ---

class OrchestratorState(TypedDict):
    # ইউজার ইনপুট
    user_request: str

    # ১. Router / Planner আউটপুট
    workflow_category: str
    requires_external_action: bool
    steps: List[str]

    # ২. Worker (Research & Compute) আউটপুট
    worker_findings: str

    # ৩. Action Drafter আউটপুট (Human-in-the-Loop টার্গেট)
    proposed_action: Optional[dict]

    # ৪. Human-in-the-Loop (HITL) অনুমোদন স্টেট
    human_approval: str          # "PENDING" | "APPROVED" | "REJECTED"
    human_feedback: str          # মানুষ কোনো পরিবর্তন চাইলে তার নোট
    executed_action_result: Optional[dict]

    # ৫. Supervisor / Critic ফাইনাল আউটপুট
    final_report: str
    revision_count: int

    # লাইভ অবজারভেবিলিটি ট্রেস (Next.js ড্যাশবোর্ডের জন্য)
    execution_trace: Annotated[List[dict], operator.add]
