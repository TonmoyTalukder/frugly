"""What kind of project this is: a server, screens in a browser, an app, stored data, and so on.

It reads names of files and the lists of packages, and nothing else. Every answer comes with the file that shows it,
so a person can see why, and correct it. A wrong guess costs one line in each session, so it needs no more than that.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

IGNORED_FOLDERS = {"node_modules", "vendor", "third_party", "testdata", "dist", "build", "target", "venv"}
# A project is not a web app because its tests or examples hold a page.
_ASIDE = re.compile(r"(?:^|/)(?:[^/]*tests?|__tests__|specs?|fixtures|examples?|e2e)/", re.I)
_MANIFESTS = re.compile(r"(?:^|/)(?:package\.json|deno\.json|go\.mod|pyproject\.toml|setup\.py|"
                        r"requirements[^/]*\.txt|Pipfile|Cargo\.toml|composer\.json|Gemfile|[^/]+\.gemspec|"
                        r"pom\.xml|build\.gradle(?:\.kts)?|libs\.versions\.toml|[^/]+\.[cf]sproj|"
                        r"pubspec\.yaml|mix\.exs)$")
_CODE = re.compile(r"\.(?:go|py|js|jsx|mjs|cjs|ts|tsx|vue|svelte|rs|java|kt|scala|cs|fs|rb|php|ex|exs|swift|"
                   r"dart|c|cc|cpp|h|hpp|m|zig|lua|sh)$")
_MOST_MANIFESTS, _MOST_BYTES = 60, 200_000
OLD_ENOUGH = 200  # code files: from here on, upgrades and cleaning are work of their own

# kind: what a list of packages names. The words are matched as whole names.
_PACKAGES = {
    "server": r"express|fastify|@nestjs/core|koa|hono|@hapi/hapi|@trpc/server|@apollo/server|graphql-yoga|"
              r"django|flask|fastapi|starlette|aiohttp|tornado|sanic|litestar|celery|"
              r"github\.com/(?:gin-gonic/gin|labstack/echo|gofiber/fiber|go-chi/chi|gorilla/mux)(?:/v\d+)?|"
              r"google\.golang\.org/grpc|laravel/framework|symfony/(?:framework-bundle|http-kernel)|slim/slim|"
              r"rails|sinatra|hanami|spring-boot[\w-]*|quarkus[\w-]*|micronaut[\w-]*|ktor-server[\w-]*|"
              r"Microsoft\.NET\.Sdk\.Web|Microsoft\.AspNetCore[\w.]*|axum|actix-web|rocket|warp|phoenix",
    "web": r"react-dom|vue|svelte|@angular/core|solid-js|preact|next|nuxt|astro|lit|alpinejs|@remix-run/react|"
           r"@inertiajs/[\w-]+|htmx\.org|jquery|livewire/livewire|phoenix_live_view",
    "mobile": r"react-native|expo|flutter|@capacitor/core|@ionic/[\w-]+|com\.android\.application",
    "database": r"prisma|@prisma/client|typeorm|sequelize|drizzle-orm|knex|kysely|mongoose|pg|mysql2|sqlalchemy|"
                r"alembic|psycopg\w*|pymongo|gorm\.io/gorm|entgo\.io/ent|github\.com/jackc/pgx(?:/v\d+)?|"
                r"go\.mongodb\.org/mongo-driver(?:/v\d+)?|doctrine/orm|activerecord|hibernate[\w-]*|"
                r"spring-boot-starter-data-jpa|Microsoft\.EntityFrameworkCore[\w.]*|sqlx|diesel|sea-orm|ecto_sql",
    "data": r"pandas|polars|pyspark|duckdb|apache-airflow|dagster|prefect|dbt-[\w-]+|great-expectations",
    "ai": r"openai|anthropic|@anthropic-ai/[\w-]+|ai|@ai-sdk/[\w-]+|langchain|@langchain/[\w-]+|llama-index|"
          r"transformers|torch|tensorflow|keras|scikit-learn|xgboost|google-generativeai|google-genai|"
          r"@google/genai|ollama|litellm|sentence-transformers",
    "systems": r"electron|tauri|clap|cobra|github\.com/spf13/cobra|commander|oclif|click|typer",
}
_LISTED = {kind: re.compile(rf"(?<![\w@./-])(?:{names})(?![\w/-])(?!\.\w)", re.I) for kind, names in _PACKAGES.items()}

# kind: what the path of a file shows.
_PATHS = {
    "server": r"(?:^|/)supabase/functions/.+\.ts$|"
              r"(?:^|/)(?:controllers?|handlers?|routes?|routers?|middlewares?|endpoints?|views|api)/(?:.+/)?[^/]+\."
              r"(?:go|py|java|kt|cs|rb|php|rs|ex)$|"
              r"(?:^|/)(?:routes?|router|urls|views|handlers?|controllers?|\w+[_-]?controller|server|wsgi|asgi)\."
              r"(?:go|py|java|kt|cs|rb|php|rs|ex)$|(?:^|/)server\.[cm]?[jt]s$",
    "web": r"\.(?:vue|svelte|astro|cshtml|razor|erb|haml|twig|heex)$|\.blade\.php$|(?:^|/)(?:public|static|site|www)/"
           r"(?:.+/)?index\.html$|(?:^|/)templates/.+\.html$|^index\.html$",
    "mobile": r"(?:^|/)AndroidManifest\.xml$|(?:^|/)Podfile$|\.xcodeproj/|(?:^|/)fastlane/",
    "database": r"(?:^|/)(?:migrations?|migrate)/(?:.+/)?[^/]+\.\w+$|(?:^|/)schema\.prisma$|(?:^|/)alembic\.ini$|"
                r"(?:^|/)schema\.(?:sql|rb)$",
    "data": r"\.ipynb$|(?:^|/)dbt_project\.yml$|(?:^|/)dags/.+\.py$",
    "systems": r"(?:^|/)(?:CMakeLists\.txt|meson\.build|platformio\.ini|tauri\.conf\.json)$|\.(?:c|cc|cpp|zig)$|\.ino$",
    "devops": r"(?:^|/)(?:Dockerfile[^/]*|(?:docker-)?compose[^/]*\.ya?ml|Jenkinsfile|\.gitlab-ci\.yml|Chart\.yaml|"
              r"serverless\.ya?ml|fly\.toml|Procfile|azure-pipelines\.yml|bitbucket-pipelines\.yml)$|"
              r"^\.github/workflows/|^\.circleci/|\.tf$|(?:^|/)(?:ansible|k8s|helm)/",
    "releases": r"^(?:[^/]+/)?(?:CHANGELOG|CHANGES|HISTORY|RELEASING)(?:\.(?:md|txt|rst))?$|"
                r"(?:^|/)\.goreleaser\.ya?ml$|"
                r"^\.github/workflows/[^/]*(?:release|publish|deploy)[^/]*$|(?:^|/)\.changeset/",
    "docs": r"(?:^|/)(?:mkdocs\.yml|docusaurus\.config\.[jt]s|\.vitepress/.+)$",
}
_SHOWN = {kind: re.compile(pattern, re.I if kind == "releases" else 0) for kind, pattern in _PATHS.items()}
# A web framework answers requests too. That is a server of its own only when it keeps data of its own.
_ROUTES = re.compile(r"(?:^|/)pages/api/.+\.[jt]s$|(?:^|/)app/(?:.+/)?route\.[jt]s$|(?:^|/)server/.+\.[jt]s$")
# The folders of tools say nothing about the project, but these do.
_HIDDEN = re.compile(r"(?:^|/)\.(?!github/|circleci/|changeset/|vitepress/)[^/]+/")
_PAGES = re.compile(r"(?:^|/)docs?/.+\.(?:md|mdx|rst|adoc)$")


def files(root: Path) -> list[str]:
    """The project's files, without installed packages, as paths from `root`."""
    try:
        run = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "-co", "--exclude-standard"],
                             capture_output=True, encoding="utf-8", errors="replace", timeout=20, check=False)
        if run.returncode == 0 and run.stdout:
            return [p for p in run.stdout.split("\0") if p and not IGNORED_FOLDERS & set(p.split("/")[:-1])]
    except (OSError, subprocess.SubprocessError):
        pass
    found: list[str] = []
    for folder, inside, names in os.walk(root):
        inside[:] = [d for d in inside if d not in IGNORED_FOLDERS and (not d.startswith(".") or d == ".github")]
        here = Path(folder).relative_to(root)
        found += [(here / name).as_posix() for name in names]
        if len(here.parts) >= 5:
            inside.clear()
    return found


