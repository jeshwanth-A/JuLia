"""GitHub plugin. System-trust reads of plugin.github.* settings, PAT from Options."""

from __future__ import annotations

import base64
import json
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

_ADDED: List[str] = []

_PLUGIN_SETTINGS_KEY = "github"

_DEFAULT_BASE_URL = "https://api.github.com"
_API_VERSION = "2022-11-28"
_TIMEOUT_SECONDS = 20


class GitHubHTTPError(RuntimeError):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


def _text(value: Any) -> str:
    return str(value or "").strip()


def _settings_get(manager: Any, key: str, default: Any = "") -> Any:
    registry = getattr(manager, "settings_registry", None)
    if registry is not None and hasattr(registry, "get"):
        try:
            return registry.get(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    plugin_manager = getattr(manager, "plugin_manager", None)
    getter = getattr(plugin_manager, "get_setting", None)
    if callable(getter):
        try:
            return getter(f"plugin.{_PLUGIN_SETTINGS_KEY}.{key}", default)
        except Exception:
            return default
    return default


def _timeout(manager: Any) -> float:
    try:
        return max(5.0, min(120.0, float(_settings_get(manager, "timeout_seconds", _TIMEOUT_SECONDS))))
    except Exception:
        return float(_TIMEOUT_SECONDS)


def _resolve_repo(args: Dict[str, Any], manager: Any) -> "tuple[str, str]":
    owner = _text(args.get("owner")) or _text(_settings_get(manager, "default_owner", ""))
    repo = _text(args.get("repo")) or _text(_settings_get(manager, "default_repo", ""))
    full = _text(args.get("full_name")) or _text(args.get("repository"))
    if full and "/" in full and (not owner or not repo):
        head, _, tail = full.partition("/")
        owner = owner or head.strip()
        repo = repo or tail.strip()
    if not owner or not repo:
        raise ValueError("owner/repo (or full_name 'owner/repo') is required.")
    return owner, repo


def _request(
    manager: Any,
    method: str,
    path: str,
    *,
    query: Optional[Dict[str, Any]] = None,
    body: Optional[Dict[str, Any]] = None,
    raw_base: str = "",
) -> Any:
    token = _text(_settings_get(manager, "token", ""))
    if not token:
        raise RuntimeError("GitHub token is not set (Options > Agent > GitHub). Paste a fine-grained or classic PAT.")
    base = _text(raw_base) or _text(_settings_get(manager, "base_url", _DEFAULT_BASE_URL)) or _DEFAULT_BASE_URL
    base = base.rstrip("/")
    url = f"{base}{path}"
    if query:
        flat = {k: v for k, v in query.items() if v not in (None, "")}
        if flat:
            encoded = urllib.parse.urlencode({k: str(v) for k, v in flat.items()}, doseq=True)
            url = f"{url}?{encoded}"
    data: Optional[bytes] = None
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": _API_VERSION,
        "User-Agent": "JuLia-GitHub-Plugin/1.0",
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=_timeout(manager)) as response:
            payload = response.read()
            if not payload:
                return {}
            try:
                return json.loads(payload.decode("utf-8"))
            except Exception:
                return {"raw": payload.decode("utf-8", errors="ignore")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:2000]
        try:
            parsed = json.loads(detail or "{}")
            message = _text(parsed.get("message")) or f"HTTP {exc.code}"
        except Exception:
            message = f"HTTP {exc.code}: {detail[:300]}"
        raise GitHubHTTPError(f"GitHub {method.upper()} {path} failed: {message}", exc.code) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"GitHub request failed: {exc.reason}") from exc


def _require(args: Dict[str, Any], *names: str) -> None:
    missing = [name for name in names if not _text(args.get(name))]
    if missing:
        raise ValueError(f"Missing required parameter(s): {', '.join(missing)}")


