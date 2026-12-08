from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from graph.state import OrchestratorState
from agents.workflow_agents import (
    router_planner_node,
    worker_executor_node,
    action_drafter_node,
    action_executor_node,
    supervisor_critic_node,
)


def route_after_worker(state: OrchestratorState) -> str:
    """
    Worker কাজ শেষ করার পর সিদ্ধান্ত নেয়:
    - যদি বাহ্যিক অ্যাকশন (ইমেইল/টিকিট) প্রয়োজন হয় -> action_drafter
    - নাহলে সরাসরি -> supervisor_critic
    """
    if state.get("requires_external_action", False):
        return "action_drafter"
    return "supervisor_critic"


def route_after_executor(state: OrchestratorState) -> str:
    """
    Human-in-the-Loop অনুমোদনের পর সিদ্ধান্ত নেয়:
    - যদি মানুষ REVISE চায় -> আবার action_drafter-এ ফিরে নতুন ড্রাফট বানাবে (Cyclic Loop)
    - নাহলে -> supervisor_critic-এ গিয়ে ফাইনাল রিপোর্ট তৈরি করবে
    """
    if state.get("human_approval") == "REVISE":
        return "action_drafter"
    return "supervisor_critic"


def build_nexus_graph():
    """
    Enterprise Workflow Graph with:
    1. Conditional Routing
    2. Cyclic Revision Loop
    3. Human-in-the-Loop (interrupt_before=["action_executor"])
    """
    workflow = StateGraph(OrchestratorState)

    # ১. নোডগুলো যুক্ত করা
    workflow.add_node("router_planner", router_planner_node)
    workflow.add_node("worker_executor", worker_executor_node)
    workflow.add_node("action_drafter", action_drafter_node)
    workflow.add_node("action_executor", action_executor_node)
    workflow.add_node("supervisor_critic", supervisor_critic_node)

    # ২. এন্ট্রি পয়েন্ট ও ফ্লো ডিফাইন করা
    workflow.set_entry_point("router_planner")
    workflow.add_edge("router_planner", "worker_executor")

    # Worker-এর পর কন্ডিশনাল রাউটিং
    workflow.add_conditional_edges(
        "worker_executor",
        route_after_worker,
        {
            "action_drafter": "action_drafter",
            "supervisor_critic": "supervisor_critic",
        },
    )

    # Action Drafter-এর পর সরাসরি Action Executor (যেখানে গ্রাফ Interrupt হয়ে মানুষের অনুমোদনের জন্য অপেক্ষা করবে)
    workflow.add_edge("action_drafter", "action_executor")

    # Action Executor-এর পর কন্ডিশনাল লুপ (Revise vs Finalize)
    workflow.add_conditional_edges(
        "action_executor",
        route_after_executor,
        {
            "action_drafter": "action_drafter",
            "supervisor_critic": "supervisor_critic",
        },
    )

    # Supervisor-এর পর গ্রাফ সমাপ্তি
    workflow.add_edge("supervisor_critic", END)

    # ৩. Checkpointer + HITL Interrupt কম্পাইল করা
    memory = MemorySaver()
    app = workflow.compile(
        checkpointer=memory,
        interrupt_before=["action_executor"],
    )
    return app


# সিঙ্গেলটন গ্রাফ ইনস্ট্যান্স (যাতে সব API রিকোয়েস্টে একই MemorySaver থ্রেড স্টেট ধরে রাখে)
nexus_app = build_nexus_graph()
