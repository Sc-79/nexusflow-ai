import sys
import json
import subprocess
from datetime import datetime, timezone
from langchain_core.tools import tool
from ddgs import DDGS


@tool
def live_web_search(query: str) -> str:
    """
    Search the web for real-time market intelligence, competitor updates, or operational context.
    """
    try:
        results = DDGS().text(query, max_results=4)
        if not results:
            return "No relevant web results found."
        formatted = [
            f"- {r.get('title', 'Result')}: {r.get('body', '')}"
            for r in results
        ]
        return "\n".join(formatted)
    except Exception as e:
        return f"Web search error: {str(e)}"


@tool
def run_python_analysis(code: str) -> str:
    """
    Execute standalone Python code in an isolated subprocess with a 15-second timeout
    for financial math, SLA metrics, or data aggregation. Always print() the final output.
    """
    try:
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            return f"Execution Error:\n{proc.stderr.strip()}"
        output = proc.stdout.strip()
        return output if output else "Code executed successfully with no printed output."
    except subprocess.TimeoutExpired:
        return "Execution Error: Script timed out after 15 seconds."
    except Exception as e:
        return f"Execution Error: {str(e)}"


def execute_approved_enterprise_action(action_type: str, target: str, payload: str) -> dict:
    """
    Human-in-the-Loop (HITL) অনুমোদনের পর এন্টারপ্রাইজ অ্যাকশন (যেমন Support Ticket, Executive Email, বা Incident Alert)
    নিরাপদভাবে এক্সিকিউট করে এবং একটি অডিট রেকর্ড রিটার্ন করে।
    """
    timestamp = datetime.now(timezone.utc).isoformat()
    record = {
        "status": "EXECUTED",
        "timestamp_utc": timestamp,
        "action_type": action_type,
        "target": target,
        "payload": payload,
        "audit_id": f"NXF-{abs(hash(timestamp + target)) % 100000:05d}",
    }
    print(f"[Enterprise Action Executor] {json.dumps(record)}")
    return record
