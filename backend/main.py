import os
import json
import uuid
from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

from graph.orchestrator import nexus_app

app = FastAPI(
    title="NexusFlow Enterprise Orchestrator API",
    description="Production-grade Multi-Agent Workflow Engine with Real-time SSE Observability and Human-in-the-Loop Gating",
    version="1.0.0",
)

# Next.js ফ্রন্টএন্ড (localhost:3000) থেকে রিকোয়েস্ট অ্যালাউ করার জন্য CORS কনফিগারেশন
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WorkflowStartRequest(BaseModel):
    user_request: str
    api_key: Optional[str] = None


class WorkflowResumeRequest(BaseModel):
    thread_id: str
    decision: str  # "APPROVED" | "REJECTED" | "REVISE"
    feedback: Optional[str] = ""


def format_sse(event_type: str, data: dict) -> str:
    """Server-Sent Events (SSE) ফরম্যাটে ডেটা প্যাক করে।"""
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def serialize_state(state_values: dict) -> dict:
    """LangGraph স্টেট থেকে ফ্রন্টএন্ডের জন্য নিরাপদ JSON স্ন্যাপশট তৈরি করে।"""
    return {
        "user_request": state_values.get("user_request", ""),
        "workflow_category": state_values.get("workflow_category", ""),
        "requires_external_action": state_values.get("requires_external_action", False),
        "steps": state_values.get("steps", []),
        "worker_findings": state_values.get("worker_findings", ""),
        "proposed_action": state_values.get("proposed_action"),
        "human_approval": state_values.get("human_approval", "PENDING"),
        "human_feedback": state_values.get("human_feedback", ""),
        "executed_action_result": state_values.get("executed_action_result"),
        "final_report": state_values.get("final_report", ""),
        "execution_trace": state_values.get("execution_trace", []),
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "online",
        "service": "NexusFlow Orchestrator",
        "nodes": list(nexus_app.nodes.keys()),
    }


@app.post("/api/workflow/stream")
def start_workflow_stream(req: WorkflowStartRequest):
    if req.api_key and req.api_key.strip():
        os.environ["GROQ_API_KEY"] = req.api_key.strip()

    if not os.getenv("GROQ_API_KEY"):
        raise HTTPException(status_code=400, detail="GROQ_API_KEY is not configured.")

    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 15}

    initial_state = {
        "user_request": req.user_request,
        "workflow_category": "",
        "requires_external_action": False,
        "steps": [],
        "worker_findings": "",
        "proposed_action": None,
        "human_approval": "PENDING",
        "human_feedback": "",
        "executed_action_result": None,
        "final_report": "",
        "revision_count": 0,
        "execution_trace": [],
    }

    def event_generator():
        yield format_sse("session_started", {"thread_id": thread_id})
        try:
            for event in nexus_app.stream(initial_state, config=config, stream_mode="updates"):
                for node_name, node_output in event.items():
                    snapshot = nexus_app.get_state(config)
                    yield format_sse(
                        "node_update",
                        {
                            "thread_id": thread_id,
                            "node": node_name,
                            "state": serialize_state(snapshot.values),
                        },
                    )

            # গ্রাফ শেষ হলো নাকি Human-in-the-Loop-এ পজ হয়ে আছে তা চেক করা
            final_snapshot = nexus_app.get_state(config)
            next_nodes = list(final_snapshot.next)

            if "action_executor" in next_nodes:
                yield format_sse(
                    "paused_for_approval",
                    {
                        "thread_id": thread_id,
                        "pending_node": "action_executor",
                        "state": serialize_state(final_snapshot.values),
                    },
                )
            else:
                yield format_sse(
                    "completed",
                    {
                        "thread_id": thread_id,
                        "state": serialize_state(final_snapshot.values),
                    },
                )
        except Exception as e:
            yield format_sse("error", {"thread_id": thread_id, "message": str(e)})

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/workflow/resume")
def resume_workflow_stream(req: WorkflowResumeRequest):
    decision = req.decision.upper()
    if decision not in {"APPROVED", "REJECTED", "REVISE"}:
        raise HTTPException(status_code=400, detail="Decision must be APPROVED, REJECTED, or REVISE.")

    config = {"configurable": {"thread_id": req.thread_id}, "recursion_limit": 15}
    snapshot = nexus_app.get_state(config)

    if not snapshot or not snapshot.values:
        raise HTTPException(status_code=404, detail="Workflow thread not found or expired.")

    # মানুষের সিদ্ধান্ত ও ফিডব্যাক চেকপয়েন্টার স্টেটে আপডেট করা
    nexus_app.update_state(
        config,
        {
            "human_approval": decision,
            "human_feedback": req.feedback or "",
        },
    )

    def resume_generator():
        try:
            # None পাস করলে LangGraph ঠিক যেখান থেকে পজ হয়েছিল সেখান থেকেই পুনরায় শুরু করে
            for event in nexus_app.stream(None, config=config, stream_mode="updates"):
                for node_name, _ in event.items():
                    current_snap = nexus_app.get_state(config)
                    yield format_sse(
                        "node_update",
                        {
                            "thread_id": req.thread_id,
                            "node": node_name,
                            "state": serialize_state(current_snap.values),
                        },
                    )

            final_snapshot = nexus_app.get_state(config)
            next_nodes = list(final_snapshot.next)

            if "action_executor" in next_nodes:
                yield format_sse(
                    "paused_for_approval",
                    {
                        "thread_id": req.thread_id,
                        "pending_node": "action_executor",
                        "state": serialize_state(final_snapshot.values),
                    },
                )
            else:
                yield format_sse(
                    "completed",
                    {
                        "thread_id": req.thread_id,
                        "state": serialize_state(final_snapshot.values),
                    },
                )
        except Exception as e:
            yield format_sse("error", {"thread_id": req.thread_id, "message": str(e)})

    return StreamingResponse(resume_generator(), media_type="text/event-stream")
