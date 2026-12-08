import os
import time
from dotenv import load_dotenv
from groq import Groq
from langchain_groq import ChatGroq
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage

from graph.state import (
    OrchestratorState,
    WorkflowPlanSchema,
    ProposedActionSchema,
    SupervisorAuditSchema,
)
from tools.enterprise_tools import (
    live_web_search,
    run_python_analysis,
    execute_approved_enterprise_action,
)

load_dotenv()


def init_routed_llms():
    """
    Multi-Model Routing with dynamic Groq model discovery:
    - fast_llm: দ্রুত রাউটিং ও প্ল্যানিংয়ের জন্য (Low latency)
    - smart_llm: গভীর রিসার্চ, টুল কলিং এবং এক্সিকিউটিভ অডিটিংয়ের জন্য (High reasoning)
    """
    fast_candidates = ["openai/gpt-oss-20b", "llama-3.1-8b-instant", "openai/gpt-oss-120b"]
    smart_candidates = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "openai/gpt-oss-20b"]

    active_ids = set()
    try:
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))
        active_ids = {m.id for m in client.models.list().data}
    except Exception:
        pass

    fast_model = next((m for m in fast_candidates if m in active_ids), "openai/gpt-oss-20b")
    smart_model = next((m for m in smart_candidates if m in active_ids), "openai/gpt-oss-120b")

    print(f"[NexusFlow Router] Fast Model: {fast_model} | Smart Model: {smart_model}")
    return (
        ChatGroq(model=fast_model, temperature=0.1, max_tokens=8192),
        ChatGroq(model=smart_model, temperature=0.2, max_tokens=8192),
        fast_model,
        smart_model,
    )


_LLM_CACHE = None

def get_llms():
    global _LLM_CACHE
    if _LLM_CACHE is None:
        _LLM_CACHE = init_routed_llms()
    return _LLM_CACHE


def make_trace(node: str, model: str, start_time: float, status: str, summary: str) -> dict:
    """Next.js অবজারভেবিলিটি ড্যাশবোর্ডের জন্য টেলিমেট্রি অবজেক্ট তৈরি করে।"""
    latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
    return {
        "node": node,
        "model": model,
        "latency_ms": latency_ms,
        "status": status,
        "summary": summary,
    }


# --- AGENT 1: ROUTER & WORKFLOW PLANNER ---
def router_planner_node(state: OrchestratorState) -> dict:
    t0 = time.perf_counter()
    print("\n[Agent 1: Router & Planner] Classifying workflow and determining HITL gating...")
    fast_llm, _, FAST_MODEL_NAME, _ = get_llms(); structured_llm = fast_llm.with_structured_output(WorkflowPlanSchema, method="json_mode")

    prompt = (
        "You are an Enterprise Workflow Orchestrator. Analyze the user's operational request.\n"
        "1. Classify the `workflow_category`.\n"
        "2. Set `requires_external_action` to true ONLY if the user explicitly asks to send an email, create a support/incident ticket, or notify a team/person.\n"
        "3. Break the task into 3-4 clear `steps`.\n"
        'Respond strictly in valid JSON matching: {"workflow_category": str, "requires_external_action": bool, "steps": [str]}.\n\n'
        f"User Request:\n{state['user_request']}"
    )

    result = structured_llm.invoke([HumanMessage(content=prompt)])
    trace = make_trace(
        node="Router & Planner",
        model=FAST_MODEL_NAME,
        start_time=t0,
        status="COMPLETED",
        summary=f"Category: {result.workflow_category} | External Action Gated: {result.requires_external_action}",
    )

    return {
        "workflow_category": result.workflow_category,
        "requires_external_action": result.requires_external_action,
        "steps": result.steps,
        "revision_count": 0,
        "execution_trace": [trace],
    }


# --- AGENT 2: AUTONOMOUS WORKER (TOOL-CALLING RESEARCH & PYTHON COMPUTE) ---
def worker_executor_node(state: OrchestratorState) -> dict:
    t0 = time.perf_counter()
    print("\n[Agent 2: Autonomous Worker] Executing research and Python calculations...")
    tools = [live_web_search, run_python_analysis]
    _, smart_llm, _, SMART_MODEL_NAME = get_llms(); llm_with_tools = smart_llm.bind_tools(tools)

    steps_str = "\n".join([f"- {s}" for s in state.get("steps", [])])
    feedback_note = ""
    if state.get("human_feedback"):
        feedback_note = f"\nHuman Reviewer Feedback to incorporate: {state['human_feedback']}"

    messages = [
        SystemMessage(
            content=(
                "You are an Autonomous Enterprise Analyst. Execute the workflow steps accurately.\n"
                "- Use `live_web_search` if you need live market, company, or news data.\n"
                "- Use `run_python_analysis` for exact math, percentages, SLA metrics, or aggregations (always print() results).\n"
                "- After gathering tool results, synthesize a clear, factual data brief."
            )
        ),
        HumanMessage(
            content=(
                f"Request: {state['user_request']}\n"
                f"Category: {state.get('workflow_category', '')}\n"
                f"Execution Steps:\n{steps_str}{feedback_note}"
            )
        ),
    ]

    tools_used = []
    for _ in range(3):
        ai_msg = llm_with_tools.invoke(messages)
        messages.append(ai_msg)
        if not ai_msg.tool_calls:
            break
        for tc in ai_msg.tool_calls:
            tool_name = tc["name"]
            tools_used.append(tool_name)
            print(f"   [Worker Tool Call] {tool_name} -> {tc['args']}")
            if tool_name == "live_web_search":
                obs = live_web_search.invoke(tc["args"])
            elif tool_name == "run_python_analysis":
                obs = run_python_analysis.invoke(tc["args"])
            else:
                obs = f"Unknown tool: {tool_name}"
            messages.append(ToolMessage(content=str(obs), tool_call_id=tc["id"]))

    findings = messages[-1].content
    tool_summary = f"Tools invoked: {', '.join(set(tools_used))}" if tools_used else "Direct analytical synthesis"
    trace = make_trace(
        node="Autonomous Worker",
        model=SMART_MODEL_NAME,
        start_time=t0,
        status="COMPLETED",
        summary=tool_summary,
    )

    return {
        "worker_findings": findings,
        "execution_trace": [trace],
    }


