"""What the example scripts share: sign in, create agents and workflows, run and wait.

Settings come from the environment: MAO_URL (default http://localhost:8001),
MAO_EMAIL (default admin@example.com), MAO_PASSWORD (required) and MAO_MODEL,
an Ollama model imported under LLM Models (default llama3.2).
"""
import os
import sys
import time

import requests

MODEL = os.environ.get("MAO_MODEL", "llama3.2")
STOPPED = ("completed", "failed", "cancelled", "blocked", "awaiting_approval")


def agent_body(name, description, prompt, agent_type="conversational", **config):
    """An agent on the local model. Extra keyword arguments go into its config."""
    return {"name": name, "description": description, "type": agent_type, "status": "active",
            "version": "1.0", "system_prompt": prompt,
            "config": {"llm_provider": "ollama", "model_name": MODEL, "model": MODEL,
                       "temperature": 0.4, "max_tokens": 600, **config}}


def node(node_id, node_type, label, x, y, agent_id=None, config=None):
    return {"node_id": node_id, "node_type": node_type, "label": label, "agent_id": agent_id,
            "position_x": x, "position_y": y, "config": config or {}}


def edge(source, target, label=None, rules=None):
    """A connection. With rules it is only taken when all of them match the source's output."""
    return {"edge_id": f"e-{source}-{target}", "source_node_id": source, "target_node_id": target,
            "label": label, "condition": {"logic": "AND", "rules": rules} if rules else None}


class Client:
    def __init__(self):
        if not os.environ.get("MAO_PASSWORD"):
            sys.exit("Set MAO_PASSWORD to the password you sign in with.")
        self.base = os.environ.get("MAO_URL", "http://localhost:8001").rstrip("/") + "/api/v1"
        self.session = requests.Session()
        tokens = self.call("POST", "/auth/login", {
            "email": os.environ.get("MAO_EMAIL", "admin@example.com"),
            "password": os.environ["MAO_PASSWORD"],
        })
        self.session.headers["Authorization"] = f"Bearer {tokens['access_token']}"

    def call(self, method, path, body=None):
        response = self.session.request(method, self.base + path, json=body, timeout=60)
        if not response.ok:
            sys.exit(f"{method} {path} failed with {response.status_code}: {response.text}")
        return response.json()

    def _find_or_create(self, path, body):
        """Names are unique, so a second run reuses what the first one created."""
        found = next((item for item in self.call("GET", path) if item["name"] == body["name"]), None)
        return (found or self.call("POST", path, body))["id"]

    def agent(self, *args, **config):
        return self._find_or_create("/agents", agent_body(*args, **config))

    def workflow(self, body):
        chain_id = self._find_or_create("/chains", body)
        print(f"Workflow {chain_id}: open it under Workflows to see the graph.")
        return chain_id

    def run(self, chain_id, message):
        return self.call("POST", f"/chains/{chain_id}/execute", {"input_data": {"message": message}})["id"]

    def wait(self, execution_id, until=STOPPED, seconds=600):
        """Poll until the run has one of the given statuses, then return the whole run."""
        deadline = time.time() + seconds
        while self.call("GET", f"/chains/executions/{execution_id}/status")["status"] not in until:
            if time.time() > deadline:
                sys.exit(f"Run {execution_id} is still going after {seconds} seconds.")
            time.sleep(2)
        run = self.call("GET", f"/chains/executions/{execution_id}")
        print("Status:", run["status"])
        if run["error_message"]:
            print("Reason:", run["error_message"])
        return run
