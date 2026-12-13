import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const origin = request.headers.get("origin");
  if (!origin || origin !== (process.env.APP_ORIGIN || new URL(request.url).origin)) {
    return NextResponse.json(
      { detail: "Invalid request origin." },
      { status: 403 },
    );
  }

  let body: unknown;
  try {
    const text = await request.text();
    if (text.length > 2048) {
      return NextResponse.json(
        { detail: "Login request is too large." },
        { status: 413 },
      );
    }
    body = JSON.parse(text);
  } catch {
    return NextResponse.json(
      { detail: "Invalid login request." },
      { status: 400 },
    );
  }

  try {
    const upstream = await fetch(
      `${process.env.BACKEND_URL || "http://127.0.0.1:8020"}/auth/login`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        cache: "no-store",
        signal: AbortSignal.timeout(15000),
      },
    );

    const data = await upstream.json();
    if (!upstream.ok) {
      const response = NextResponse.json(
        {
          detail: typeof data.detail === "string"
            ? data.detail
            : "Login failed. Check your email and password.",
        },
        { status: upstream.status },
      );
      response.headers.set("Cache-Control", "no-store");
      const retryAfter = upstream.headers.get("retry-after");
      if (retryAfter) response.headers.set("Retry-After", retryAfter);
      return response;
    }

    if (
      typeof data.access_token !== "string" ||
      !/^[A-Za-z0-9_-]{43}$/.test(data.access_token)
    ) {
      throw new Error("Invalid session response.");
    }

    const response = NextResponse.json({ user: data.user });
    response.headers.set("Cache-Control", "no-store");
    response.cookies.set("reviewforge_session", data.access_token, {
      httpOnly: true,
      sameSite: "strict",
      secure: process.env.SESSION_COOKIE_SECURE === "true",
      path: "/",
      maxAge: 28800,
    });
    return response;
  } catch {
    return NextResponse.json(
      { detail: "Login service unavailable. Check that FastAPI is running." },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
