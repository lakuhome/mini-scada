"""Read a public mini-scada Actions run. No token is required."""
import json
import sys
import urllib.request

run_id = int(sys.argv[1])
url = f"https://api.github.com/repos/lakuhome/mini-scada/actions/runs/{run_id}"


def get(path):
    with urllib.request.urlopen(url + path, timeout=15) as response:
        return json.load(response)


run = get("")
print(run["html_url"])
print(run["name"], run["head_branch"], run["conclusion"])
print("Git commit", run["head_sha"])
for job in get("/jobs")["jobs"]:
    print(job["name"], job["status"], job["conclusion"])
    if job["name"] == "Build mini-poll packages":
        for step in job["steps"]:
            print("  ", step["conclusion"], step["name"])
for artifact in get("/artifacts")["artifacts"]:
    print("artifact", artifact["name"], artifact["size_in_bytes"], "bytes")
