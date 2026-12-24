"""Requests over HTTP: what each framework writes, and which route a request means, also in another repository."""
import os
import re
import subprocess
import sys
from unittest import skipUnless

from helpers import REPO, TempCase

from frugly import across, answers, graph, impact, routes, syntax

HERE = syntax.home() if syntax.mark() != "patterns" else None

GO = '''package route

func RegisterOrders(r chi.Router, deps *Deps) {
	r.Route("/orders", func(r chi.Router) {
		r.With(deps.Mw.Need("x")).Get("/", deps.Order.List)
		r.With(deps.Mw.Need(
			"x",
		)).
			Post("/", deps.Order.Create)
		r.Get("/{id}", http.HandlerFunc(deps.Order.Show))
	})
}

func Setup(r chi.Router) {
	r.Route("/shop", func(r chi.Router) { RegisterOrders(r, nil) })
	v1 := e.Group("/v1")
	v1.GET("/ping/:id", h.Ping)
	mux.HandleFunc("GET /health", healthy)
	router.HandleFunc("/old", old).Methods("DELETE")
}
'''


class Read(TempCase):
    def ways(self, text, language, rel="x", side="serves"):
        return [(h.method, h.path, f"{h.on}.{h.name}".strip(".:?")) for h in routes.read(text, language, rel)
                if h.side == side]

    def test_go(self):
        self.assertEqual(self.ways(GO, "go"), [
            ("GET", "/orders", "deps.Order.List"), ("POST", "/orders", "deps.Order.Create"),
            ("GET", "/orders/{}", "deps.Order.Show"), ("GET", "/v1/ping/{}", "h.Ping"), ("GET", "/health", "healthy"),
            ("DELETE", "/old", "old")])
        self.assertIn(("", "/shop", "RegisterOrders"), self.ways(GO, "go", side="mounts"))
        text = 'func TestIt() {\n\treq := httptest.NewRequest(http.MethodPost, "/api/v1/orders?x=1", nil)\n}\n'
        self.assertEqual(self.ways(text, "go", side="requests"), [("POST", "/api/v1/orders", "")])

    def test_the_routes_of_a_script(self):
        for rel, text, wanted in (
                ("src/app/(shop)/api/orders/[id]/route.ts", "export async function GET() {}\nexport const PATCH = wrap(x)\n",
                 [("GET", "/api/orders/{}", "GET"), ("PATCH", "/api/orders/{}", "PATCH")]),
                ("pages/api/orders/index.ts", "export default async function handler(req, res) {}\n",
                 [("", "/api/orders", "handler")]),
                ("a.js", "router.get('/orders/:id', auth, show)\napp.post('/orders', orders.create)\n",
                 [("GET", "/orders/{}", "show"), ("POST", "/orders", "orders.create")]),
                ("o.controller.ts", "@Controller('orders')\nexport class Orders {\n  @Get(':id')\n  @UseGuards(A)\n"
                                    "  async show(@Param() p) {}\n  @Post()\n  create() {}\n}\n",
                 [("GET", "/orders/{}", "show"), ("POST", "/orders", "create")])):
            with self.subTest(rel=rel):
                self.assertEqual(self.ways(text, "script", rel), wanted)

    def test_the_requests_of_a_script(self):
        text = """const BASE = '/api/orders'
export const API = { USERS: '/api/users' }
async function a(id, q) {
  await api.get<Reply<Order[]>>(`${BASE}/${id}`)
  await fetch(`https://x.org/api/orders${q ? `?q=${q}` : ''}`, { method: 'POST', body: f(1, 2) })
  const path = q ? `/branches?${q}` : '/branches'
  const res = await backendFetch(path)
  axios.delete(API.USERS + 1)
  new Map().get('x'); cache.get(id)
  // fetch('/no')
}
"""
        self.assertEqual([w[:2] for w in self.ways(text, "script", side="requests")], [
            ("GET", "/api/orders/{}"), ("POST", "/api/orders"), ("GET", "/branches")])

    def test_other_frameworks(self):
        for language, rel, text, wanted in (
                ("python", "a.py", "router = APIRouter(prefix='/orders')\n\n\n@router.get('/{id}')\nasync def show(id):\n"
                                   "    pass\n\n\n@app.route('/x/<int:n>', methods=['GET', 'POST'])\ndef x(n):\n    pass\n",
                 [("GET", "/orders/{}", "show"), ("GET", "/x/{}", "x"), ("POST", "/x/{}", "x")]),
                ("python", "shop/urls.py", "urlpatterns = [path('orders/<int:pk>/', views.show)]\n",
                 [("", "/orders/{}", "views.show")]),
                ("java", "A.java", "@RestController\n@RequestMapping(\"/orders\")\npublic class A {\n"
                                   "  @GetMapping(\"/{id}\")\n  public Order show(@PathVariable int id) {}\n}\n",
                 [("GET", "/orders/{}", "show")]),
                ("java", "OrdersController.cs", "[Route(\"api/[controller]\")]\npublic class OrdersController {\n"
                                                "  [HttpGet(\"{id}\")]\n  public Order Show(int id) {}\n}\n",
                 [("GET", "/api/orders/{}", "Show")]),
                ("ruby", "config/routes.rb", "  get '/orders/:id', to: 'orders#show'\n", [("GET", "/orders/{}", "OrdersController.show")]),
                ("php", "routes/api.php", "Route::prefix('v1')->group(function () {\n"
                                          "  Route::get('/orders/{id}', [OrderController::class, 'show']);\n});\n",
                 [("GET", "/v1/orders/{}", "OrderController.show")]),
                ("rust", "a.rs", "let a = Router::new().route(\"/orders/:id\", get(orders::show).delete(remove));\n",
                 [("GET", "/orders/{}", "orders.show"), ("DELETE", "/orders/{}", "remove")])):
            with self.subTest(rel=rel):
                self.assertEqual(self.ways(text, language, rel), wanted)
        kotlin = "interface Api {\n  @GET(\"orders/{id}\")\n  suspend fun show(id: Int): Order\n}\n"
        self.assertEqual(self.ways(kotlin, "java", "Api.kt", "requests"), [("GET", "/orders/{}", "")])
        dart = "final r = await dio.get('$base/orders/$id');\n"
        self.assertEqual(self.ways(dart, "java", "a.dart", "requests"), [("GET", "/orders/{}", "")])

    def test_which_route_is_meant(self):
        table = routes.Table([("GET", "/v1/orders/{}", 1), ("GET", "/v1/orders/mine", 2), ("POST", "/v1/orders", 3),
                              ("GET", "/shop/stock/list", 4), ("GET", "/a/x/list", 5), ("GET", "/b/x/list", 6)])
        for method, path, wanted in (
                ("GET", "/api/orders/{}", ([1], True)), ("GET", "/orders/mine", ([2], True)), ("GET", "/orders/7", ([1], True)),
                ("DELETE", "/orders/{}", ([], False)), ("GET", "/stock/list", ([4], False)), ("GET", "/x/list", ([], False)),
                ("GET", "/{}", ([], False))):
            with self.subTest(path=path):
                found, whole = table.find(method, path)
                self.assertEqual(([r[2] for r in found], whole), wanted)


