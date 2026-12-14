import { callBackend, isWorkspaceRequest } from "@/lib/session";

type Context = { params: Promise<{ path: string[] }> };

async function handle(request: Request, context: Context) {
  const { path } = await context.params;
  const [resource, id] = path;
  const record = path.length === 1 || (path.length === 2 && /^\d+$/.test(id));
  const decision = ["negotiations", "disruptions"].includes(resource) &&
    path.length === 3 && /^\d+$/.test(id) && path[2] === "decision";
  const disruption = resource === "disruptions" && (
    path.length === 2 && ["activity", "analyze"].includes(id)
  );
  const history = resource === "inventory" && (
    (path.length === 2 && id === "transactions") ||
    (path.length === 3 && /^\d+$/.test(id) && path[2] === "transactions")
  );
  const orderAction = resource === "orders" && /^\d+$/.test(id) && (
    (path.length === 3 && ["items", "receipts", "status", "review"].includes(path[2])) ||
    (path.length === 4 && path[2] === "items" && /^\d+$/.test(path[3]))
  );
  const procurement = resource === "procurement" && path.length === 2 && ["optimize", "drafts"].includes(id);
  const ask = resource === "documents" && path.length === 2 && id === "ask";
  const automation = resource === "automation" && (
    (path.length === 1 && request.method === "GET") ||
    (path.length === 2 && ["sync", "probe"].includes(id) && request.method === "POST")
  );
  if (!automation && (!["analytics", "reports", "suppliers", "products", "supplier-products", "quotations", "inventory", "orders", "disruptions", "procurement", "negotiations", "documents"].includes(resource) ||
      (!record && !history && !orderAction && !disruption && !procurement && !decision && !ask))) {
    return new Response(null, { status: 404 });
  }
  if (request.method !== "GET" && !isWorkspaceRequest(request)) {
    return new Response(null, { status: 403 });
  }
  try {
    const body = ["POST", "PATCH"].includes(request.method) ? await request.text() : undefined;
    const response = await callBackend(path.join("/") + new URL(request.url).search, request.method, body);
    return new Response(response.body, {
      status: response.status,
      headers: { "Cache-Control": "no-store", "Content-Type": "application/json" },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}

export { handle as GET, handle as POST, handle as PATCH, handle as DELETE };