def register(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    before = set(getattr(manager, "registry", {}).keys())

    try:
        from tools.contracts import ParamSchema, ToolDefinition
    except ImportError:  # pragma: no cover - package import fallback
        from harness.fora.tools.contracts import ParamSchema, ToolDefinition

    def s(desc: str, required: bool = False, default: Any = None) -> ParamSchema:
        return ParamSchema(type="string", description=desc, required=required, default=default)

    def i(desc: str, default: Any = None) -> ParamSchema:
        return ParamSchema(type="integer", description=desc, default=default)

    def _owner_repo_params(extra: Optional[Dict[str, ParamSchema]] = None) -> Dict[str, ParamSchema]:
        params: Dict[str, ParamSchema] = {
            "owner": s("Repo owner (falls back to default_owner)"),
            "repo": s("Repo name (falls back to default_repo)"),
            "full_name": s("Alt: 'owner/repo' instead of owner+repo"),
        }
        if extra:
            params.update(extra)
        return params

    def h_get_repo(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        return _request(manager, "GET", f"/repos/{owner}/{repo}")

    def h_list_issues(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        query = {
            "state": _text(args.get("state")) or "open",
            "per_page": args.get("per_page", 20),
            "page": args.get("page", 1),
            "sort": _text(args.get("sort")) or "updated",
            "direction": _text(args.get("direction")) or "desc",
        }
        if _text(args.get("labels")):
            query["labels"] = _text(args.get("labels"))
        if _text(args.get("creator")):
            query["creator"] = _text(args.get("creator"))
        if _text(args.get("assignee")):
            query["assignee"] = _text(args.get("assignee"))
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/issues", query=query)}

    def h_get_issue(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "issue_number")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/issues/{_text(args.get('issue_number'))}")

    def h_create_issue(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "title")
        body: Dict[str, Any] = {"title": _text(args.get("title"))}
        if _text(args.get("body")):
            body["body"] = str(args.get("body"))
        if _text(args.get("labels")):
            body["labels"] = [_t.strip() for _t in str(args.get("labels")).split(",") if _t.strip()]
        if _text(args.get("assignees")):
            body["assignees"] = [_t.strip() for _t in str(args.get("assignees")).split(",") if _t.strip()]
        if _text(args.get("milestone")):
            try:
                body["milestone"] = int(str(args.get("milestone")).strip())
            except ValueError:
                pass
        return _request(manager, "POST", f"/repos/{owner}/{repo}/issues", body=body)

    def h_update_issue(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "issue_number")
        body: Dict[str, Any] = {}
        for key in ("title", "body", "state", "state_reason"):
            if _text(args.get(key)):
                body[key] = _text(args.get(key))
        if _text(args.get("labels")):
            body["labels"] = [_t.strip() for _t in str(args.get("labels")).split(",") if _t.strip()]
        if _text(args.get("assignees")):
            body["assignees"] = [_t.strip() for _t in str(args.get("assignees")).split(",") if _t.strip()]
        if _text(args.get("milestone")):
            try:
                body["milestone"] = int(str(args.get("milestone")).strip())
            except ValueError:
                pass
        if not body:
            raise ValueError("Nothing to update: pass title/body/state/labels/assignees/milestone.")
        return _request(manager, "PATCH", f"/repos/{owner}/{repo}/issues/{_text(args.get('issue_number'))}", body=body)

    def h_list_issue_comments(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "issue_number")
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/issues/{_text(args.get('issue_number'))}/comments",
                                   query={"per_page": args.get("per_page", 30), "page": args.get("page", 1)})}

    def h_create_issue_comment(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "issue_number", "body")
        return _request(manager, "POST", f"/repos/{owner}/{repo}/issues/{_text(args.get('issue_number'))}/comments",
                        body={"body": str(args.get("body"))})

    def h_list_pulls(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/pulls",
                                   query={"state": _text(args.get("state")) or "open",
                                          "per_page": args.get("per_page", 20),
                                          "page": args.get("page", 1),
                                          "sort": _text(args.get("sort")) or "updated",
                                          "direction": _text(args.get("direction")) or "desc",
                                          "base": _text(args.get("base")) or None,
                                          "head": _text(args.get("head")) or None})}

    def h_get_pull(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "pull_number")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/pulls/{_text(args.get('pull_number'))}")

    def h_create_pull(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "head", "base")
        body: Dict[str, Any] = {"head": _text(args.get("head")), "base": _text(args.get("base"))}
        if _text(args.get("title")):
            body["title"] = _text(args.get("title"))
        if _text(args.get("body")):
            body["body"] = str(args.get("body"))
        if args.get("draft") in (True, False):
            body["draft"] = bool(args.get("draft"))
        if args.get("maintainer_can_modify") in (True, False):
            body["maintainer_can_modify"] = bool(args.get("maintainer_can_modify"))
        if not _text(args.get("title")) and not _text(args.get("issue")):
            raise ValueError("title (or issue number) is required to create a pull request.")
        if _text(args.get("issue")):
            try:
                body["issue"] = int(_text(args.get("issue")))
            except ValueError as exc:
                raise ValueError("issue must be an integer issue number.") from exc
        return _request(manager, "POST", f"/repos/{owner}/{repo}/pulls", body=body)

    def h_merge_pull(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "pull_number")
        body: Dict[str, Any] = {}
        if _text(args.get("commit_title")):
            body["commit_title"] = _text(args.get("commit_title"))
        if _text(args.get("commit_message")):
            body["commit_message"] = str(args.get("commit_message"))
        if _text(args.get("merge_method")):
            body["merge_method"] = _text(args.get("merge_method"))
        if _text(args.get("sha")):
            body["sha"] = _text(args.get("sha"))
        return _request(manager, "PUT", f"/repos/{owner}/{repo}/pulls/{_text(args.get('pull_number'))}/merge", body=body)

    def h_list_pull_files(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "pull_number")
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/pulls/{_text(args.get('pull_number'))}/files",
                                   query={"per_page": args.get("per_page", 30), "page": args.get("page", 1)})}

    def h_list_pull_commits(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "pull_number")
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/pulls/{_text(args.get('pull_number'))}/commits",
                                   query={"per_page": args.get("per_page", 30), "page": args.get("page", 1)})}

    def h_create_pull_review(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "pull_number")
        body: Dict[str, Any] = {}
        if _text(args.get("event")):
            body["event"] = _text(args.get("event")).upper()
        if _text(args.get("body")):
            body["body"] = str(args.get("body"))
        if _text(args.get("commit_id")):
            body["commit_id"] = _text(args.get("commit_id"))
        return _request(manager, "POST", f"/repos/{owner}/{repo}/pulls/{_text(args.get('pull_number'))}/reviews", body=body)

    def h_list_commits(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        query: Dict[str, Any] = {"per_page": args.get("per_page", 20), "page": args.get("page", 1)}
        for key in ("sha", "path", "author", "since", "until"):
            if _text(args.get(key)):
                query[key] = _text(args.get(key))
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/commits", query=query)}

    def h_get_commit(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "sha")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/commits/{_text(args.get('sha'))}")

    def h_compare(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "basehead")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/compare/{urllib.parse.quote(_text(args.get('basehead')), safe='')}")

    def h_list_branches(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/branches",
                                   query={"per_page": args.get("per_page", 30), "page": args.get("page", 1),
                                          "protected": args.get("protected")})}

    def h_get_branch(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "branch")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/branches/{urllib.parse.quote(_text(args.get('branch')), safe='')}")

    def h_create_branch(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "branch", "sha")
        return _request(manager, "POST", f"/repos/{owner}/{repo}/git/refs", body={"ref": f"refs/heads/{_text(args.get('branch'))}", "sha": _text(args.get("sha"))})

    def h_get_content(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "path")
        query: Dict[str, Any] = {}
        if _text(args.get("ref")):
            query["ref"] = _text(args.get("ref"))
        payload = _request(manager, "GET", f"/repos/{owner}/{repo}/contents/{urllib.parse.quote(_text(args.get('path')).lstrip('/'), safe='/')}", query=query)
        if isinstance(payload, dict) and payload.get("type") == "file" and payload.get("encoding") == "base64":
            try:
                text = base64.b64decode(payload.get("content") or "").decode("utf-8", errors="ignore")
            except Exception:
                text = ""
            max_chars = args.get("max_chars", 12000)
            try:
                max_chars = max(512, min(200000, int(max_chars or 12000)))
            except (TypeError, ValueError):
                max_chars = 12000
            truncated = len(text) > max_chars
            return {**payload, "decoded": text[:max_chars] + ("\n..." if truncated else ""), "truncated": truncated}
        return payload

    def h_create_or_update_file(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "path", "content", "message")
        try:
            current = _request(manager, "GET", f"/repos/{owner}/{repo}/contents/{urllib.parse.quote(_text(args.get('path')).lstrip('/'), safe='/')}",
                               query={"ref": _text(args.get("branch"))} if _text(args.get("branch")) else None)
            sha = current.get("sha") if isinstance(current, dict) else None
        except GitHubHTTPError as exc:
            if exc.status != 404:
                raise
            sha = None
        try:
            raw = str(args.get("content"))
            encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
        except Exception as exc:
            raise ValueError("content must be UTF-8 text.") from exc
        body: Dict[str, Any] = {"message": _text(args.get("message")), "content": encoded}
        if sha:
            body["sha"] = sha
        if _text(args.get("branch")):
            body["branch"] = _text(args.get("branch"))
        if _text(args.get("committer_name")) or _text(args.get("committer_email")):
            body["committer"] = {"name": _text(args.get("committer_name")) or "JuLia",
                                 "email": _text(args.get("committer_email")) or "julia@localhost"}
        if _text(args.get("author_name")) or _text(args.get("author_email")):
            body["author"] = {"name": _text(args.get("author_name")) or "JuLia",
                              "email": _text(args.get("author_email")) or "julia@localhost"}
        return _request(manager, "PUT", f"/repos/{owner}/{repo}/contents/{urllib.parse.quote(_text(args.get('path')).lstrip('/'), safe='/')}", body=body)

    def h_delete_file(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "path", "message", "sha")
        body: Dict[str, Any] = {"message": _text(args.get("message")), "sha": _text(args.get("sha"))}
        if _text(args.get("branch")):
            body["branch"] = _text(args.get("branch"))
        return _request(manager, "DELETE", f"/repos/{owner}/{repo}/contents/{urllib.parse.quote(_text(args.get('path')).lstrip('/'), safe='/')}", body=body)

    def h_search_code(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "query")
        query = _text(args.get("query"))
        if _text(args.get("repo_scope")):
            query = f"{query} repo:{_text(args.get('repo_scope'))}"
        elif _text(args.get("owner")) and _text(args.get("repo")):
            query = f"{query} repo:{_text(args.get('owner'))}/{_text(args.get('repo'))}"
        return _request(manager, "GET", "/search/code", query={"q": query, "per_page": args.get("per_page", 20), "page": args.get("page", 1)})

    def h_search_issues(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "query")
        return _request(manager, "GET", "/search/issues", query={"q": _text(args.get("query")), "per_page": args.get("per_page", 20),
                                                                 "page": args.get("page", 1), "sort": _text(args.get("sort")) or "updated",
                                                                 "order": _text(args.get("order")) or "desc"})

    def h_search_repos(args: Dict[str, Any]) -> Dict[str, Any]:
        _require(args, "query")
        return _request(manager, "GET", "/search/repositories", query={"q": _text(args.get("query")), "per_page": args.get("per_page", 20),
                                                                       "page": args.get("page", 1), "sort": _text(args.get("sort")) or "updated",
                                                                       "order": _text(args.get("order")) or "desc"})

    def h_list_releases(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        return {"items": _request(manager, "GET", f"/repos/{owner}/{repo}/releases",
                                   query={"per_page": args.get("per_page", 10), "page": args.get("page", 1)})}

    def h_get_release(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        if _text(args.get("release_id")):
            return _request(manager, "GET", f"/repos/{owner}/{repo}/releases/{_text(args.get('release_id'))}")
        _require(args, "tag")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/releases/tags/{urllib.parse.quote(_text(args.get('tag')), safe='')}")

    def h_create_release(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "tag_name")
        body: Dict[str, Any] = {"tag_name": _text(args.get("tag_name"))}
        for key in ("name", "body", "target_commitish"):
            if _text(args.get(key)):
                body[key] = str(args.get(key)) if key == "body" else _text(args.get(key))
        for key in ("draft", "prerelease", "generate_release_notes"):
            if args.get(key) in (True, False):
                body[key] = bool(args.get(key))
        return _request(manager, "POST", f"/repos/{owner}/{repo}/releases", body=body)

    def h_list_workflows(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        return _request(manager, "GET", f"/repos/{owner}/{repo}/actions/workflows",
                        query={"per_page": args.get("per_page", 30), "page": args.get("page", 1)})

    def h_list_workflow_runs(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        query: Dict[str, Any] = {"per_page": args.get("per_page", 20), "page": args.get("page", 1)}
        for key in ("actor", "branch", "event", "status", "created", "exclude_pull_requests", "check_suite_id", "head_sha"):
            if _text(args.get(key)):
                query[key] = _text(args.get(key))
        path = f"/repos/{owner}/{repo}/actions/runs"
        if _text(args.get("workflow")):
            path = f"/repos/{owner}/{repo}/actions/workflows/{urllib.parse.quote(_text(args.get('workflow')), safe='')}/runs"
        return _request(manager, "GET", path, query=query)

    def h_get_workflow_run(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "run_id")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/actions/runs/{_text(args.get('run_id'))}")

    def h_rerun_workflow(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "run_id")
        path = f"/repos/{owner}/{repo}/actions/runs/{_text(args.get('run_id'))}/rerun"
        if str(args.get("failed_only")).strip().lower() in {"1", "true", "yes", "on"}:
            path += "-failed-jobs"
        return _request(manager, "POST", path, body={})

    def h_list_check_runs(args: Dict[str, Any]) -> Dict[str, Any]:
        owner, repo = _resolve_repo(args, manager)
        _require(args, "ref")
        return _request(manager, "GET", f"/repos/{owner}/{repo}/commits/{urllib.parse.quote(_text(args.get('ref')), safe='')}/check-runs",
                        query={"per_page": args.get("per_page", 30), "page": args.get("page", 1),
                               "check_name": _text(args.get("check_name")) or None,
                               "status": _text(args.get("status")) or None,
                               "filter": _text(args.get("filter")) or "latest"})

    specs = [
        ("github_get_repo", "Get a repository (name, visibility, default branch, stars, topics). Requires token when private.",
         _owner_repo_params(), h_get_repo),
        ("github_list_issues", "List issues/PRs with filters (state, labels, creator, assignee).", _owner_repo_params({
            "state": s("open|closed|all (default open)"), "labels": s("Comma-separated label names"),
            "creator": s("Filter by creator username"), "assignee": s("Filter by assignee (*, none, username)"),
            "sort": s("created|updated|comments (default updated)"), "direction": s("asc|desc (default desc)"),
            "per_page": i("Results per page 1-100 (default 20)", 20), "page": i("Page number", 1)}), h_list_issues),
        ("github_get_issue", "Get one issue/PR by number (title, body, state, labels, assignees).",
         _owner_repo_params({"issue_number": s("Issue or PR number", required=True)}), h_get_issue),
        ("github_create_issue", "Create an issue (title required; body, labels, assignees, milestone optional).",
         _owner_repo_params({"title": s("Issue title", required=True), "body": s("Markdown body"),
                             "labels": s("Comma-separated labels"), "assignees": s("Comma-separated usernames"),
                             "milestone": s("Milestone number")}), h_create_issue),
        ("github_update_issue", "Update an issue/PR (title, body, state open|closed, labels, assignees, milestone).",
         _owner_repo_params({"issue_number": s("Issue or PR number", required=True), "title": s("New title"),
                             "body": s("New body"), "state": s("open|closed"), "state_reason": s("completed|not_planned|reopened"),
                             "labels": s("Comma-separated (replaces)"), "assignees": s("Comma-separated (replaces)"),
                             "milestone": s("Milestone number")}), h_update_issue),
        ("github_list_issue_comments", "List comments on an issue/PR.",
         _owner_repo_params({"issue_number": s("Issue or PR number", required=True),
                             "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_issue_comments),
        ("github_create_issue_comment", "Comment on an issue/PR (Markdown body required).",
         _owner_repo_params({"issue_number": s("Issue or PR number", required=True), "body": s("Markdown body", required=True)}), h_create_issue_comment),
        ("github_list_pulls", "List pull requests with filters (state, base, head).", _owner_repo_params({
            "state": s("open|closed|all (default open)"), "base": s("Filter by base branch"), "head": s("Filter by head user:ref-name"),
            "sort": s("created|updated|popularity|long-running (default updated)"), "direction": s("asc|desc (default desc)"),
            "per_page": i("Results per page (default 20)", 20), "page": i("Page number", 1)}), h_list_pulls),
        ("github_get_pull", "Get one pull request (diff stats, mergeable state, head/base).",
         _owner_repo_params({"pull_number": s("PR number", required=True)}), h_get_pull),
        ("github_create_pull", "Open a pull request (head + base required; title or issue required).",
         _owner_repo_params({"head": s("Head branch (user:ref for forks)", required=True), "base": s("Base branch", required=True),
                             "title": s("PR title"), "issue": s("Existing issue number to convert"),
                             "body": s("Markdown body"), "draft": s("true/false"), "maintainer_can_modify": s("true/false")}), h_create_pull),
        ("github_merge_pull", "Merge a pull request (merge_method merge|squash|rebase).",
         _owner_repo_params({"pull_number": s("PR number", required=True), "commit_title": s("Title for merge commit"),
                             "commit_message": s("Extra detail"), "merge_method": s("merge|squash|rebase"),
                             "sha": s("Head SHA must match (safety)")}), h_merge_pull),
        ("github_list_pull_files", "List files changed in a PR (filename, status, patch).",
         _owner_repo_params({"pull_number": s("PR number", required=True),
                             "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_pull_files),
        ("github_list_pull_commits", "List commits in a PR.",
         _owner_repo_params({"pull_number": s("PR number", required=True),
                             "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_pull_commits),
        ("github_create_pull_review", "Review a PR (event APPROVE|REQUEST_CHANGES|COMMENT; body; commit_id optional).",
         _owner_repo_params({"pull_number": s("PR number", required=True), "event": s("APPROVE|REQUEST_CHANGES|COMMENT"),
                             "body": s("Review body"), "commit_id": s("Commit SHA to review")}), h_create_pull_review),
        ("github_list_commits", "List commits (sha/path/author/since/until filters).", _owner_repo_params({
            "sha": s("Branch, tag or SHA (default branch)"), "path": s("Only commits touching path"),
            "author": s("Author username or email"), "since": s("ISO 8601 start"), "until": s("ISO 8601 end"),
            "per_page": i("Results per page (default 20)", 20), "page": i("Page number", 1)}), h_list_commits),
        ("github_get_commit", "Get one commit with files + patch.",
         _owner_repo_params({"sha": s("Commit SHA (or branch/tag)", required=True)}), h_get_commit),
        ("github_compare", "Compare two commits (basehead 'base...head'; files, ahead/behind, patch).",
         _owner_repo_params({"basehead": s("base...head (required)", required=True)}), h_compare),
        ("github_list_branches", "List branches (protected true/false filter).", _owner_repo_params({
            "protected": s("true/false filter"), "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_branches),
        ("github_get_branch", "Get a branch (commit SHA + protection).",
         _owner_repo_params({"branch": s("Branch name", required=True)}), h_get_branch),
        ("github_create_branch", "Create a branch from a commit SHA.",
         _owner_repo_params({"branch": s("New branch name", required=True), "sha": s("Source commit SHA", required=True)}), h_create_branch),
        ("github_get_content", "Read a file or list a directory (path; ref branch/tag/SHA; decoded text for files).",
         _owner_repo_params({"path": s("File or dir path (required)", required=True), "ref": s("Branch, tag or SHA"),
                             "max_chars": i("Max decoded chars (default 12000)", 12000)}), h_get_content),
        ("github_create_or_update_file", "Create or update a text file (path, content, message required; branch, committer/author optional).",
         _owner_repo_params({"path": s("File path (required)", required=True), "content": s("UTF-8 text (required)", required=True),
                             "message": s("Commit message (required)", required=True), "branch": s("Branch (default branch)"),
                             "committer_name": s("Committer name"), "committer_email": s("Committer email"),
                             "author_name": s("Author name"), "author_email": s("Author email")}), h_create_or_update_file),
        ("github_delete_file", "Delete a file (needs current blob sha + message).",
         _owner_repo_params({"path": s("File path (required)", required=True), "message": s("Commit message (required)", required=True),
                             "sha": s("Blob sha from github_get_content (required)", required=True),
                             "branch": s("Branch (default branch)")}), h_delete_file),
        ("github_search_code", "Search code (query; repo_scope 'owner/repo' optional, else owner+repo). Needs token scope.",
         {"query": s("Search query (required)", required=True), "owner": s("Owner for repo: scoping"),
          "repo": s("Repo for repo: scoping"), "repo_scope": s("Alt 'owner/repo' scope"),
          "per_page": i("Results per page (default 20)", 20), "page": i("Page number", 1)}, h_search_code),
        ("github_search_issues", "Search issues/PRs (GitHub query syntax, e.g. 'repo:o/r is:open label:bug').",
         {"query": s("Search query (required)", required=True), "per_page": i("Results per page (default 20)", 20),
          "page": i("Page number", 1), "sort": s("comments|reactions|... (default updated)"),
          "order": s("asc|desc (default desc)")}, h_search_issues),
        ("github_search_repos", "Search repositories (e.g. 'topic:agent-framework stars:>100').",
         {"query": s("Search query (required)", required=True), "per_page": i("Results per page (default 20)", 20),
          "page": i("Page number", 1), "sort": s("stars|forks|... (default updated)"),
          "order": s("asc|desc (default desc)")}, h_search_repos),
        ("github_list_releases", "List releases (newest first).", _owner_repo_params({
            "per_page": i("Results per page (default 10)", 10), "page": i("Page number", 1)}), h_list_releases),
        ("github_get_release", "Get a release by release_id or tag.",
         _owner_repo_params({"release_id": s("Release id"), "tag": s("Tag name")}), h_get_release),
        ("github_create_release", "Create a release (tag_name required; name, body, draft, prerelease, target_commitish optional).",
         _owner_repo_params({"tag_name": s("Tag (required)", required=True), "name": s("Release title"),
                             "body": s("Markdown notes"), "target_commitish": s("Branch/commit"),
                             "draft": s("true/false"), "prerelease": s("true/false"),
                             "generate_release_notes": s("true/false")}), h_create_release),
        ("github_list_workflows", "List Actions workflows.", _owner_repo_params({
            "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_workflows),
        ("github_list_workflow_runs", "List Actions runs (actor/branch/event/status filters; workflow file/id optional).",
         _owner_repo_params({"workflow": s("Workflow file name or id"), "actor": s("Username"), "branch": s("Branch"),
                             "event": s("push|pull_request|..."), "status": s("queued|in_progress|completed|..."),
                             "created": s("Date filter"), "exclude_pull_requests": s("true/false"),
                             "check_suite_id": s("Check suite id"), "head_sha": s("Head SHA"),
                             "per_page": i("Results per page (default 20)", 20), "page": i("Page number", 1)}), h_list_workflow_runs),
        ("github_get_workflow_run", "Get one Actions run (conclusion, jobs_url, artifacts).",
         _owner_repo_params({"run_id": s("Run id (required)", required=True)}), h_get_workflow_run),
        ("github_rerun_workflow", "Re-run a workflow run (failed_only true/false re-runs failed jobs only).",
         _owner_repo_params({"run_id": s("Run id (required)", required=True), "failed_only": s("true/false")}), h_rerun_workflow),
        ("github_list_check_runs", "List check runs for a ref (check_name/status/filter latest).",
         _owner_repo_params({"ref": s("Branch, tag or SHA (required)", required=True), "check_name": s("Check name"),
                             "status": s("queued|in_progress|completed"), "filter": s("latest|all (default latest)"),
                             "per_page": i("Results per page (default 30)", 30), "page": i("Page number", 1)}), h_list_check_runs),
    ]

    for name, desc, params, handler in specs:
        manager.register(ToolDefinition(
            name=name,
            description=desc,
            parameters=params,
            handler=handler,
            category="github",
        ))

    global _ADDED
    _ADDED = sorted(set(getattr(manager, "registry", {}).keys()) - before)


def unregister(tool_registry: Any) -> None:
    manager = getattr(tool_registry, "manager", tool_registry)
    global _ADDED
    for name in list(_ADDED):
        try:
            manager.unregister(name)
        except Exception:
            pass
    _ADDED = []
