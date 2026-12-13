import { cookies } from "next/headers";
import { NextResponse } from "next/server";

export async function POST(request: Request) {
  const origin = request.headers.get("origin");
  if (!origin || origin !== (process.env.APP_ORIGIN || new URL(request.url).origin)) {
    return NextResponse.json(
      { detail: "Invalid request origin." },
      { status: 403 },
    );
  }

  const token = (await cookies()).get("reviewforge_session")?.value;

  if (token) {
    try {
      const upstream = await fetch(
        `${process.env.BACKEND_URL || "http://127.0.0.1:8020"}/auth/logout`,
        {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal: AbortSignal.timeout(15000),
        },
      );

      if (!upstream.ok && upstream.status !== 401) {
        throw new Error("Session revocation failed.");
      }
    } catch {
      return NextResponse.json(
        { detail: "Could not finish signing out. Please try again." },
        { status: 503, headers: { "Cache-Control": "no-store" } },
      );
    }
  }

  const response = NextResponse.json({ logged_out: true });
  response.headers.set("Cache-Control", "no-store");
  response.cookies.set("reviewforge_session", "", {
    httpOnly: true,
    sameSite: "strict",
    secure: process.env.SESSION_COOKIE_SECURE === "true",
    path: "/",
    maxAge: 0,
  });
  return response;
}
