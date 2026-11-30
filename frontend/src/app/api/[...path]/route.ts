/**
 * Backend proxy: forwards every browser request under /api/* to the FastAPI backend.
 *
 * Why a proxy instead of calling FastAPI directly from the browser?
 *  - The browser sees one origin (http://localhost:3000), so the login cookie is
 *    first-party and no CORS configuration is needed.
 *  - The backend isn't exposed on the host at all; only this server can reach it,
 *    over Docker's internal network (http://backend:8000).
 *  - BACKEND_INTERNAL_URL is read at request time, so it can be changed with an
 *    environment variable without rebuilding the image.
 *
 * See docs/ARCHITECTURE.md ("The big picture").
 */

// Long enough for speech transcription and a local-model interviewer turn (the backend
// bounds those itself; reports and CV enrichment run as background jobs).
const BACKEND_TIMEOUT_MS = 120_000;

// Headers that describe a single network hop and must not be copied to the next one.
const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "transfer-encoding",
  "upgrade",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "host",
  "content-length",
]);

function backendUrl(request: Request): string {
  const base = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
  const incoming = new URL(request.url);
  return `${base}${incoming.pathname}${incoming.search}`;
}

async function proxy(request: Request): Promise<Response> {
  const headers = new Headers();
  request.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) headers.set(key, value);
  });

  const hasBody = !["GET", "HEAD"].includes(request.method);
  let upstream: Response;
  try {
    upstream = await fetch(backendUrl(request), {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // Required by Node's fetch when streaming a request body.
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
      cache: "no-store",
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    } as RequestInit);
  } catch (error) {
    const timedOut = error instanceof DOMException && error.name === "TimeoutError";
    return Response.json(
      {
        error: {
          code: timedOut ? "backend_timeout" : "backend_unavailable",
          message: timedOut
            ? "The server took too long to respond. Please try again."
            : "The server is not reachable right now. Please try again shortly.",
          request_id: null,
        },
      },
      { status: timedOut ? 504 : 502 },
    );
  }

  const responseHeaders = new Headers();
  upstream.headers.forEach((value, key) => {
    const lower = key.toLowerCase();
    // fetch() already decompressed the body, so the original encoding header would be wrong.
    if (HOP_BY_HOP.has(lower) || lower === "content-encoding" || lower === "set-cookie") return;
    responseHeaders.set(key, value);
  });
  // Several cookies can be set at once; copy each Set-Cookie header separately.
  for (const cookie of upstream.headers.getSetCookie()) {
    responseHeaders.append("set-cookie", cookie);
  }

  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