def has_git(root: Path) -> bool:
    return any((folder / ".git").exists() for folder in (root, *root.parents))


def kinds(root: Path) -> dict[str, str]:
    """{kind: the file that shows it}, in a fixed order."""
    paths = [p for p in sorted(files(root))
             if not _HIDDEN.search(p) and not _ASIDE.search(p)]
    found: dict[str, str] = {}
    lists = sorted((p for p in paths if _MANIFESTS.search(p)), key=lambda p: p.count("/"))[:_MOST_MANIFESTS]
    for path in lists:
        try:
            with open(root / path, encoding="utf-8", errors="replace") as file:
                text = file.read(_MOST_BYTES)
        except OSError:
            continue
        for kind, names in _LISTED.items():
            if kind not in found and names.search(text):
                found[kind] = path
        if "systems" not in found and re.search(r'"bin"\s*:|^\[project\.scripts\]|^\[\[bin\]\]', text, re.M):
            found["systems"] = path
    for path in paths:
        for kind, shown in _SHOWN.items():
            if kind not in found and shown.search(path):
                found[kind] = path
    if "server" not in found and "database" in found:
        routes = [p for p in paths if _ROUTES.search(p)]
        if routes:
            found["server"] = routes[0]
    pages = [p for p in paths if _PAGES.search(p)]
    if "docs" not in found and len(pages) >= 3:
        found["docs"] = pages[0]
    code = [p for p in paths if _CODE.search(p)]
    if code and not {"server", "mobile", "systems", "data", "ai"} & set(found) and found.get("web") not in lists:
        tool = [p for p in code if not re.search(r"\.(?:[mc]?js|sh)$", p) or "web" not in found]
        if tool:
            found["systems"] = tool[0]  # code that no framework runs: a library or a tool
    if len(code) >= OLD_ENOUGH:
        found["large"] = f"{len(code)} code files"
    if has_git(root):
        found["git"] = ".git"
    order = [*_PATHS, "ai", "large", "git"]
    return {kind: found[kind] for kind in sorted(found, key=order.index)}
