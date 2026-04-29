export function GET(request: Request) {
  return Response.redirect(new URL("/play.md", request.url), 307);
}