class Across(TempCase):
    """A page asks its own server, and that one asks the backend in another repository."""

    def setUp(self):
        super().setUp()
        self.put("src/hooks.ts", "import { api } from './api'\nexport function useOrder(id: string) {\n"
                                 "  return api.get<Order>(`/api/orders/${id}`)\n}\n")
        self.put("src/Page.tsx", "import { useOrder } from './hooks'\nexport function Page() {\n  useOrder('1')\n"
                                 "  return null\n}\n")
        self.put("src/app/api/orders/[id]/route.ts",
                 "export async function GET(r: Request) {\n  return backendFetch(`/orders/${r.id}`)\n}\n"
                 "export async function DELETE(r: Request) {\n"
                 "  return backendFetch(`/orders/${r.id}`, { method: 'DELETE' })\n}\n")
        self.back = self.dir / "backend"
        self.back.mkdir()
        subprocess.run(["git", "init", "-q", str(self.back)], check=True)
        (self.back / "routes.py").write_text(
            "from fastapi import APIRouter\nrouter = APIRouter(prefix='/api/v1/orders')\n\n\n@router.get('/{id}')\n"
            "def show_order(id):\n    return load_order(id)\n\n\ndef load_order(id):\n    return id\n")

    def both(self):
        self.assertEqual(across.command(self.root, [str(self.back)], []), ([], 0))
        code = graph.build(self.root)
        self.addCleanup(code.close)
        return code

    def test_the_page_and_its_own_server(self):
        code = graph.build(self.root)
        self.addCleanup(code.close)
        self.assertIn("  requested by 1: src/hooks.ts:3 (useOrder)", answers.explain(code, "GET"))
        self.assertIn("  requests GET /api/orders/{} (line 3): GET src/app/api/orders/[id]/route.ts:1-3",
                      answers.explain(code, "useOrder"))

    def test_another_repository(self):
        code = self.both()
        text = "\n".join(answers.explain(code, "GET"))
        self.assertIn("requests GET /orders/{} (line 2): show_order backend/routes.py:6-7", text)
        self.assertIn("requests DELETE /orders/{} (line 5): no such route here or in backend",
                      "\n".join(answers.explain(code, "DELETE")))
        text = "\n".join(across.about(code))
        self.assertIn("project: 1 requests outside of tests have a route in backend, 1 have none:\n"
                      "  DELETE /orders/{}  src/app/api/orders/[id]/route.ts:5", text.replace(self.root.name, "project"))
        text = "\n".join(answers.answer(code, ["GET", "/orders/7"]))
        self.assertIn("GET /api/v1/orders/{} is answered by show_order backend/routes.py:6-7", text)

    def test_a_change_in_the_backend_reaches_the_page(self):
        self.both()
        self.assertEqual(across.command(self.back, [str(self.root)], [])[1], 0)
        code = graph.build(self.back)
        self.addCleanup(code.close)
        text = "\n".join(answers.affected(code, "load_order"))
        self.assertIn("over HTTP: 1 places\n  src/app/api/orders/[id]/route.ts:1 GET: GET /orders/{}\n  step 1: 1 in", text)
        self.assertIn("src/hooks.ts: useOrder 2-4", text)
        self.assertIn("src/Page.tsx: Page 2-5", text)
        # The route of the frontend only hands the request on, so it does not count as a step.
        self.assertIn("src/Page.tsx: Page 2-5", "\n".join(answers.affected(code, "load_order", 1)))
        subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--allow-empty", "-m",
                        "x"], cwd=self.back, check=True)
        self.assertIn("over HTTP: 1 places", "\n".join(impact.report(code)))

    def test_the_resources_of_rails(self):
        text = ("Rails.application.routes.draw do\n  namespace :api do\n    resources :shops, only: [:index, :show] do\n"
                "      member do\n        post :close\n      end\n      resources :orders, except: %i[new edit]\n    end\n"
                "  end\n  resource :profile, only: :show\n  get 'health', to: 'status#show'\nend\n")
        text = text.replace("except: %i[new edit]", "only: [:create]")
        self.assertEqual([(h.method, h.path, h.name, h.on) for h in routes.read(text, "ruby", "config/routes.rb")], [
            ("GET", "/api/shops", "index", "ShopsController"), ("GET", "/api/shops/{}", "show", "ShopsController"),
            ("POST", "/api/shops/{}/close", "close", "ShopsController"),
            ("POST", "/api/shops/{}/orders", "create", "OrdersController"),
            ("GET", "/profile", "show", "ProfilesController"), ("GET", "/health", "show", "StatusController")])

    def test_a_route_of_rails_finds_its_controller(self):
        self.put("config/routes.rb", "Rails.application.routes.draw do\n  resources :shops\n  resources :orders\nend\n")
        for name in ("shops", "orders"):
            self.put(f"app/controllers/{name}_controller.rb", f"class {name.capitalize()}Controller < Base\n  def index\n"
                                                              "    1\n  end\nend\n")
        self.put("web/a.ts", "export const load = () => fetch('/orders')\n")
        code = graph.build(self.root)
        self.addCleanup(code.close)
        text = "\n".join(answers.answer(code, ["GET", "/orders"]))
        self.assertIn("is answered by OrdersController.index app/controllers/orders_controller.rb:2-4", text)
        self.assertIn("web/a.ts", text)

    def test_the_short_client_of_go(self):
        text = 'func a() {\n\thttp.Get("http://x/orders/1")\n\thttp.Post(base+"/orders", "application/json", b)\n}\n'
        self.assertEqual([(h.side, h.method, h.path) for h in routes.read(text, "go", "a.go")],
                         [("requests", "GET", "/orders/1"), ("requests", "POST", "/orders")])

    def test_a_path_that_stands_as_text(self):
        self.put("src/Picker.tsx", "export function Picker() {\n  return <Select url=\"/api/orders/first\" />\n}\n")
        self.put("src/menu.ts", "const BASE = '/api/orders'\nexport const load = () => fetch(`${BASE}/1`)\n"
                                "export const menu = [{ href: '/orders/all' }]\n")
        code = self.both()
        place = "named as text, perhaps to request it. Look at: src/Picker.tsx:2 (Picker)"
        self.assertRegex("\n".join(answers.explain(code, "src/app/api/orders/[id]/route.ts:GET")), re.escape(place) + "(?!,)")
        self.assertIn(place, "\n".join(answers.affected(code, "src/app/api/orders/[id]/route.ts:GET")))
        self.assertIn("/api/orders/first is named as text in src/Picker.tsx:2", "\n".join(
            answers.answer(code, ["GET", "/api/orders/first"])))

    def test_the_command(self):
        def run(*args):
            done = subprocess.run([sys.executable, "-m", "frugly", "graph", *args], cwd=self.root, capture_output=True,
                                  text=True, env={**os.environ, "PYTHONPATH": str(REPO / "src")})
            return done.returncode, done.stdout
        self.assertEqual(run("--with", str(self.dir))[0], 2)
        self.assertIn("backend: 1 routes", run("--with", str(self.back))[1])
        self.assertEqual((self.root / ".frugly/repositories").read_text(), "../backend\n")
        self.assertIn("1 have none", run("--with")[1])
        self.assertIn("forgotten", run("--without", str(self.back))[1])
        self.assertEqual(routes.others(self.root), [])

    @skipUnless(HERE, "the parsers are not here: frugly graph --parser")
    def test_go_handlers_through_their_types(self):
        from unittest import mock
        self.put("go.mod", "module x/y\n")
        self.put("order/handler.go", "package order\n\ntype Handler struct{}\n\nfunc (h *Handler) List() {}\n")
        self.put("stock/handler.go", "package stock\n\ntype Handler struct{}\n\nfunc (h *Handler) List() {}\n")
        self.put("route/deps.go", "package route\n\nimport (\n\t\"x/y/order\"\n\t\"x/y/stock\"\n)\n\ntype Deps struct {\n"
                                  "\tOrder *order.Handler\n\tStock *stock.Handler\n}\n")
        self.put("route/routes.go", "package route\n\nfunc Orders(r chi.Router, deps *Deps) {\n\th := deps.Order\n"
                                    "\tr.Route(\"/orders\", func(r chi.Router) {\n\t\tr.Get(\"/\", h.List)\n\t})\n"
                                    "\tr.Get(\"/stock\", deps.Stock.List)\n}\n\nfunc All(r chi.Router) {\n"
                                    "\tr.Route(\"/v2/shop\", func(r chi.Router) {\n\t\tOrders(r, nil)\n\t})\n}\n")
        with mock.patch.object(syntax, "home", return_value=HERE):
            code = graph.build(self.root)
            self.addCleanup(code.close)
            found = {(p, code.node(d)["path"]) for p, d in code.db.execute(
                "SELECT path, def FROM ways WHERE side='serves' AND path LIKE '/v2/%'")}
            self.assertEqual(found, {("/v2/shop/orders", "order/handler.go"), ("/v2/shop/stock", "stock/handler.go")})
            self.assertIn("  handed on by 1: route/routes.go:6 (Orders)", answers.explain(code, "order/handler.go:List"))
