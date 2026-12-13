import { cookies } from "next/headers";

type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: Request, context: Context) {
  const { path } = await context.params;
  const route = path.join("/");
  const streaming = request.method === "GET" &&
    /^reviews\/[0-9a-f-]{36}\/events$/.test(route);
  const allowed =
    (request.method === "GET" && ["auth/me", "usage"].includes(route)) ||
    (request.method === "GET" && route === "history") ||
    (request.method === "POST" &&
      /^reviews\/[0-9a-f-]{36}\/feedback$/.test(route)) ||
    streaming ||
    (request.method === "POST" && ["uploads", "reviews", "imports/github"].includes(route)) ||
    (request.method === "GET" && /^reviews\/[0-9a-f-]{36}$/.test(route));

  if (!allowed) {
    return Response.json({ detail: "Route not found." }, { status: 404 });
  }

  if (request.method === "POST") {
    const origin = request.headers.get("origin");
    if (!origin || origin !== (process.env.APP_ORIGIN || new URL(request.url).origin)) {
      return Response.json(
        { detail: "Invalid request origin." },
        { status: 403 },
      );
    }
  }

  try {
    const headers = new Headers();
    const session = (await cookies()).get("reviewforge_session")?.value;
    if (session) headers.set("Authorization", `Bearer ${session}`);
    const contentType = request.headers.get("content-type");
    if (contentType) headers.set("content-type", contentType);

    const upstream = await fetch(
      `${process.env.BACKEND_URL || "http://127.0.0.1:8020"}/${route}`,
      {
        method: request.method,
        headers,
        body: request.method === "POST"
          ? await request.arrayBuffer()
          : undefined,
        cache: "no-store",
        signal: streaming ? request.signal : AbortSignal.timeout(30000),
      },
    );

    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("content-type") ||
          "application/json",
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return Response.json(
      { detail: "Cannot reach the API. Check that FastAPI is running." },
      { status: 502 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
