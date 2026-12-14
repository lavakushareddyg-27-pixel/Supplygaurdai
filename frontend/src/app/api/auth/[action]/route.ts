import { callBackend, isWorkspaceRequest } from "@/lib/session";

type Context = { params: Promise<{ action: string }> };

async function handle(request: Request, context: Context) {
  const { action } = await context.params;
  const allowed = request.method === "GET" ? ["me"] : ["register", "login", "logout"];
  if (!allowed.includes(action)) return new Response(null, { status: 404 });

  if (request.method === "POST" && !isWorkspaceRequest(request)) {
    return new Response(null, { status: 403 });
  }

  const headers = new Headers({ "Cache-Control": "no-store" });
  try {
    const body = action === "login" || action === "register" ? await request.text() : undefined;
    const response = await callBackend("auth/" + action, request.method, body);
    const cookie = response.headers.get("set-cookie");
    if (cookie) headers.set("Set-Cookie", cookie);
    if (response.status === 204) return new Response(null, { status: 204, headers });
    if (!response.ok) return new Response(null, { status: response.status, headers });
    return Response.json(await response.json(), { status: response.status, headers });
  } catch {
    return new Response(null, { status: 503, headers });
  }
}

export { handle as GET, handle as POST };
