"""Storage cleanup. Keeps TOPICS.md / history forever; deletes old media.
- Serial episode releases (serial-epNN): deleted 7 days after they were made.
- Release (video, audio, script) of a reel: deleted 3 days after it was posted, or 7 days after it was made if it never posted.
- Workflow artifacts older than 2 days, and workflow run logs older than 14 days."""
import datetime, json, subprocess
from . import topics

REPO_ENV = "GITHUB_REPOSITORY"

def gh_api(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if r.returncode != 0:
        print("  gh api failed:", " ".join(args[:3]), r.stderr[:200])
        return None
    return json.loads(r.stdout) if r.stdout.strip() else {}

def main():
    import os
    repo = os.environ[REPO_ENV]
    today = datetime.date.today()
    posted = {e["date"]: e.get("posted", False) for e in topics.load()}
    freed = 0
    # 1. releases
    page = 1
    while True:
        rels = gh_api(f"repos/{repo}/releases?per_page=100&page={page}") or []
        if not rels: break
        for r in rels:
            tag = r["tag_name"]
            if tag.startswith("serial-"):    # serial episodes: uploaded to YouTube by hand, files kept 7 days
                made = datetime.date.fromisoformat(r["created_at"][:10])
                if (today - made).days >= 7:
                    size = sum(a["size"] for a in r.get("assets", []))
                    gh_api("-X", "DELETE", f"repos/{repo}/releases/{r['id']}")
                    gh_api("-X", "DELETE", f"repos/{repo}/git/refs/tags/{tag}")
                    freed += size
                    print(f"Deleted release {tag} ({size/1e6:.1f} MB)")
                continue
            if not tag.startswith("reel-"): continue
            try:
                d = datetime.date.fromisoformat(tag[5:])
            except ValueError:
                continue
            age = (today - d).days
            if (posted.get(tag[5:]) and age >= 3) or age >= 7:
                size = sum(a["size"] for a in r.get("assets", []))
                gh_api("-X", "DELETE", f"repos/{repo}/releases/{r['id']}")
                gh_api("-X", "DELETE", f"repos/{repo}/git/refs/tags/{tag}")
                freed += size
                print(f"Deleted release {tag} ({size/1e6:.1f} MB)")
        page += 1
    # 2. artifacts
    arts = (gh_api(f"repos/{repo}/actions/artifacts?per_page=100") or {}).get("artifacts", [])
    for a in arts:
        made = datetime.datetime.fromisoformat(a["created_at"].replace("Z", "+00:00")).date()
        if (today - made).days >= 2 and not a.get("expired"):
            gh_api("-X", "DELETE", f"repos/{repo}/actions/artifacts/{a['id']}")
            freed += a.get("size_in_bytes", 0)
            print(f"Deleted artifact {a['name']} from {made}")
    # 3. old run logs
    runs = (gh_api(f"repos/{repo}/actions/runs?per_page=100&status=completed") or {}).get("workflow_runs", [])
    n = 0
    for r in runs:
        made = datetime.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).date()
        if (today - made).days >= 14:
            gh_api("-X", "DELETE", f"repos/{repo}/actions/runs/{r['id']}"); n += 1
    print(f"Cleanup done: freed about {freed/1e6:.1f} MB, removed {n} old run logs.")

if __name__ == "__main__":
    main()