# --- AGENT 3: ENTERPRISE ACTION DRAFTER (PREPARES PAYLOAD FOR HUMAN APPROVAL) ---
def action_drafter_node(state: OrchestratorState) -> dict:
    t0 = time.perf_counter()
    print("\n[Agent 3: Action Drafter] Drafting enterprise action payload for Human-in-the-Loop approval...")
    fast_llm, _, FAST_MODEL_NAME, _ = get_llms(); structured_llm = fast_llm.with_structured_output(ProposedActionSchema, method="json_mode")

    feedback_note = ""
    if state.get("human_feedback"):
        feedback_note = f"\nIMPORTANT — Human Operator requested these changes: {state['human_feedback']}\n"

    prompt = (
        "You are an Enterprise Operations Specialist. Based on the user request and worker findings, "
        "draft the exact external action (ticket, email, or alert) to be queued for human approval.\n"
        'Respond strictly in valid JSON matching: {"action_type": str, "target": str, "payload": str, "risk_level": "LOW" | "MEDIUM" | "HIGH"}.\n\n'
        f"User Request: {state['user_request']}\n"
        f"Worker Findings:\n{state.get('worker_findings', '')}\n"
        f"{feedback_note}"
    )

    result = structured_llm.invoke([HumanMessage(content=prompt)])
    action_dict = result.model_dump()

    trace = make_trace(
        node="Action Drafter",
        model=FAST_MODEL_NAME,
        start_time=t0,
        status="AWAITING_APPROVAL",
        summary=f"Prepared {result.action_type} -> {result.target} (Risk: {result.risk_level})",
    )

    return {
        "proposed_action": action_dict,
        "human_approval": "PENDING",
        "execution_trace": [trace],
    }


# --- NODE 3.5: HUMAN APPROVAL EXECUTION GATE (RUNS AFTER INTERRUPT RESUME) ---
def action_executor_node(state: OrchestratorState) -> dict:
    t0 = time.perf_counter()
    approval = state.get("human_approval", "APPROVED")
    action = state.get("proposed_action") or {}

    if approval == "APPROVED" and action:
        print("\n[Action Executor] Human APPROVED action. Executing now...")
        exec_result = execute_approved_enterprise_action(
            action_type=action.get("action_type", "GENERAL_ACTION"),
            target=action.get("target", "ops-queue"),
            payload=action.get("payload", ""),
        )
        trace = make_trace(
            node="Action Executor",
            model="Deterministic Tool",
            start_time=t0,
            status="EXECUTED",
            summary=f"Audit ID {exec_result['audit_id']} dispatched to {exec_result['target']}",
        )
        return {
            "executed_action_result": exec_result,
            "execution_trace": [trace],
        }

    print("\n[Action Executor] Human REJECTED external dispatch. Skipping execution safely.")
    trace = make_trace(
        node="Action Executor",
        model="Policy Gate",
        start_time=t0,
        status="SKIPPED_BY_HUMAN",
        summary="External action blocked per human operator decision.",
    )
    return {
        "executed_action_result": {"status": "CANCELLED_BY_HUMAN"},
        "execution_trace": [trace],
    }


# --- AGENT 4: SUPERVISOR & EXECUTIVE CRITIC ---
def supervisor_critic_node(state: OrchestratorState) -> dict:
    t0 = time.perf_counter()
    print("\n[Agent 4: Supervisor & Critic] Auditing workflow outputs and compiling final report...")
    _, smart_llm, _, SMART_MODEL_NAME = get_llms(); structured_llm = smart_llm.with_structured_output(SupervisorAuditSchema, method="json_mode")
    current_rev = state.get("revision_count", 0)

    action_status = state.get("executed_action_result") or "No external action required."

    prompt = (
        "You are an Executive AI Supervisor. Review the worker's research/calculations and the action execution status.\n"
        "1. Verify that the response directly answers the user's request with clear numbers/facts.\n"
        "2. Compile a polished, executive-ready Markdown summary (`executive_summary`).\n"
        'Respond strictly in valid JSON matching: {"is_approved": bool, "critique_notes": str, "executive_summary": str}.\n\n'
        f"User Request: {state['user_request']}\n"
        f"Workflow Category: {state.get('workflow_category', '')}\n"
        f"Worker Findings:\n{state.get('worker_findings', '')}\n"
        f"External Action Status: {action_status}"
    )

    result = structured_llm.invoke([HumanMessage(content=prompt)])
    trace = make_trace(
        node="Supervisor & Critic",
        model=SMART_MODEL_NAME,
        start_time=t0,
        status="APPROVED" if result.is_approved else "NEEDS_REVISION",
        summary=result.critique_notes,
    )

    return {
        "final_report": result.executive_summary,
        "revision_count": current_rev + 1,
        "execution_trace": [trace],
    }

